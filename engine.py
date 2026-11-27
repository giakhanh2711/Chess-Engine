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

class SearchAborted(Exception):
    pass


class ChessEngine:
    def __init__(self, evaluator_mode="classical", depth=3, book_path = None,
                 syzygy_path=None, llm_evaluator=None, max_nodes=250_000, max_n_tb = 5):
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


    def get_tt_key(self, board):
        temp_board = board.root()

        # Store positions since the last irreversible move.
        history = [temp_board._transposition_key()]

        for move in board.move_stack:
            irreversible = temp_board.is_irreversible(move)
            temp_board.push(move)

            if irreversible:
                history = []

            history.append(temp_board._transposition_key())

        return (
            board._transposition_key(),
            board.halfmove_clock,
            tuple(history),
        )


    def visit_node(self):
        if self.nodes >= self.max_nodes:
            raise SearchAborted
        self.nodes += 1


    def is_repetition_sensitive(self, board):
        return board.is_repetition(2)


    def eval_score(self, board: chess.Board):
        """
        Score for a position

        Return a score
        """
        if self.evaluator_mode == "llm":
            white_score = self.llm_evaluator.score(board)
        else:
            white_score = classical_evaluate(board, self.evaluator_mode)
        return white_score if board.turn else -white_score


    def tablebase_score(self, board: chess.Board):
        """
        Theorically precomputed score WDL for a board's position

        Return: final win score
        """

        # Cannot give theorically precomputated score
        if self.tablebase is None or board.occupied.bit_count() > self.max_n_tb:
            return None

        if board.castling_rights:
            return None
        
        try:
            wdl = self.tablebase.probe_wdl(board)
            if wdl == 2:
                return configs.WIN_SCORE - 100
            elif wdl == -2:
                return -configs.WIN_SCORE + 100
            return 0.0
        except (KeyError, ValueError):
            return None


    def probe_tablebase_wdl(self, board):
        if self.tablebase is None:
            return None

        if board.occupied.bit_count() > self.max_n_tb:
            return None

        if board.castling_rights:
            return None

        try:
            return self.tablebase.probe_wdl(board)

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
                attacker = board.piece_at(move.from_square)
                if board.is_en_passant(move):
                    victim_value = configs.VICTIM_VALUES[chess.PAWN]
                else:
                    victim = board.piece_at(move.to_square)
                    victim_value = configs.VICTIM_VALUES[victim.piece_type]
                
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
        self.visit_node()
       
        terminal = self.terminal_score(board, ply)

        # 1. Game is ended, return the score
        if terminal is not None:
            return terminal

        # 2. If the current position can be solved using the endgame tablebase
        tb_score = self.tablebase_score(board)

        if tb_score is not None:
            return tb_score

        is_checked = board.is_check()
            
        if not is_checked:
            # 1. Evaluate the current position's score value
            stand_pat = self.eval_score(board)

            if stand_pat >= beta:
                return beta

            alpha = max(alpha, stand_pat)

            if qdepth <= 0:
                return stand_pat

        limited_check = is_checked and qdepth <= 0 and check_extensions <= 0

        best_score = -float("inf") if is_checked else alpha

        for move in self.move_ordering(board):
            if not is_checked and not board.is_capture(move) and not move.promotion:
                continue

            board.push(move)
            try:
                if limited_check:
                    child_score = self.terminal_score(board, ply + 1)
                    if child_score is None:
                        child_score = self.tablebase_score(board)
                    if child_score is None:
                        child_score = self.eval_score(board)
                    score = -child_score
                else:
                    next_extensions = check_extensions
                    if is_checked and qdepth <= 0:
                        next_extensions -= 1
                    score = -self.quiescence_search(board, -beta, -alpha, ply + 1, qdepth - 1, next_extensions)
            finally:
                board.pop()

            best_score = max(best_score, score)
            if score >= beta:
                return beta

            alpha = max(alpha, score)

        return best_score if is_checked else alpha
    

    def search(self, board: chess.Board, depth, alpha, beta, ply):
        """
        Return score of a complete game
        """
        self.visit_node()
        
        terminal = self.terminal_score(board, ply)
        if terminal is not None:
            return terminal

        tb = self.tablebase_score(board)
        if tb is not None:
            return tb

        if depth <= 0:
            return self.quiescence_search(board, alpha, beta, ply, qdepth=8, check_extensions=4)

        key = self.get_tt_key(board) # Return information for a chess position
        alpha_orig = alpha
        beta_orig = beta

        use_tt = not self.is_repetition_sensitive(board)
        entry = self.tt.get(key) if use_tt else None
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
            try:
                score = -self.search(board, depth - 1, -beta, -alpha, ply + 1)
            finally:
                board.pop()

            if score > best_score:
                best_move = move
                best_score = score

            alpha = max(alpha, score)
            if alpha >= beta:
                break

        if best_score <= alpha_orig:
            flag = UPPER
        elif best_score >= beta_orig:
            flag = LOWER
        else:
            flag = EXACT

        if use_tt:
            self.tt[key] = TTEntry(depth, best_score, flag, best_move)

        return best_score


    def choose_move_ori(self, board:chess.Board, depth=None, use_book=True):
        if board.is_game_over(claim_draw=True):
            return None

        if use_book and self.book:
            try:
                entry = self.book.weighted_choice(board)
                return entry.move
            except (IndexError, KeyError):
                pass

        max_depth = self.depth if depth is None else depth
        best_move = next(iter(board.legal_moves), None)
        self.nodes = 0
        for current_depth in range(1, max_depth + 1):
            alpha = -float("inf")
            beta = float("inf")
            current_best = None
            current_score = -float("inf")

            tt_move = None
            key = self.get_tt_key(board)
            if not self.is_repetition_sensitive(board) and key in self.tt:
                tt_move = self.tt[key].best_move
            try:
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

            except SearchAborted:
                break

            if current_best is not None:
                best_move = current_best

        return best_move

    
    def choose_move(self, board: chess.Board, depth=None, use_book=True):
        print("\n--- choose_move() called ---")
        print("FEN:", board.fen())
        print("Game over:", board.is_game_over(claim_draw=True))
        print("Legal move count:", board.legal_moves.count())

        if board.is_game_over(claim_draw=True):
            print("Position is game over. Returning None.")
            return None

        if use_book and self.book:
            try:
                entry = self.book.weighted_choice(board)
                print("Book move:", entry.move)
                return entry.move
            except (IndexError, KeyError):
                pass

        max_depth = self.depth if depth is None else depth
        best_move = next(iter(board.legal_moves), None)

        print("Initial fallback move:", best_move)

        self.nodes = 0

        for current_depth in range(1, max_depth + 1):
            alpha = -float("inf")
            beta = float("inf")
            current_best = None
            current_score = -float("inf")

            tt_move = None
            key = self.get_tt_key(board)

            if not self.is_repetition_sensitive(board) and key in self.tt:
                tt_move = self.tt[key].best_move

            try:
                for move in self.move_ordering(board, tt_move):
                    board.push(move)
                    try:
                        score = -self.search(
                            board, current_depth - 1, -beta, -alpha, 1
                        )
                    finally:
                        board.pop()

                    if score > current_score:
                        current_score = score
                        current_best = move

                    alpha = max(alpha, score)

            except SearchAborted:
                print("Search aborted at depth:", current_depth)
                break

            if current_best is not None:
                best_move = current_best

            print(
                f"Depth {current_depth}: "
                f"best move={current_best}, "
                f"score={current_score}, "
                f"nodes={self.nodes}"
            )

        print("Returning:", best_move)
        return best_move

