import chess
import configs


PIECE_VALUES = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 5,
    chess.ROOK: 5,
    chess.QUEEN: 9,
    chess.KING: 0,
}


def evaluate(board: chess.Board):
    # Return current white's score
    if board.is_checkmate():
        return -configs.WIN_SCORE if board.turn == chess.WHITE else configs.WIN_SCORE

    if board.is_game_over():
        return 0

    score = 0

    for piece, value in PIECE_VALUES.items():
        score += len(board.pieces(piece, chess.WHITE)) * value
        score -= len(board.pieces(piece, chess.BLACK)) * value

    return score


def alpha_beta(board, depth, alpha, beta):
    # Leaf node or game over
    if depth == 0 or board.is_game_over():
        return evaluate(board)

    if board.turn == chess.WHITE:
        best_score = float("-inf")

        for move in board.legal_moves:
            board.push(move)
            score = alpha_beta(board, depth - 1, alpha, beta)
            board.pop()

            best_score = max(best_score, score)
            alpha = max(alpha, best_score)

            if alpha >= beta:
                break

        return best_score

    else:
        best_score = float('inf')
        
        for move in board.legal_moves:
            board.push(move)
            score = alpha_beta(board, depth - 1, alpha, beta)
            board.pop()
            best_score = min(best_score, score)
            beta = min(beta, best_score)
            if alpha >= beta:
                break

        return best_score


def choose_move(board, depth = 2):
    if board.is_game_over():
        return None

    best_move = None
    
    best_score = float('-inf')
    if board.turn == chess.BLACK:
        best_score = float('inf')

    alpha = float('-inf')
    beta = float('inf')

    for move in board.legal_moves:
        board.push(move)
        score = alpha_beta(board, depth - 1, alpha, beta)
        board.pop()

        if board.turn == chess.WHITE:
            if score > best_score:
                best_score = score
                best_move = move
            alpha = max(alpha, best_score)
        else:
            if score < best_score:
                best_score = score
                best_move = move
            beta = min(beta, best_score)

    return best_move

def play_game(depth = 2):
    board = chess.Board()
    while not board.is_game_over():
        move = choose_move(board, depth)
        if move is None or move not in board.legal_moves:
            raise RuntimeError("Engine returned an invalid move")
        board.push(move)

    print(board)
    print(f"Result: {board.result()}")
    print(f"Termination: {board.outcome().termination}")

if __name__ == "__main__":
    play_game(depth = 3)