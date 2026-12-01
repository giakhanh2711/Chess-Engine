import chess
import numpy as np

PIECE_VALUES = {
    chess.PAWN: 100,
    chess.KNIGHT: 320,
    chess.BISHOP: 335,
    chess.ROOK: 500,
    chess.QUEEN: 900,
    chess.KING: 0,
}

class PST:
    def __init__(self):
        # self.squares = np.array(chess.SQUARES)
        squares = np.array(chess.SQUARES)
        self.files = chess.square_file(squares)
        self.ranks = chess.square_rank(squares)
        
        # Approximate proximity to the board center
        self.centers = 3.5 - (abs(self.files - 3.5) + abs(self.ranks - 3.5)) / 2.0
        self.pst = {}
        for piece_type in PIECE_VALUES:
            self.pst[piece_type] = self.build_pst(piece_type)

    def build_pst(self, piece_type):
        """Return a pst for each piece, 
        score for each square if piece is at that square"""
                
        if piece_type == chess.PAWN:
            values = 12.0 * self.ranks + 5 * self.centers
        elif piece_type == chess.KNIGHT:
            values = 25 * self.centers
        elif piece_type == chess.BISHOP:
            values = 13 * self.centers
        elif piece_type == chess.ROOK:
            values = np.full_like(self.ranks, 2 * self.ranks, dtype=np.float64)
            values += np.where(self.ranks == 6, 18.0, 0.0)
        elif piece_type == chess.QUEEN:
            values = 8 * self.centers
        else:
            values = -18 * self.centers

        return dict(enumerate(values))


    def piece_square_score(self, board: chess.Board):
        score = 0.0 # white's score
        for square, piece in board.piece_map().items():
            black_to_white_side = square
            if piece.color == chess.BLACK:
                black_to_white_side = chess.square_mirror(square)
            value = self.pst[piece.piece_type][black_to_white_side] # piece_type at this square, what is its score, don't care about white or black
            score += value if piece.color == chess.WHITE else -value

        return score

