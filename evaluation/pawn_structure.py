from pickle import TRUE
from turtle import left

import chess

def pawn_structure_score(board: chess.Board, color):
    """Penalize doubled and isolated pawns."""
    score = 0.0

    for color, sign in ((chess.WHITE, 1.0), (chess.BLACK, -1.0)):
        pawns = board.pieces_mask(chess.PAWN, color)
        enemy_pawns = board.pieces_mask(chess.PAWN, not color)

        pawn_positions = []
        for sq in chess.scan_forward(pawns):
            pawn_positions.append((chess.square_file(sq), chess.square_rank(sq)))

        enemy_positions = []
        for sq in chess.scan_forward(pawns):
            enemy_positions.append((chess.square_file(sq), chess.square_rank(sq)))

        file_counts = [0] * 8
        for file, _ in pawn_positions: # Count #pawns for each file
            file_counts[file] += 1

        doubled = 0
        for c in file_counts:
            doubled += max(c - 1, 0)
        score += sign * (-14.0 * doubled)

        isolated = 0 # Count isolated pawns for each side
        for file in range(8):
            if file_counts[file] == 0:
                continue

            left_empty = False
            if file == 0 or file_counts[file - 1] == 0:
                left_empty = True

            right_empty = file == 7 or file_counts[file + 1] == 0

            if left_empty and right_empty:
                isolated += 1

        score += sign * (-11.0 * isolated)

        for file, rank in pawn_positions:
            passed = True

            for enemy_file, enemy_rank in enemy_positions:
                if abs(enemy_file - file) > 1:
                    continue

                if color == chess.WHITE and enemy_rank > rank:
                    passed = False
                    break

                if color == chess.BLACK and enemy_rank < rank:
                    passed = False
                    break

            if passed: # No enemy's pawn ahead on the same file
                advance = rank if color == chess.WHITE else 7 - rank
                score += sign * (8.0 + 5.0 * advance)

    return score
    