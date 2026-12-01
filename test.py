# import chess

# def alpha_beta(board: chess.Board, depth, alpha, beta):
#     if depth == depth_limit or board.is_game_over():
#         return evaluate(board)

#     legal_moves = board.legal_moves

#     if board.turn == chess.WHITE:
#         best_value = float('-inf')
#         best_move = None
#         for move in legal_moves:
#             board.push(move)
#             value = alpha_beta(board, depth + 1, alpha, beta)
#             board.pop()
#             if best_value < value:
#                 best_value = value
#                 best_move = move
#             if value >= beta:
#                 return best_value, best_move
#             alpha = max(alpha, best_value)
#     else:
#         best_value = float("inf")
#         best_move = None
#         for move in legal_moves:
#             board.push(move)
#             value = alpha_beta(board, depth + 1, alpha, beta)
#             board.pop()
#             if best_value > value:
#                 best_value = value
#                 best_move = move
#             if value <= alpha:
#                 return best_value, best_move
#             beta = min(beta, best_value)

#     return best_value, best_move

import chess
print(chess.Board("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"))