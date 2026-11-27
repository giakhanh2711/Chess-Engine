import chess
from engine import ChessEngine

class EnginePlayer:
    def __init__(self, engine: ChessEngine):
        self.engine = engine

    def choose_move(self, board:chess.Board):
        return self.engine.choose_move(board)


class DirectLLMPlayer:
    def __init__(self, llm_player):
        self.player = llm_player

    def choose_move(self, board: chess.Board):
        return self.player.choose_move(board)