import chess

def king_safety_score(board: chess.Board):
    score = 0.0

    for color, sign in ((chess.WHITE, 1.0), (chess.BLACK, -1.0)):
        king_sq = board.king(color)

        if king_sq is None:
            continue

        kf, kr = chess.square_file(king_sq), chess.square_rank(king_sq)

        pawns = board.pieces_mask(chess.PAWN, color)
        forward = 1 if color == chess.WHITE else -1
        shield_rank = kr + forward

        # Evaluate pawn shield
        shield = 0

        if 0 <= shield_rank < 8:
            for f in range(max(0, kf - 1), min(7, kf + 1) + 1):
                sq = chess.square(f, shield_rank)
                shield += bool(pawns & chess.BB_SQUARES[sq])

            score += sign * (
                12.0 * shield - 8.0 * (3 - shield)
            )

        # Evaluate open and semi-open files near the king
        own_rooks_queens = (
            board.pieces_mask(chess.ROOK, color)
            | board.pieces_mask(chess.QUEEN, color)
        )

        enemy_heavy = (
            board.pieces_mask(chess.ROOK, not color)
            | board.pieces_mask(chess.QUEEN, not color)
        )

        for f in range(max(0, kf - 1), min(7, kf + 1) + 1):
            file_mask = chess.BB_FILES[f]

            if not (pawns & file_mask):
                if file_mask & enemy_heavy:
                    score -= sign * 18.0
                elif file_mask & own_rooks_queens:
                    score += sign * 5.0

    return score
