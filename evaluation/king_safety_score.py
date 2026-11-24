import chess

def king_safety_score(board: chess.Board):
    score = 0.0
    for color, sign in ((chess.WHITE, 1.0), (chess.BLACK, -1.0)):
        king_sq = board.king(color)
        if not king_sq:
            continue

        kf, kr = chess.square_file(king_sq), chess.square_rank(king_sq)
        pawns = board.pieces_mask(chess.PAWN, color)
        forward = 1 if color == chess.WHITE else -1
        shield_rank = kr + forward

        shield = 0
        if 0 <= shield_rank < 8:
            for f in range(max(0, kf - 1), min(7, kf + 1) + 1): # Traverse at most 3 files around king file
                sq = chess.square(f, shield_rank)
                shield += bool(pawns & chess.BB_SQUARES[sq]) # occupied by pawns

            score += sign * (12.0 * shield - 8.0 * (3 - shield)) # reward 12 * shield, penalize 8 * missing shield

        own_rooks_queens = board.pieces_mask(chess.ROOK, color) | board.pieces_mask(chess.QUEEN, color)

        for f in range(max(0, kf - 1), min(7, kf + 1) + 1):
            file_mask = chess.BB_FILES(f)
            if not (pawns & file_mask): # if there is no pawns in neighbor files
                enemy_heavy = board.pieces_mask(chess.ROOK, not color) | board.pieces_mask(chess.QUEEN, not color)
                if file_mask & enemy_heavy:
                    score -= sign * 18.0
                elif own_rooks_queens * file_mask:
                    score += sign * 5.0

        return score