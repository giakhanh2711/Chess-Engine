import chess

from .king_safety_score import king_safety_score
from .material import material_score
from .pawn_structure import pawn_structure_score
import configs

def evaluate(board: chess.Board, mode: str = "classical"):
    """
    Return White's evaluation score.
    """

    if mode == "material":
        return material_score(board)

    if mode == "pst":
        return configs.PST_EVALUATOR.piece_square_score(board)

    if mode == "pawn":
        return pawn_structure_score(board)

    if mode == "king":
        return king_safety_score(board)

    if mode == "classical":
        return (
            material_score(board)
            + configs.PST_EVALUATOR.piece_square_score(board)
            + pawn_structure_score(board)
            + king_safety_score(board)
        )

    raise ValueError(f"Unknown evaluation mode: {mode}")