
import chess
import chess.engine
from engine import ChessEngine

STOCKFISH_PATH = "/opt/homebrew/bin/stockfish"

def test_stockfish():
    # Start Stockfish
    stockfish = chess.engine.SimpleEngine.popen_uci(STOCKFISH_PATH)

    # Display Stockfish information
    print("Stockfish:", stockfish.id["name"])

    # Create a chess position
    board = chess.Board()

    # Ask Stockfish to analyze the position
    info = stockfish.analyse(
        board,
        chess.engine.Limit(depth=12)
    )

    # Get its recommended move
    best_move = info["pv"][0]

    print("Stockfish best move:", board.san(best_move))
    print("Evaluation:", info["score"].white())

    # Close Stockfish
    stockfish.quit()


def compare_with_stockfish(depth=3):
    # Start both engines
    stockfish = chess.engine.SimpleEngine.popen_uci(STOCKFISH_PATH)

    my_engine = ChessEngine(
        evaluator_mode="classical",
        depth=depth
    )

    try:
        # Test position
        board = chess.Board()

        # Ask Stockfish for its best move
        stockfish_info = stockfish.analyse(
            board,
            chess.engine.Limit(depth=12)
        )

        stockfish_move = stockfish_info["pv"][0]

        # Ask your engine for its move
        my_move = my_engine.choose_move(
            board,
            use_book=False
        )

        print("\n===== ENGINE COMPARISON =====")
        print("Position:", board.fen())
        print("Your engine:", board.san(my_move))
        print("Stockfish:", board.san(stockfish_move))

        # Evaluate Stockfish's best move
        root_color = board.turn
        best_score = stockfish_info["score"].pov(root_color).score(
            mate_score=100000
        )

        # Evaluate the position after your engine's move
        board.push(my_move)

        if board.is_checkmate():
            your_score = 100000
        elif board.is_game_over(claim_draw=True):
            your_score = 0
        else:
            candidate_info = stockfish.analyse(
                board,
                chess.engine.Limit(depth=11)
            )

            your_score = candidate_info["score"].pov(root_color).score(
                mate_score=100000
            )

        # Calculate evaluation loss
        loss = best_score - your_score

        print("Stockfish best score:", best_score)
        print("Your move score:", your_score)
        print("Evaluation loss:", loss)

        if my_move == stockfish_move:
            print("Your engine chose Stockfish's recommended move!")
        elif loss <= 50:
            print("Your engine chose a different but potentially reasonable move.")
        else:
            print("Your engine may have missed a stronger move.")

    finally:
        my_engine.close()
        stockfish.quit()


if __name__ == "__main__":
    compare_with_stockfish(4)
