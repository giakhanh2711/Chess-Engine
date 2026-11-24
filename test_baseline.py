import chess
from baseline import evaluate, choose_move
import configs

def test_initial_position():
    board = chess.Board()
    assert evaluate(board) == 0 # is score white, score white = score black


def test_move_is_legal():
    board = chess.Board()
    move = choose_move(board, depth=2)
    assert move is not None
    assert move in board.legal_moves


def test_board_restored_after_search():
    board = chess.Board()
    original_fen = board.fen()
    choose_move(board, depth=2)
    assert board.fen() == original_fen


def test_checkmate():
    board = chess.Board("7k/6Q1/5K2/8/8/8/8/8 b - - 0 1")
    score = evaluate(board)
    assert score == -configs.WIN_SCORE

