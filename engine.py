import chess
import chess.polyglot
import chess.syzygy
import pickle
from pathlib import Path
from dataclasses import dataclass
import os

from evaluation.evaluation import evaluate as classical_evaluate
import configs

import logging

logger = logging.getLogger(__name__)

EXACT, LOWER, UPPER = 0, 1, 2

@dataclass
class TTEntry: # Information for a position
    depth: int
    score: float
    flag: int
    best_move: chess.Move | None

class SearchAborted(Exception):
    pass


def select_dtz_move(
    board: chess.Board,
    tablebase: chess.syzygy.Tablebase,
    max_n_tb: int = 5,
) -> chess.Move | None:
    """Choose a root move using Syzygy DTZ when piece count is within tablebase limits."""
    if board.occupied.bit_count() > max_n_tb or board.castling_rights:
        return None

    best_move: chess.Move | None = None
    best_rank: tuple[int, int] | None = None
    remaining_plies = max(0, 100 - board.halfmove_clock)

    for move in board.legal_moves:
        board.push(move)

        if board.is_checkmate():
            board.pop()
            return move

        try:
            dtz = -tablebase.probe_dtz(board)
        except (chess.syzygy.MissingTableError, KeyError, ValueError):
            board.pop()
            return None

        board.pop()

        if dtz > 0 and dtz <= remaining_plies:
            rank = (2, -dtz)
        elif dtz == 0 or abs(dtz) > remaining_plies:
            rank = (1, 0)
        else:
            rank = (0, -dtz)

        if best_rank is None or rank > best_rank:
            best_rank = rank
            best_move = move

    return best_move


class ChessEngine:
    def __init__(self, evaluator_mode="classical", depth=3, book_path = None,
                 syzygy_path=None, llm_evaluator=None, max_nodes=250_000, max_n_tb = 5, debug=False):
        self.debug = debug
        self.evaluator_mode = evaluator_mode
        self.depth = depth
        self.llm_evaluator = llm_evaluator
        self.max_nodes = max_nodes
        self.nodes = 0
        self.tt = {}
        self.book = None
        self.tablebase = None
        self.max_n_tb = max_n_tb

        if not book_path:
            book_path = os.getenv("POLYGLOT_BOOK") or None
        if not syzygy_path:
            syzygy_path = os.getenv("SYZYGY_PATH") or None
    
        if book_path:
            try:
                self.book = chess.polyglot.open_reader(book_path) # MemoryMappedReader
                logger.info(f"Open opening book successfully at {book_path}")
            except Exception as e:
                logger.info(f"Could not open Polyglot opening book: {e}")
        else:
            logger.info("No opening book file.")

        if syzygy_path:
            try:
                self.tablebase = chess.syzygy.open_tablebase(syzygy_path) # Tablebase
                logger.info(f"Open syzygy Tablebase successfully at {syzygy_path}")
            except Exception as e:
                logger.info(f"Could not open Syzygy tablebase: {e}")
        else:
            logger.info("No syzygy endgame tablebase directory.")


    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()


    def close(self):
        if self.book:
            self.book.close()
        if self.tablebase:
            self.tablebase.close()


    def get_tt_key(self, board: chess.Board):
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


    def is_repetition_sensitive(self, board: chess.Board):
        return board.is_repetition(2)


    def eval_score(self, board: chess.Board, temperature=0.0):
        """
        Score for a position

        Return a score
        """
        if self.evaluator_mode == "llm":
            white_score = self.llm_evaluator.score(board, temperature=temperature)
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
        

    def terminal_score(self, board: chess.Board, ply):
        """
        Utility score at leaf nodes for side-to-move (negamax)
        """
        # 1. Repetition & 50-move draw checks
        if board.halfmove_clock >= 100 or board.is_repetition(2):
            return 0.0

        # 2. Insufficient material draw
        if board.is_insufficient_material():
            return 0.0

        # 3. Checkmate or stalemate (requires checking legal moves)
        if board.is_checkmate():
            return -configs.WIN_SCORE + ply

        if not any(board.legal_moves):
            return 0.0

        return None


    def move_ordering(self, board: chess.Board, tt_move: chess.Move=None):
        """
        tt_move: best move previously stored for that position
        """
        moves = list(board.legal_moves) # List of legal moves
        def scoring(move):
            """
            Scoring a move
            1. If the move is found to be the previously stored as best move for that position -> 10,000,000 points
            """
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


    def quiescence_search(self, board: chess.Board, alpha, beta, ply, qdepth=configs.QUIESCENCE_DEPTH, temperature=0.0):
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
            stand_pat = self.eval_score(board, temperature=temperature)

            if stand_pat >= beta:
                return beta

            alpha = max(alpha, stand_pat)

            if qdepth <= 0:
                return stand_pat

        best_score = -float("inf") if is_checked else alpha

        for move in self.move_ordering(board):
            if not is_checked and not board.is_capture(move) and not move.promotion:
                continue

            board.push(move)
            try:
                score = -self.quiescence_search(
                    board,
                    -beta,
                    -alpha,
                    ply + 1,
                    qdepth - 1,
                    temperature
                )
            finally:
                board.pop()

            best_score = max(best_score, score)

            if score >= beta:
                return beta

            alpha = max(alpha, score)

        return best_score if is_checked else alpha
    

    def search(self, board: chess.Board, depth, alpha, beta, ply, temperature=0.0):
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
            return self.quiescence_search(board, alpha, beta, ply, qdepth=configs.QUIESCENCE_DEPTH, temperature=temperature)
            # return self.eval_score(board, temperature=temperature)

        key = self.get_tt_key(board) # Return information for a chess position
        alpha_orig = alpha
        beta_orig = beta

        use_tt = not self.is_repetition_sensitive(board)
        entry = self.tt.get(key) if use_tt else None
        tt_move = None

        if entry:
            tt_score = self.score_from_tt(entry.score, ply)

            tt_move = entry.best_move

            if entry.depth >= depth:
                if entry.flag == EXACT:
                    return tt_score

                if entry.flag == LOWER:
                    alpha = max(alpha, tt_score)

                elif entry.flag == UPPER:
                    beta = min(beta, tt_score)

                if alpha >= beta:
                    return tt_score

        best_score = -float("inf")
        best_move = None
        for move in self.move_ordering(board, tt_move):
            board.push(move)
            try:
                score = -self.search(board, depth - 1, -beta, -alpha, ply + 1, temperature)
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
            self.tt[key] = TTEntry(depth, self.score_to_tt(best_score, ply), flag, best_move)

        return best_score

    
    def choose_move(self, board: chess.Board, depth=None, use_book=True, temperature=0.0):
        if self.debug:
            logger.info("\n--- choose_move() called ---")
            logger.info("FEN: %s", board.fen())
            logger.info("Game over: %s", board.is_game_over(claim_draw=True))
            logger.info("Legal move count: %s", board.legal_moves.count())

        if use_book and self.book:
            try:
                entry = self.book.weighted_choice(board)
                logger.info("Book move: %s", entry.move)
                return entry.move
            except (IndexError, KeyError):
                pass

        # Use the instance-level self.tablebase opened in __init__
        if self.tablebase is not None and board.occupied.bit_count() <= self.max_n_tb:
            tb_move = select_dtz_move(board, self.tablebase, self.max_n_tb)
            if tb_move is not None:
                logger.info("Syzygy DTZ move: %s", tb_move)
                return tb_move

        max_depth = self.depth if depth is None else depth
        best_move = next(iter(board.legal_moves), None)

        logger.info("Initial fallback move: %s", best_move)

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
                            board, current_depth - 1, -beta, -alpha, 1, temperature
                        )
                    finally:
                        board.pop()

                    if score > current_score:
                        current_score = score
                        current_best = move

                    alpha = max(alpha, score)

            except SearchAborted:
                logger.info("Search aborted at depth: %s", current_depth)
                break

            if current_best is not None:
                best_move = current_best

            logger.info(
                f"Depth {current_depth}: "
                f"best move={current_best}, "
                f"score={current_score}, "
                f"nodes={self.nodes}"
            )

        logger.info("Returning: %s", best_move)
        return best_move

    
    def save_tt(self, path="cache/transposition_table.pkl"):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)

        temp_path = path.with_suffix(".tmp")

        with open(temp_path, "wb") as f:
            pickle.dump(self.tt, f, protocol=pickle.HIGHEST_PROTOCOL)

        temp_path.replace(path)

        logger.info(f"Saved {len(self.tt)} transposition table entries to {path}")


    def load_tt(self, path="cache/experiment_tt/transposition_table.pkl"):
        path = Path(path)

        if not path.exists():
            logger.info(f"No existing transposition table found in {path}")
            return

        try:
            with open(path, "rb") as f:
                self.tt = pickle.load(f)

            logger.info(f"Loaded {len(self.tt)} transposition table entries from {path}")

        except (pickle.UnpicklingError, EOFError, OSError) as e:
            logger.info(f"Could not load transposition table: {e}")


    def score_to_tt(self, score, ply):
        if score > configs.WIN_SCORE - 1000:
            return score + ply

        if score < -configs.WIN_SCORE + 1000:
            return score - ply

        return score


    def score_from_tt(self, score, ply):
        if score > configs.WIN_SCORE - 1000:
            return score - ply

        if score < -configs.WIN_SCORE + 1000:
            return score + ply

        return score


