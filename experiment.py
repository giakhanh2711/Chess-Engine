import argparse
import csv
import os
import random
from collections import defaultdict
import math
import chess
from pathlib import Path
import shutil

from dotenv import load_dotenv

from engine import ChessEngine
import configs
from llm_client import LLMClient, LLMEvaluator, LLMPlayer
from game_logger import GameLogger
from positions.position_loader import load_positions

def normal_score_interval(wins, draws, losses):
    n = wins + draws + losses

    if n < 2:
        return 0.0, 1.0

    win_score = configs.ENGINE_SCORE["win"]
    draw_score = configs.ENGINE_SCORE["draw"]
    loss_score = configs.ENGINE_SCORE.get("loss", 0.0)

    avg_score = (
        wins * win_score
        + draws * draw_score
        + losses * loss_score
    ) / n

    sum_squared = (
        wins * win_score ** 2
        + draws * draw_score ** 2
        + losses * loss_score ** 2
    )

    variance = max(
        (sum_squared - n * avg_score ** 2) / (n - 1),
        0.0
    )

    se = math.sqrt(variance / n)

    return (
        max(0.0, avg_score - configs.Z * se),
        min(1.0, avg_score + configs.Z * se)
    )

def make_player(kind, depth, book, syzygy, llm_client, tt_cache_dir):
    if kind == "llm_direct":
        return DirectAdapter(LLMPlayer(llm_client))

    llm_evaluator = None

    if kind == "llm":
        llm_evaluator = LLMEvaluator(
            llm_client,
            cache_path="cache/llm_evaluations_open.json"
        )

    engine = ChessEngine(
        kind,
        depth,
        book,
        syzygy,
        llm_evaluator,
        max_nodes=2_000 if kind=="llm" else 250_000
    )

    tt_path = str(Path(tt_cache_dir) / f"transposition_table_{kind}_depth{depth}.pkl")

    engine.load_tt(tt_path)

    return EngineAdapter(engine, tt_path)


def get_llm_cache_stats(player):
    if not isinstance(player, EngineAdapter):
        return {
            "cache_hits": 0,
            "cache_misses": 0,
            "cache_api_calls": 0,
            "cache_hit_rate": 0.0
        }

    evaluator = player.engine.llm_evaluator

    if evaluator is None:
        return {
            "cache_hits": 0,
            "cache_misses": 0,
            "cache_api_calls": 0,
            "cache_hit_rate": 0.0
        }

    hits = evaluator.cache_hits
    misses = evaluator.cache_misses
    total = hits + misses

    return {
        "cache_hits": hits,
        "cache_misses": misses,
        "cache_api_calls": evaluator.api_calls,
        "cache_hit_rate": hits / total if total else 0.0
    }


class EngineAdapter:
    def __init__(self, engine, tt_path):
        self.engine = engine
        self.tt_path = tt_path

    def move(self, board, temperature=0.0):
        return self.engine.choose_move(
            board,
            temperature=temperature
        )

    def close(self):
        try:
            if self.engine.llm_evaluator is not None:
                self.engine.llm_evaluator.save_cache()

            self.engine.save_tt(self.tt_path)

        finally:
            self.engine.close()


class DirectAdapter:
    def __init__(self, player):
        self.player = player

    def move(self, board, temperature=1.0):
        return self.player.choose_move(board, temperature=temperature, max_tokens=16_384)

    def close(self):
        pass


def match_protocol(start_board: chess.Board, white_player, black_player, max_plies=180, game_logger=None,
    game_id=None,
    game_metadata=None):
    board = start_board.copy()
    moves = []

    if game_logger is not None:
        metadata = game_metadata or {}
        game_logger.log_game_start(
            game_id=game_id,
            start_board=board,
            **metadata
        )

    for ply in range(max_plies):
        if board.is_game_over(claim_draw=True):
            break
        
        player = white_player if board.turn == chess.WHITE else black_player

        player_color = "White" if board.turn == chess.WHITE else "Black"
        # print(f"It's {player_color}'s turn")
        move = player.move(board, temperature=1.0)

        if move is None or move not in board.legal_moves:
            result = "0-1" if board.turn == chess.WHITE else "1-0"

            if game_logger is not None:
                game_logger.log_game_end(
                    game_id, board, result, "invalid_move_forfeit", len(moves)
                )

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

        if game_logger is not None:
            game_logger.log_move(game_id, moves[-1])

    outcome = board.outcome(claim_draw=True)

    if outcome is not None:
        result = outcome.result()
        termination = outcome.termination.name
    else:
        result = None
        termination = "max_plies"

    if game_logger is not None:
        game_logger.log_game_end(
            game_id, board, result, termination, len(moves)
        )

    return result, board, moves, termination


def save_summaries(summaries, output):
    if not summaries:
        return

    fieldnames = list(dict.fromkeys(key for row in summaries for key in row.keys()))

    with open(output, "w", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=fieldnames,
            restval=0,
        )
        writer.writeheader()
        writer.writerows(summaries)


def main():
    load_dotenv()
    parser = argparse.ArgumentParser()
    parser.add_argument("--positions", default=None)
    parser.add_argument("--variants", nargs="+", default=["material", "pst", "pawn", "king", "classical", "llm", "llm_direct"])
    parser.add_argument("--depth", type=int, default=2)
    parser.add_argument("--repeats", type=int, default=2)
    parser.add_argument("--max_plies", type=int, default=180)

    parser.add_argument("--book", default=os.getenv("POLYGLOT_BOOK") or None)
    parser.add_argument("--syzygy", default=os.getenv("SYZYGY_PATH") or None)
    parser.add_argument("--output", '-o', default="results/match_results.csv")
    parser.add_argument("--game-log", '-l', default="results/game_logs.jsonl")
    parser.add_argument("--seed", default=2026)
    parser.add_argument("--tt-cache-dir", default="cache/experiment_tt")
    parser.add_argument(
        "--fresh-tt",
        action="store_true",
        help="Wipe existing transposition table cache files before starting",
    )

    args = parser.parse_args()

    print(f"Load opening book at {args.book}")
    print(f"Load syzygy book at {args.syzygy}")

    tt_cache_dir = Path(args.tt_cache_dir)

    if args.fresh_tt and tt_cache_dir.exists():
        shutil.rmtree(tt_cache_dir)
        print(f"Cleared transposition table cache: {tt_cache_dir}")
    else:
        print(f"Reusing transposition table cache if present: {tt_cache_dir}")

    tt_cache_dir.mkdir(parents=True, exist_ok=True)

    game_logger = GameLogger(args.game_log)
    game_counter = 0

    random.seed(args.seed)

    Path(args.output).parent.mkdir(parents=True, exist_ok=True)

    is_use_llm = False
    if "llm" in args.variants or "llm_direct" in args.variants:
        is_use_llm = True

    client = LLMClient() if is_use_llm else None
    client_direct = LLMClient(model_name="protected.Claude Sonnet 4.5") if is_use_llm else None

    positions = load_positions(args.positions)
    summaries = []

    # Compare all matchups of variants
    for i, a in enumerate(args.variants):
        for b in args.variants[i + 1:]:
            print(f"\n\nCompare evaluation {a} with {b}")
            stats = defaultdict(int)

            pa = make_player(a, args.depth, args.book, args.syzygy, client, tt_cache_dir)
            pb = make_player(b, args.depth, args.book, args.syzygy, client_direct, tt_cache_dir)

            try:
                for position in positions:
                    pos_id = position["name"]
                    fen = position["fen"]
                    for rep in range(args.repeats):
                        print(f"Start rep {rep + 1}/{args.repeats}")
                        # for swap in (False, True): # 2 engine variants swap color
                        for swap in [False, True]: # 2 engine variants swap color
                            start = chess.Board(fen)
                            
                            white, black = (pa, pb)
                            white_variant, black_variant = (a, b)
                            if swap:
                                white, black = (pb, pa)
                                white_variant, black_variant = (b, a)

                            game_counter += 1

                            result, final_board, moves, termination = match_protocol(
                                                    start,
                                                    white,
                                                    black,
                                                    args.max_plies,
                                                    game_logger=game_logger,
                                                    game_id=game_counter,
                                                    game_metadata={
                                                        "variant_a": a,
                                                        "variant_b": b,
                                                        "white_variant": white_variant,
                                                        "black_variant": black_variant,
                                                        "position_id": pos_id,
                                                        "repeat": rep + 1,
                                                        "color_swapped": swap,
                                                        "depth": args.depth
                                                    }
                                                )

                            if termination == "max_plies":
                                stats["unfinished"] += 1
                                continue

                            if result == "1-0":
                                winner_variant = white_variant
                            elif result == "0-1":
                                winner_variant = black_variant
                            else:
                                winner_variant = None

                            if winner_variant == a:
                                stats["wins"] += 1
                            elif winner_variant == b:
                                stats["losses"] += 1
                            else:
                                stats["draws"] += 1

                low, high = normal_score_interval(wins=stats["wins"],
                                                    draws=stats["draws"],
                                                    losses=stats["losses"])

                completed = stats["wins"] + stats["draws"] + stats["losses"]
                n = sum(stats.values())

                cache_stats_a = get_llm_cache_stats(pa)
                cache_stats_b = get_llm_cache_stats(pb)

                print(f"{a} LLM cache: {cache_stats_a}")
                print(f"{b} LLM cache: {cache_stats_b}")
                
                summaries.append({
                    "variant_a": a,
                    "variant_b": b,
                    **stats,
                    "games": n,
                    "completed": completed,
                    "score_pct_a": (stats["wins"] + 0.5 * stats["draws"]) / completed if completed else 0,
                    "score_ci95_low": low,
                    "score_ci95_high": high,
                    "depth": args.depth,
                    "positions": len(positions),
                    "repeats_per_position": args.repeats,
                    "llm_cache_hits_a": cache_stats_a["cache_hits"],
                    "llm_cache_misses_a": cache_stats_a["cache_misses"],
                    "llm_cache_api_calls_a": cache_stats_a["cache_api_calls"],
                    "llm_cache_hit_rate_a": cache_stats_a["cache_hit_rate"],

                    "llm_cache_hits_b": cache_stats_b["cache_hits"],
                    "llm_cache_misses_b": cache_stats_b["cache_misses"],
                    "llm_cache_api_calls_b": cache_stats_b["cache_api_calls"],
                    "llm_cache_hit_rate_b": cache_stats_b["cache_hit_rate"],
                })
                print(summaries[-1])

                save_summaries(summaries, args.output)

            finally:
                try:
                    pa.close()
                finally:
                    pb.close()

    if summaries:
        print(f"\nSaved {args.output}")
        

if __name__ == "__main__":
    main()
                            
