import chess
import numpy as np

from configs import PIECE_VALUES

def material_score(board: chess.Board):
    # Return white's score 
    score = 0.0
    for piece_type, value in PIECE_VALUES.items():
        score += value * len(board.pieces(piece_type, chess.WHITE))
        score -= value * len(board.pieces(piece_type, chess.BLACK))

    return score
    np.fromiter()
    

