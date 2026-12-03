# # # # import chess

# # # # def alpha_beta(board: chess.Board, depth, alpha, beta):
# # # #     if depth == depth_limit or board.is_game_over():
# # # #         return evaluate(board)

# # # #     legal_moves = board.legal_moves

# # # #     if board.turn == chess.WHITE:
# # # #         best_value = float('-inf')
# # # #         best_move = None
# # # #         for move in legal_moves:
# # # #             board.push(move)
# # # #             value = alpha_beta(board, depth + 1, alpha, beta)
# # # #             board.pop()
# # # #             if best_value < value:
# # # #                 best_value = value
# # # #                 best_move = move
# # # #             if value >= beta:
# # # #                 return best_value, best_move
# # # #             alpha = max(alpha, best_value)
# # # #     else:
# # # #         best_value = float("inf")
# # # #         best_move = None
# # # #         for move in legal_moves:
# # # #             board.push(move)
# # # #             value = alpha_beta(board, depth + 1, alpha, beta)
# # # #             board.pop()
# # # #             if best_value > value:
# # # #                 best_value = value
# # # #                 best_move = move
# # # #             if value <= alpha:
# # # #                 return best_value, best_move
# # # #             beta = min(beta, best_value)

# # # #     return best_value, best_move

# # # import chess
# # # print(chess.Board("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"))
# # import math
# # print(35 ** (1/3))

# import os
# import re
# import urllib.request

# BASE_URL = "https://tablebase.lichess.ovh/tables/standard/3-4-5-dtz/"
# DEST_DIR = "syzygy"  # Point to your existing .rtbw folder

# os.makedirs(DEST_DIR, exist_ok=True)
# html = urllib.request.urlopen(BASE_URL).read().decode("utf-8")
# files = sorted(set(re.findall(r'href="([^"]+\.rtbz)"', html)))

# print(f"Found {len(files)} .rtbz files.")
# for i, fname in enumerate(files, 1):
#     dest = os.path.join(DEST_DIR, fname)
#     if not os.path.exists(dest):
#         urllib.request.urlretrieve(BASE_URL + fname, dest)
#     if i % 25 == 0 or i == len(files):
#         print(f"Downloaded {i}/{len(files)}")

import chess
import chess.syzygy

board = chess.Board("7R/8/5K2/1p6/1k6/8/8/8 b - - 11 67")

with chess.syzygy.open_tablebase("syzygy") as tb:
    print("WDL:", tb.probe_wdl(board))  # Should output -2 (Black is losing)
    print("DTZ:", tb.probe_dtz(board))  # Should output a negative integer (e.g., -16)