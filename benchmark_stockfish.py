
import argparse

import chess
import chess.engine
import csv
from collections import defaultdict
from statistics import mean

from dotenv import load_dotenv

from engine import ChessEngine
from positions.position_loader import load_positions

import logging
from pathlib import Path

Path("logs").mkdir(exist_ok=True)

logging.basicConfig(
    filename="logs/benchmark_stockfish.log",
    filemode="w",
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)

logger = logging.getLogger(__name__)

STOCKFISH_PATH = "/opt/homebrew/bin/stockfish"

ENGINE_DEPTH = 3
STOCKFISH_DEPTH = 12

VARIANTS = ["material", "pst", "pawn", "king", "classical"]


# ==========================================
# STOCKFISH EVALUATION
# ==========================================

def score_to_cp(score):
    """
    Convert Stockfish score to centipawns.

    Positive = good for the side to move at root.
    Negative = bad for the side to move at root.
    """

    return score.score(mate_score=100000)


def evaluate_stockfish(board, stockfish, move=None):
    """
    Evaluate a position with Stockfish.

    If move is supplied, Stockfish is restricted
    to that move at the root.
    """

    if move is None:
        info = stockfish.analyse(
            board,
            chess.engine.Limit(depth=STOCKFISH_DEPTH)
        )
    else:
        info = stockfish.analyse(
            board,
            chess.engine.Limit(depth=STOCKFISH_DEPTH),
            root_moves=[move]
        )

    score = info["score"].pov(board.turn)

    return score_to_cp(score), info


def benchmark_variant(board, variant):

    engine = ChessEngine(
        evaluator_mode=variant,
        depth=ENGINE_DEPTH,
    )

    try:
        move = engine.choose_move(
            board.copy(stack=True),
            use_book=False
        )

        nodes = engine.nodes

        return move, nodes

    finally:
        engine.close()


# ==========================================
# RUN BENCHMARK
# ==========================================

def run_benchmark(path_positions="positions/positions"):

    positions = load_positions(path=path_positions)

    logger.info("Total positions: %s", len(positions))

    stockfish = chess.engine.SimpleEngine.popen_uci(
        STOCKFISH_PATH
    )

    rows = []

    try:

        logger.info("Stockfish: %s", stockfish.id["name"])

        for position in positions:

            board = chess.Board(position["fen"])

            # Validate every position
            if not board.is_valid():
                raise ValueError(
                    f"Invalid position: {position['name']}, "
                    f"status={board.status()}"
                )

            if board.is_game_over(claim_draw=True):
                logger.info("Skipping terminal position: %s", position["name"])
                continue

            logger.info("\n" + "=" * 65)
            logger.info("POSITION: %s", position["name"])
            logger.info("CATEGORY: %s", position["category"])
            logger.info("TURN: %s", "White" if board.turn else "Black")
            logger.info("=" * 65)

            # Get Stockfish's best move and score
            best_score, best_info = evaluate_stockfish(
                board,
                stockfish
            )

            best_move = best_info["pv"][0]

            logger.info(f"Stockfish best move: {board.san(best_move)}")

            logger.info(f"Stockfish best score: {best_score} cp")

            # Cache scores for moves selected by our variants
            move_score_cache = {
                best_move.uci(): best_score
            }

            for variant in VARIANTS:

                move, nodes = benchmark_variant(
                    board,
                    variant
                )

                if move is None:
                    logger.info(variant, "returned None")
                    continue

                move_uci = move.uci()

                # Evaluate each distinct candidate only once
                if move_uci not in move_score_cache:

                    candidate_score, _ = evaluate_stockfish(
                        board,
                        stockfish,
                        move=move
                    )

                    move_score_cache[move_uci] = candidate_score

                move_score = move_score_cache[move_uci]

                # Scores are from the same root player's perspective
                loss = best_score - move_score

                san = board.san(move)

                logger.info(
                    f"{variant:10} "
                    f"Move: {san:8} "
                    f"Score: {move_score:7} "
                    f"Loss: {loss:7} "
                    f"Nodes: {nodes}"
                )

                rows.append({
                    "position": position["name"],
                    "category": position["category"],
                    "variant": variant,
                    "move": san,
                    "stockfish_best_move": board.san(best_move),
                    "stockfish_score": move_score,
                    "best_stockfish_score": best_score,
                    "evaluation_loss": loss,
                    "nodes": nodes
                })

    finally:
        stockfish.quit()

    # ======================================
    # SAVE CSV
    # ======================================

    if not rows:
        logger.info("No benchmark results were produced.")
        return

    fieldnames = [
        "position",
        "category",
        "variant",
        "move",
        "stockfish_best_move",
        "stockfish_score",
        "best_stockfish_score",
        "evaluation_loss",
        "nodes"
    ]

    with open(
        "stockfish_benchmark.csv",
        "w",
        newline="",
        encoding="utf-8"
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=fieldnames
        )

        writer.writeheader()
        writer.writerows(rows)

    # ======================================
    # logger.info SUMMARY
    # ======================================

    grouped = defaultdict(list)

    for row in rows:
        key = (row["category"], row["variant"])
        grouped[key].append(row)

    logger.info("\n\n" + "=" * 65)
    logger.info("BENCHMARK SUMMARY")
    logger.info("=" * 65)

    categories = [
        "opening",
        "middlegame",
        "tactical",
        "endgame"
    ]

    for category in categories:

        logger.info(f"\n{category.upper()}")

        for variant in VARIANTS:

            results = grouped[(category, variant)]

            if not results:
                continue

            avg_loss = mean(
                r["evaluation_loss"] for r in results
            )

            avg_nodes = mean(
                r["nodes"] for r in results
            )

            logger.info(
                f"{variant:10} "
                f"Average loss: {avg_loss:8.2f} cp "
                f"Average nodes: {avg_nodes:8.1f}"
            )

    logger.info("\nResults saved to stockfish_benchmark.csv")


if __name__ == "__main__":
    load_dotenv()
    parser = argparse.ArgumentParser()
    parser.add_argument("--path_positions", default="positions/positions")
    args = parser.parse_args()
    run_benchmark(args.path_positions)
