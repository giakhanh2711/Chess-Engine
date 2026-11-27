import argparse
import csv
import json
import os
import random
from collections import defaultdict
import math
import chess
from pathlib import Path

from engine import ChessEngine
import configs
from llm_client import LLMClient, LLMEvaluator, LLMPlayer
from game_logger import GameLogger

def normal_score_interval(wins, draws, losses):
    n = wins + draws + losses
    if not n:
        return 0.0, 0.0

    avg_score = (wins * configs.ENGINE_SCORE["win"] + draws * configs.ENGINE_SCORE["draw"]) / n
    se = math.sqrt(max(avg_score * (1 - avg_score) / n, 0.0))
    return max(0.0, avg_score - configs.Z * se), min(1.0, avg_score + configs.Z * se)


def load_positions(path):
    if not path:
        return [("starting_position", chess.Board())]

    with open(path) as f:
        data = json.load(f)

    positions = []
    for item in data:
        positions.append((item["id"], chess.Board(item["fen"])))

    return positions


def make_player(kind, depth, book, syzygy, llm_client):
    if kind == "llm_direct":
        return DirectAdapter(LLMPlayer(llm_client))

    llm_evaluator = None

    if kind == "llm":
        llm_evaluator = LLMEvaluator(llm_client)

    # kind = llm, classical,...
    engine = ChessEngine(kind, depth, book, syzygy, llm_evaluator)

    return EngineAdapter(engine)


class EngineAdapter:
    def __init__(self, engine):
        self.engine = engine

    def move(self, board):
        return self.engine.choose_move(board)

    def close(self):
        self.engine.close()


class DirectAdapter:
    def __init__(self, player):
        self.player = player

    def move(self, board):
        return self.player.choose_move(board)

    def close(self):
        pass


def match_protocol(
    start_board: chess.Board,
    white_player,
    black_player,
    max_plies=180
):
    board = start_board.copy()
    moves = []

    for ply in range(max_plies):
        if board.is_game_over(claim_draw=True):
            break

        player = (
            white_player
            if board.turn == chess.WHITE
            else black_player
        )

        player_color = "White" if board.turn == chess.WHITE else "Black"

        move = player.move(board)

        # Invalid move: the player forfeits.
        if move is None or move not in board.legal_moves:
            result = "0-1" if board.turn == chess.WHITE else "1-0"

            return result, board, moves, "invalid_move_forfeit"

        # Record the move before pushing it.
        san = board.san(move)
        uci = move.uci()

        board.push(move)

        moves.append({
            "ply": ply + 1,
            "player": player_color,
            "san": san,
            "uci": uci,
            "fen": board.fen(),
        })

    outcome = board.outcome(claim_draw=True)

    if outcome is not None:
        return (
            outcome.result(),
            board,
            moves,
            outcome.termination.name
        )

    # Maximum number of plies reached.
    return "1/2-1/2", board, moves, "max_plies"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--positions", default=None)
    parser.add_argument("--variants", nargs="+", default=["material", "pst", "classical", "llm", "llm_direct"])
    parser.add_argument("--depth", type=int, default=2)
    parser.add_argument("--repeats", type=int, default=2)
    parser.add_argument("--max-plies", type=int, default=180)

    parser.add_argument("--book", default=os.getenv("POLYGLOT_BOOK") or None)
    parser.add_argument("--syzygy", default=os.getenv("SYZYGY_PATH") or None)
    parser.add_argument("--output", default="results/match_results.csv")
    parser.add_argument("--game-log", default="results/game_logs.jsonl")
    parser.add_argument("--seed", default=2026)

    args = parser.parse_args()

    game_logger = GameLogger(args.game_log)
    game_counter = 0

    random.seed(args.seed)

    Path(args.output).parent.mkdir(parents=True, exist_ok=True)

    is_use_llm = False
    if "llm" in args.variants or "llm_direct" in args.variants:
        is_use_llm = True

    client = LLMClient() if is_use_llm else None

    positions = load_positions(args.positions)
    summaries = []

    # Compare all matchups of variants
    for i, a in enumerate(args.variants):
        for b in args.variants[i + 1:]:
            print(f"\n\nCompare evaluation {a} with {b}")
            stats = defaultdict(int)
            for pos_id, pos in positions:
                for rep in range(args.repeats):
                    for swap in (False, True): # 2 engine variants swap color
                        start = pos.copy()
                        if swap:
                            start = pos.mirror()

                        pa = make_player(a, args.depth, args.book, args.syzygy, client)
                        pb = make_player(b, args.depth, args.book, args.syzygy, client)
                        
                        white, black = (pa, pb)
                        if swap:
                            white, black = (pb, pa)

                        game_counter += 1

                        try:
                            result, final_board, moves, termination = match_protocol(
                                start,
                                white,
                                black,
                                args.max_plies
                            )
                        finally:
                            pa.close()
                            pb.close()

                        white_variant = b if swap else a
                        black_variant = a if swap else b

                        game_logger.log_game(
                            game_id=game_counter,
                            variant_a=a,
                            variant_b=b,
                            white_variant=white_variant,
                            black_variant=black_variant,
                            start_board=start,
                            final_board=final_board,
                            moves=moves,
                            result=result,
                            termination=termination,
                            depth=args.depth,
                            position_id=pos_id,
                            repeat=rep + 1,
                            color_swapped=swap,
                        )

                        a_is_white = not swap

                        a_result = result
                        if not a_is_white:
                            if result == "1-0":
                                a_result = "0-1"
                            elif result == "0-1":
                                a_result = "1-0"

                        if a_result == "1-0":
                            stats["wins"] += 1
                        elif a_result == "0-1":
                            stats["losses"] += 1
                        else:
                            stats["draws"] += 1

            low, high = normal_score_interval(wins=stats["wins"],
                                                draws=stats["draws"],
                                                losses=stats["losses"])

            n = sum(stats.values())

            summaries.append({
                "variant_a": a,
                "variant_b": b,
                **stats,
                "games": n,
                "score_pct_a": (stats["wins"] + 0.5 * stats["draws"]) / n if n else 0,
                "score_ci95_low": low,
                "score_ci95_high": high,
                "depth": args.depth,
                "positions": len(positions),
                "repeats_per_position": args.repeats
            })
            print(summaries[-1])

    if summaries:
        with open(args.output, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(summaries[0].keys()))
            writer.writeheader()
            writer.writerows(summaries)

        print(f"\nSaved {args.output}")
        

if __name__ == "__main__":
    main()
                            
