import chess

def pawn_structure_score(board: chess.Board):
    """Penalize doubled and isolated pawns; reward passed pawns."""
    score = 0.0

    for color, sign in ((chess.WHITE, 1.0), (chess.BLACK, -1.0)):
        pawns = board.pieces_mask(chess.PAWN, color)
        enemy_pawns = board.pieces_mask(chess.PAWN, not color)

        pawn_positions = []
        for sq in chess.scan_forward(pawns):
            pawn_positions.append(
                (chess.square_file(sq), chess.square_rank(sq))
            )

        enemy_positions = []
        for sq in chess.scan_forward(enemy_pawns):
            enemy_positions.append(
                (chess.square_file(sq), chess.square_rank(sq))
            )

        # Count pawns on each file
        file_counts = [0] * 8
        for file, _ in pawn_positions:
            file_counts[file] += 1

        # Penalize doubled pawns
        doubled = sum(max(c - 1, 0) for c in file_counts)
        score += sign * (-14.0 * doubled)

        # Penalize isolated pawns
        isolated = 0
        for file in range(8):
            if file_counts[file] == 0:
                continue

            left_empty = file == 0 or file_counts[file - 1] == 0
            right_empty = file == 7 or file_counts[file + 1] == 0

            if left_empty and right_empty:
                isolated += file_counts[file]

        score += sign * (-11.0 * isolated)

        # Reward passed pawns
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

            if passed:
                advance = rank if color == chess.WHITE else 7 - rank
                score += sign * (8.0 + 5.0 * advance)

    return score
