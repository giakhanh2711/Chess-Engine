
import chess
import chess.engine
import csv
from collections import defaultdict
from statistics import mean

from engine import ChessEngine


# ==========================================
# CONFIGURATION
# ==========================================

STOCKFISH_PATH = "/opt/homebrew/bin/stockfish"

ENGINE_DEPTH = 3
STOCKFISH_DEPTH = 12

VARIANTS = ["material", "pst", "classical"]


# ==========================================
# OPENING SEQUENCES
# ==========================================

OPENING_LINES = {
    "Italian_Game": """
        e4 e5 Nf3 Nc6 Bc4 Bc5
        c3 Nf6 d3 d6 O-O O-O
        Re1 a6 Bb3 Ba7 h3 h6
    """,

    "Ruy_Lopez": """
        e4 e5 Nf3 Nc6 Bb5 a6
        Ba4 Nf6 O-O Be7 Re1 b5
        Bb3 d6 c3 O-O h3
    """,

    "Sicilian_Defense": """
        e4 c5 Nf3 d6 d4 cxd4
        Nxd4 Nf6 Nc3 a6 Be3 e6
        f3 b5 Qd2 Nbd7 O-O-O Bb7
    """,

    "French_Defense": """
        e4 e6 d4 d5 Nc3 Bb4
        e5 c5 a3 Bxc3+ bxc3 Ne7
        Nf3 Nbc6 Bd3 c4 Be2
    """,

    "Queens_Gambit": """
        d4 d5 c4 e6 Nc3 Nf6
        Bg5 Be7 e3 O-O Nf3 h6
        Bh4 b6 Bd3 Bb7 O-O
    """
}


# ==========================================
# TACTICAL POSITIONS
# ==========================================

TACTICAL_POSITIONS = {
    "free_queen": (
        "4k3/8/8/8/8/8/4q3/4K3 w - - 0 1"
    ),

    "mate_in_one": (
        "7k/6pp/5KQ1/8/8/8/8/8 w - - 0 1"
    ),

    "in_check_rook": (
        "4k3/8/8/8/8/8/4r3/4K3 w - - 0 1"
    ),

    "queen_check_capture": (
        "4k3/8/8/8/8/8/3q4/3RK3 w - - 0 1"
    ),

    "rook_check_capture": (
        "4k3/8/8/8/8/8/4r3/4K2R w - - 0 1"
    )
}


# ==========================================
# ENDGAME POSITIONS
# ==========================================

ENDGAME_POSITIONS = {
    "king_and_pawn": (
        "8/8/8/3k4/8/4K3/4P3/8 w - - 0 1"
    ),

    "rook_endgame": (
        "8/8/8/8/8/4k3/8/4K2R w - - 0 1"
    ),

    "king_pawn_race": (
        "8/8/8/8/4k3/8/4P3/4K3 b - - 0 1"
    ),

    "rook_vs_king": (
        "8/8/8/8/8/2k5/8/2K1R3 w - - 0 1"
    )
}


# ==========================================
# BUILD TEST POSITIONS
# ==========================================

def build_positions():

    positions = []

    # Starting position
    positions.append({
        "name": "starting_position",
        "category": "opening",
        "fen": chess.STARTING_FEN
    })

    # Generate opening and middlegame positions
    for opening_name, move_text in OPENING_LINES.items():

        board = chess.Board()

        moves = move_text.split()

        # Take snapshots after these half-move counts
        snapshot_plies = {
            6, 10, 14, len(moves)
        }

        for ply, san_move in enumerate(moves, start=1):

            board.push_san(san_move)

            if ply in snapshot_plies:

                category = (
                    "opening" if ply <= 10
                    else "middlegame"
                )

                positions.append({
                    "name": f"{opening_name}_ply_{ply}",
                    "category": category,
                    "fen": board.fen()
                })

    # Add tactical positions
    for name, fen in TACTICAL_POSITIONS.items():

        positions.append({
            "name": name,
            "category": "tactical",
            "fen": fen
        })

    # Add endgame positions
    for name, fen in ENDGAME_POSITIONS.items():

        positions.append({
            "name": name,
            "category": "endgame",
            "fen": fen
        })

    return positions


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


# ==========================================
# YOUR ENGINE
# ==========================================

def benchmark_variant(board, variant):

    engine = ChessEngine(
        evaluator_mode=variant,
        depth=ENGINE_DEPTH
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

def run_benchmark():

    positions = build_positions()

    print("Total positions:", len(positions))

    stockfish = chess.engine.SimpleEngine.popen_uci(
        STOCKFISH_PATH
    )

    rows = []

    try:

        print("Stockfish:", stockfish.id["name"])

        for position in positions:

            board = chess.Board(position["fen"])

            # Validate every position
            if not board.is_valid():
                raise ValueError(
                    f"Invalid position: {position['name']}, "
                    f"status={board.status()}"
                )

            if board.is_game_over(claim_draw=True):
                print("Skipping terminal position:", position["name"])
                continue

            print("\n" + "=" * 65)
            print("POSITION:", position["name"])
            print("CATEGORY:", position["category"])
            print("TURN:", "White" if board.turn else "Black")
            print("=" * 65)

            # Get Stockfish's best move and score
            best_score, best_info = evaluate_stockfish(
                board,
                stockfish
            )

            best_move = best_info["pv"][0]

            print(
                "Stockfish best move:",
                board.san(best_move)
            )

            print(
                "Stockfish best score:",
                best_score,
                "cp"
            )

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
                    print(variant, "returned None")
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

                print(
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
        print("No benchmark results were produced.")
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
    # PRINT SUMMARY
    # ======================================

    grouped = defaultdict(list)

    for row in rows:
        key = (row["category"], row["variant"])
        grouped[key].append(row)

    print("\n\n" + "=" * 65)
    print("BENCHMARK SUMMARY")
    print("=" * 65)

    categories = [
        "opening",
        "middlegame",
        "tactical",
        "endgame"
    ]

    for category in categories:

        print(f"\n{category.upper()}")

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

            print(
                f"{variant:10} "
                f"Average loss: {avg_loss:8.2f} cp "
                f"Average nodes: {avg_nodes:8.1f}"
            )

    print("\nResults saved to stockfish_benchmark.csv")


if __name__ == "__main__":
    run_benchmark()
