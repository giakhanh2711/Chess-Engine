
import math
import chess
import pytest

import configs
from engine import ChessEngine

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

# ==========================================
# 1. CHECKMATE
# ==========================================

def test_checkmate():
    engine = ChessEngine(evaluator_mode="material")

    try:
        # Black is checkmated.
        board = chess.Board(
            "7k/6Q1/6K1/8/8/8/8/8 b - - 0 1"
        )

        assert board.is_checkmate()

        score = engine.terminal_score(board, ply=0)

        assert score == -configs.WIN_SCORE

    finally:
        engine.close()


# ==========================================
# 2. STALEMATE
# ==========================================

def test_stalemate():
    engine = ChessEngine(evaluator_mode="material")

    try:
        # Black has no legal moves but is not in check.
        board = chess.Board(
            "7k/5Q2/6K1/8/8/8/8/8 b - - 0 1"
        )

        assert board.is_stalemate()

        score = engine.terminal_score(board, ply=0)

        assert score == 0

    finally:
        engine.close()


# ==========================================
# 3. FORCED CHECK EVASION
# ==========================================

def test_forced_check_evasion(monkeypatch):
    engine = ChessEngine(
        evaluator_mode="material",
        depth=1
    )

    try:
        # White is in check from the black rook.
        board = chess.Board(
            "4k3/8/8/8/8/8/4r3/4K3 w - - 0 1"
        )

        assert board.is_check()
        assert board.legal_moves.count() > 0

        original_eval = engine.eval_score

        def checked_eval(position, temperature=0):
            # The engine must not stand pat while in check.
            assert not position.is_check()

            return original_eval(
                position,
                temperature=temperature
            )

        monkeypatch.setattr(engine, "eval_score", checked_eval)

        engine.quiescence_search(
            board,
            alpha=-math.inf,
            beta=math.inf,
            ply=0,
            qdepth=2
        )

    finally:
        engine.close()


# ==========================================
# 4. TACTICAL CAPTURE / RECAPTURE
# ==========================================

def test_quiescence_sees_recapture(monkeypatch):
    engine = ChessEngine(evaluator_mode="material")

    try:
        # White queen can capture the pawn on e5.
        # Black rook can then recapture the queen.
        board = chess.Board(
            "k3r3/8/8/4p3/4Q3/8/8/K7 w - - 0 1"
        )

        evaluated_positions = []

        original_eval = engine.eval_score

        def recording_eval(position, temperature=0):
            evaluated_positions.append(position.copy())

            return original_eval(
                position,
                temperature=temperature
            )

        monkeypatch.setattr(
            engine,
            "eval_score",
            recording_eval
        )

        engine.quiescence_search(
            board,
            alpha=-math.inf,
            beta=math.inf,
            ply=0,
            qdepth=3
        )

        # After Qxe5 and Rxe5:
        # - White queen should be gone.
        # - Black rook should occupy e5.
        recaptured = any(
            position.piece_at(chess.E5)
            == chess.Piece(chess.ROOK, chess.BLACK)
            and position.piece_at(chess.E4) is None
            for position in evaluated_positions
        )

        assert recaptured, (
            "Quiescence did not evaluate the position "
            "after the immediate recapture."
        )

    finally:
        engine.close()


# ==========================================
# 5. THREEFOLD REPETITION
# ==========================================

def test_threefold_repetition():
    engine = ChessEngine(evaluator_mode="material")

    try:
        board = chess.Board()

        # Repeat the same four-ply knight cycle twice.
        moves = [
            "g1f3", "g8f6",
            "f3g1", "f6g8",
            "g1f3", "g8f6",
            "f3g1", "f6g8"
        ]

        for uci in moves:
            board.push_uci(uci)

        assert board.is_repetition(3)

        score = engine.terminal_score(board, ply=0)

        assert score == 0

    finally:
        engine.close()


# ==========================================
# 6. TABLEBASE
# ==========================================

def test_tablebase_wdl():
    engine = ChessEngine(
        evaluator_mode="material",
        max_n_tb=5
    )

    class FakeTablebase:
        def __init__(self, wdl):
            self.wdl = wdl

        def probe_wdl(self, board):
            return self.wdl

        def close(self):
            pass

    try:
        # Three pieces: eligible for a 5-piece tablebase.
        board = chess.Board(
            "7k/8/8/8/8/8/8/KQ6 w - - 0 1"
        )

        # Simulate a tablebase win for the side to move.
        engine.tablebase = FakeTablebase(2)

        score = engine.tablebase_score(board)

        assert score == configs.WIN_SCORE - 100

        # Simulate a draw.
        engine.tablebase = FakeTablebase(0)

        assert engine.tablebase_score(board) == 0

        # Simulate a loss for the side to move.
        engine.tablebase = FakeTablebase(-2)

        assert score is not None
        assert engine.tablebase_score(board) == (
            -configs.WIN_SCORE + 100
        )

    finally:
        engine.close()


# ==========================================
# 7. NODE LIMIT
# ==========================================

def test_node_limit_returns_legal_move():
    engine = ChessEngine(
        evaluator_mode="material",
        depth=5,
        max_nodes=1
    )

    try:
        board = chess.Board()

        move = engine.choose_move(
            board,
            use_book=False
        )

        assert move is not None
        assert move in board.legal_moves

    finally:
        engine.close()


# ==========================================
# 8. TRANSPOSITION TABLE CONSISTENCY
# ==========================================


@pytest.mark.parametrize(
    "fen",
    [
        # Starting position
        chess.STARTING_FEN,

        # Opening position
        "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/"
        "PPPP1PPP/RNBQKB1R w KQkq - 2 3",

        # Tactical position
        "4k3/8/8/4p3/4Q3/8/8/K7 w - - 0 1",

        # Endgame position
        "8/8/8/3k4/8/4K3/4P3/8 w - - 0 1",
    ]
)
def test_tt_consistency(fen):

    board = chess.Board(fen)

    assert board.is_valid()
    assert not board.is_game_over(claim_draw=True)

    engine = ChessEngine(
        evaluator_mode="material",
        depth=3
    )

    try:
        # First search: empty TT
        engine.tt.clear()
        engine.nodes = 0

        score_cold = engine.search(
            board.copy(stack=True),
            depth=3,
            alpha=-math.inf,
            beta=math.inf,
            ply=0
        )

        cold_nodes = engine.nodes

        # Second search: populated TT
        engine.nodes = 0

        score_warm = engine.search(
            board.copy(stack=True),
            depth=3,
            alpha=-math.inf,
            beta=math.inf,
            ply=0
        )

        warm_nodes = engine.nodes
        
        assert score_warm == score_cold

        print("Cold score:", score_cold)
        print("Warm score:", score_warm)
        print("Cold nodes:", cold_nodes)
        print("Warm nodes:", warm_nodes)

    finally:
        engine.close()


@pytest.mark.skipif(
    not os.getenv("SYZYGY_PATH")
    or not Path(os.environ["SYZYGY_PATH"]).is_dir(),
    reason="Real Syzygy tablebase directory not configured"
)
def test_real_syzygy_tablebase():

    syzygy_path = os.environ["SYZYGY_PATH"]

    engine = ChessEngine(
        evaluator_mode="material",
        syzygy_path=syzygy_path,
        max_n_tb=5
    )

    try:
        assert engine.tablebase is not None

        # White has a queen against a lone black king.
        # White to move: theoretical win.
        win_board = chess.Board(
            "7k/8/6K1/8/8/8/8/1Q6 w - - 0 1"
        )

        # Same position, but Black to move.
        # Black is theoretically losing.
        loss_board = chess.Board(
            "7k/8/6K1/8/8/8/8/1Q6 b - - 0 1"
        )

        # King versus king: draw.
        draw_board = chess.Board(
            "7k/8/8/8/8/8/8/K7 w - - 0 1"
        )

        assert win_board.is_valid()
        assert loss_board.is_valid()
        assert draw_board.is_valid()

        win_score = engine.tablebase_score(win_board)
        loss_score = engine.tablebase_score(loss_board)
        draw_score = engine.tablebase_score(draw_board)

        assert win_score == configs.WIN_SCORE - 100
        assert loss_score == -configs.WIN_SCORE + 100
        assert draw_score == 0

    finally:
        engine.close()
