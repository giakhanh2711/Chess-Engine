import chess
from engine import ChessEngine

def test_engine_choose_move():
    engine = ChessEngine(evaluator_mode="classical", depth=2)

    board = chess.Board()

    for i in range(100):
        if board.is_game_over(claim_draw=True):
            board = chess.Board()

        move = engine.choose_move(board)

        assert move is not None, "Engine returned None"
        assert move in board.legal_moves, f"Illegal move: {move}"

        board.push(move)

    print("Legal move test passed!")

    engine.close()


def test_engine_choose_checkmate_move():
    board = chess.Board(
        "7k/6pp/5KQ1/8/8/8/8/8 w - - 0 1"
    )

    mating_moves = []

    for move in board.legal_moves:
        board.push(move)

        if board.is_checkmate():
            mating_moves.append(move)

        board.pop()

    print("Available checkmate moves:",
          [board.san(move) for move in mating_moves])

    assert mating_moves, "Test position has no checkmate-in-one move"

    engine = ChessEngine(evaluator_mode="material", depth=2)

    move = engine.choose_move(board, use_book=False)

    print("Engine chosen move:", board.san(move))

    assert move in mating_moves, "Engine did not find checkmate in one"

    print("Checkmate test passed!")

    engine.close()


def test_engine_knows_to_capture():
    board = chess.Board(
    "4k3/8/8/8/8/8/4q3/4K3 w - - 0 1"
    )

    engine = ChessEngine(evaluator_mode="material", depth=2)

    move = engine.choose_move(board, use_book=False)

    print("Chosen move:", board.san(move))

    assert board.is_capture(move)

    print("Capture test passed!")

    engine.close()


def test_engine_budget_limit():
    engine = ChessEngine(
    evaluator_mode="classical",
    depth=5,
    max_nodes=100
    )

    board = chess.Board()

    move = engine.choose_move(board, use_book=False)

    print("Move:", move)
    print("Nodes:", engine.nodes)

    assert move in board.legal_moves
    assert engine.nodes <= 100

    engine.close()


def test_engine_choose_move_depth():
    board = chess.Board()

    for depth in [1, 2, 3, 4]:
        engine = ChessEngine(
            evaluator_mode="classical",
            depth=depth
        )

        move = engine.choose_move(board, use_book=False)

        print(
            f"Depth: {depth}, "
            f"Move: {board.san(move)}, "
            f"Nodes: {engine.nodes}"
        )

        engine.close()


# if __name__ == "__main__":
#     engine_choose_move()
#     engine_choose_checkmate_move()
#     engine_knows_to_capture()
#     engine_budget_limit()
#     engine_choose_move_depth()