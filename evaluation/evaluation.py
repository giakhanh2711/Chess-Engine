import chess

from .king_safety_score import king_safety_score
from .material import material_score
from .piece_square import PST
from .pawn_structure import pawn_structure_score
import configs

def evaluate(board: chess.Board, mode: str = "classical"):
    """
    Return white's score
    """
    if board.is_checkmate():
        return -configs.WIN_SCORE if board.turn == chess.WHITE else 100_000.0
    if board.is_game_over(claim_draw=True): # also check claimable draws (threefold rep, 50-move rule)
        return 0.0

    material = material_score(board)
    if mode == "material":
        return material

    pst = PST()
    pst_score = pst.piece_square_score(board)

    if mode == "pst":
        return material + pst_score

    if mode == "classical":
        return material + pst_score + pawn_structure_score(board) + king_safety_score(board)

    raise ValueError(f"Unknown evaluation mode: {mode}")

    