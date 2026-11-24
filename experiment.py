import argparse
from ast import arg
import csv
import json
import os
import random
from collections import defaultdict
import math
from turtle import position
import chess
from pathlib import Path

from baseline import play_game
from engine import ChessEngine
import configs
from llm_client import LLMClient, LLMEvaluator, LLMPlayer


def normal_score_interval(wins, draws, losses):
    n = wins + draws + losses
    if not n:
        return 0.0, 0.0

    avg_score = (wins * configs.ENGINE_SCORE["win"] + draws * configs.ENGINE_SCORE["draw"]) / n
    se = math.sqrt(max(avg_score * (1 - avg_score) / n, 0.0))
    return max(0.0, avg_score - configs.Z * se), min(1.0, avg_score + configs.Z * se)


def load_positions(path):
    with open(path) as f:
        data = json.load(f)

    positions = []
    for item in data:
        positions.append(item["id"], chess.Board(item["fen"]))

    return positions


def make_player(kind, depth, book, syzygy, llm_client, llm_budget, shared_budget):
    if kind == "llm_direct":
        pass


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


def match_protocol(start_board: chess.Board, white_player, black_player, max_plies=180):
    board = start_board.copy()
    for _ in range(max_plies): # Turn by turn
        if board.is_game_over(claim_draw=True):
            break
        player = white_player if board.turn == chess.WHITE else board.turn == chess.BLACK

        move = player.move(board)
        if move is None or move not in board.legal_moves:
            return "0-1" if board.turn == chess.WHITE else "1-0", board

        board.push(move)

    
    if not board.is_game_over(claim_draw=True):
        return "1/2-1/2", board

    return board.result(claim_draw=True), board # "1-0", "0-1", "1/2-1/2"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--position", default="positions.json")
    parser.add_argument("--variants", nargs="+", default=["material", "pst", "classical", "llm", "llm_direct"])
    parser.add_argument("--depth", type=int, default=2)
    parser.add_argument("--repeats", type=int, default=2)
    parser.add_argument("--max-plies", type=int, default=180)

    parser.add_argument("--book", default=os.getenv("POLYGLOT_BOOK") or None)
    parser.add_argument("--syzygy", default=os.getenv("SYZYGY_PATH") or None)
    parser.add_argument("--output", default="results/match_results.csv")

    args = parser.parse_args()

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
            stats = defaultdict(int)
            for pos_id, pos in positions:
                for rep in range(args.repeats):
                    for swap in (False, True): # 2 engine variants swap color
                        start = pos.copy()
                        if swap:
                            start = pos.mirror()

                        pa = make_player(a, args.depth, args.book, args.syzygy, client, args.llm_budget, shared_budget)
                        pb = make_player(b, args.depth, args.book, args.syzygy, client, args.llm_budget, shared_budget)
                        
                        white, black = (pa, pb)
                        if swap:
                            white, black = (pb, pa)

                        result, _ = play_game(start, white, black, args.max_plies)

                        pa.close()
                        pb.close()

                        a_is_white = not swap

                        a_result = result
                        if not a_is_white:
                            if result == "1-0":
                                a_result = "0-1"
                            elif result == "0-1":
                                a_result = "1-0"

                        if a_result == "1-0"
                            
