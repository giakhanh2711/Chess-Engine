import chess
import chess.polyglot
import chess.syzygy
from dataclasses import dataclass
from evaluation.evaluation import evaluate as classical_evaluate

import configs

EXACT, LOWER, UPPER = 0, 1, 2

@dataclass
class TTEntry: # Information for a position
    depth: int
    score: float
    flag: int
    best_move: chess.Move | None


class ChessEngine:
    def __init__(self, evaluator_mode="classical", depth=3, book_path = None,
                 syzygy_path=None, llm_evaluator=None, max_nodes=250_000, max_n_tb = 6):
        self.evaluator_mode = evaluator_mode
        self.depth = depth
        self.llm_evaluator = llm_evaluator
        self.max_nodes = max_nodes
        self.nodes = 0
        self.tt = {}
        self.book = None
        self.tablebase = None
        self.max_n_tb = max_n_tb

        if book_path:
            try:
                self.book = chess.polyglot.open_reader(book_path) # MemoryMappedReader
            except Exception as e:
                print(f"Could not open Polyglot opening book: {e}")

        if syzygy_path:
            try:
                self.tablebase = chess.syzygy.open_tablebase(syzygy_path) # Tablebase
            except Exception as e:
                print(f"Could not open Syzygy tablebase: {e}")


    def close(self):
        if self.book:
            self.book.close()
        if self.tablebase:
            self.tablebase.close()


    def eval_score(self, board):
        """
        Score for a position

        Return a score
        """
        if self.evaluator_mode == "llm":
            return self.llm_evaluator.score(board)
        return classical_evaluate(board, self.evaluator_mode)


    def tablebase_score(self, board: chess.Board):
        """
        Theorically precomputed score WDL for a board's position

        Return: final win score
        """

        # Cannot give theorically precomputated score
        if self.tablebase is None or board.occupied.bit_count() > self.max_n_tb:
            return None

        try:
            wdl = self.tablebase.probe_wdl(board)
            if wdl > 0:
                return configs.WIN_SCORE - 100
            if wdl < 0:
                return -configs.WIN_SCORE + 100
            return 0.0
        except (KeyError, ValueError):
            return None


    def terminal_score(self, board: chess.Board, ply):
        if board.is_checkmate():
            return -configs.WIN_SCORE + ply

        # Game ends for reasons other than checkmate
        if board.is_game_over(claim_draw=True):
            return 0.0

        return None


    def move_ordering(self, board: chess.Board, tt_move: chess.Move=None):
        """
        tt_move: best move previously stored for that position
        """
        moves = list(board.legal_moves) # List of legal moves
        def scoring(move):
            if move == tt_move:
                return 10_000_000

            value = 0

            # 1. If move is a capture, how many points can it get?
            if board.is_capture(move):
                victim = board.piece_at(move.to_square)
                attacker = board.piece_at(move.from_square)
                victim_value = 100 if not victim else configs.VICTIM_VALUES[victim.piece_type]
                attacker_value = 100 if not attacker else configs.VICTIM_VALUES[attacker.piece_type]

                value += 100_000 + 10 * victim_value - attacker_value

            # 2. If a move make a promotion: it get very high value
            if move.promotion:
                value += 80_000 + move.promotion

            # 3. A check move
            if board.gives_check(move):
                value += 5_000

            return value

        moves.sort(key=scoring, reverse=True)
        return moves


    def quiescence_search(self, board: chess.Board, alpha, beta, ply, qdepth=8, check_extensions=4):
        self.nodes += 1
        terminal = self.terminal_score(board, ply)

        # 1. Game is ended, return the score
        if terminal is not None:
            return terminal

        # 2. If the current position can be solved using the endgame tablebase
        tb_score = self.tablebase_score(board)

        if tb_score is not None:
            return tb_score

        is_checked = board.is_check()

        if is_checked:
            stand_pat = -float("inf")

            if qdepth <= 0 and check_extensions <= 0:
                for move in self.move_ordering(board):
                    board.push(move)
                    child_score = self.terminal_score(board, ply + 1)

                    if child_score is None:
                        child_score = self.tablebase_score(board)

                    if child_score is None:
                        child_score = self.eval_score(board)

                        if not board.turn:
                            child_score *= -1

                    score -= child_score
                    board.pop()

                    if score >= beta:
                        return beta

                    alpha = max(alpha, score)

                return alpha
            
        else:
            # 1. Evaluate the current position's score value
            stand_pat = self.eval_score(board)

            if not board.turn: # Black's turn
                stand_pat *= -1

            if stand_pat >= beta:
                return beta

            alpha = max(alpha, stand_pat)

            if qdepth <= 0:
                return stand_pat

        for move in self.move_ordering(board):
            if not is_checked and not board.is_capture(move) and not move.promotion:
                continue

            board.push(move)
            next_extensions = check_extensions

            if is_checked and qdepth <= 0:
                next_extensions -= 1

            score = -self.quiescence_search(board, -beta, -alpha, ply + 1, qdepth-1, next_extensions)
            board.pop()
            if score >= beta:
                return beta
            alpha = max(alpha, score)
        
        return alpha


    def search(self, board: chess.Board, depth, alpha, beta, ply):
        self.nodes += 1
        terminal = self.terminal_score(board, ply)
        if terminal is not None:
            return terminal

        tb = self.tablebase_score(board)
        if tb is not None:
            return tb

        # Node budget is exhausted
        if self.nodes >= self.max_nodes:
            value = self.eval_score(board)
            return value if board.turn else -value

        if depth <= 0:
            return self.quiescence_search(board, alpha, beta, ply, qdepth=8, check_extensions=4)

        key = board._transposition_key() # Return information for a chess position
        alpha_orig = alpha
        beta_orig = beta
        entry = self.tt.get(key)
        tt_move = None

        if entry:
            tt_move = entry.best_move
            if entry.depth >= depth:
                if entry.flag == EXACT:
                    return entry.score
                if entry.flag == LOWER:
                    alpha = max(alpha, entry.score)
                elif entry.flag == UPPER:
                    beta = min(beta, entry.score)
                if alpha >= beta:
                    return entry.score

        best_score = -float("inf")
        best_move = None
        for move in self.move_ordering(board, tt_move):
            board.push(move)
            score = -self.search(board, depth - 1, -beta, -alpha, ply + 1)
            board.pop()

            if score > best_score:
                best_move = move
                best_score = score

            alpha = max(alpha, score)
            if alpha >= beta:
                break

            if self.nodes >= self.max_nodes:
                break

        if best_score <= alpha_orig:
            flag = UPPER
        elif best_score >= beta_orig:
            flag = LOWER
        else:
            flag = EXACT

        self.tt[key] = TTEntry(depth, best_score, flag, best_move)

        return best_score


    def choose_move(self, board:chess.Board, depth=None, use_book=True):
        if board.is_game_over(claim_draw=True):
            return None

        if use_book and self.book:
            try:
                entry = self.book.weighted_choice(board)
                return entry.move
            except (IndexError, KeyError):
                pass

        max_depth = depth or self.depth
        best_move = None
        self.nodes = 0
        for current_depth in range(1, max_depth + 1):
            alpha = -float("inf")
            beta = float("inf")
            current_best = None
            current_score = -float("inf")

            tt_move = None
            key = board._transposition_key() 
            if key in self.tt:
                tt_move = self.tt[key].best_move

            for move in self.move_ordering(board, tt_move):
                board.push(move)
                try:
                    score = -self.search(board, current_depth - 1, -beta, -alpha, 1)
                finally:
                    board.pop()

                if score > current_score:
                    current_score = score
                    current_best = move
                alpha = max(alpha, score)

                if self.nodes >= self.max_nodes:
                    break

            if current_best is not None:
                best_move = current_best

            if self.nodes >= self.max_nodes:
                break

        return best_move

    

        

