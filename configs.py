import chess

WIN_SCORE = 100_000

PIECE_VALUES = {
    chess.PAWN: 100,
    chess.KNIGHT: 320,
    chess.BISHOP: 335,
    chess.ROOK: 500,
    chess.QUEEN: 900,
    chess.KING: 0,
}

VICTIM_VALUES = PIECE_VALUES.copy()
VICTIM_VALUES[chess.KING] = 20_000

Z = 1.96

ENGINE_SCORE = {
    "win": 1.0,
    "draw": 0.5,
    "loss": 0.0
}


TAMU_BASE_URL = ""
SONNET_MODEL = ""