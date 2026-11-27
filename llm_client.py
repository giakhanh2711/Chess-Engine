import getpass
import os
import re
import chess
from openai import OpenAI, RateLimitError

import configs


class LLMClient:
    def __init__(self, client, base_url, api_key, timeout=45):
        self.model = client
        self.base_url = base_url
        api_key = os.environ.get("TAMU_API_KEY") or getpass.getpass("TAMU_API_KEY: ")
        raw = os.environ.get("CF_COOKIE") or getpass.getpass("CF_COOKIE: ")
        
        self.rate_limited = False
        
        if not self.model or not self.base_url or not self.api_key:
            raise RuntimeError("Set LLM_MODEL, LLM_BASE_URL, and LLM_API_KEY.")
        
        self.client = OpenAI(api_key=api_key, base_url=configs.TAMU_BASE_URL, timeout=timeout, max_retries=0)


    def chat(self, messages, temperature=0.0, max_tokens=16_384):
        if self.rate_limited:
            raise RateLimitError("API rate limit was already reached.", response=None, body=None)
        try:
            response = self.client.chat.completions.create(
                model = self.model,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens
            )

            return response.choices[0].message.content

        except RateLimitError:
            self.rate_limited = True
            print("API rate limit reached. Stopping the experiment.")
            raise


    def close(self):
        self.client.close()


class LLMEvaluator:
    def __init__(self, client: LLMClient, score_limit=1000):
        self.client = client
        self.score_limit = score_limit
        self.cache = {}


    def score(self, board):
        key = board.fen()

        if key in self.cache:
            return self.cache[key]

        prompt = (
            "Evaluate this chess position from White's perspective. "
            "Return ONLY one integer centipawn-like score from -1000 "
            "(decisive for Black) to +1000 (decisive for White). "
            "Use 0 for approximately equal. Do not return a move or explanation.\n"
            f"FEN: {key}\nSide to move: {"White" if board.turn else "Black"}"
            
        )
    
        raw = self.client.chat(messages=[{"role": "system", "content": "You are a careful chess position evaluator."},
                                         {"role": "user", "content": prompt}])

        if not raw:
            raise ValueError("LLM returned an empty evaluation.")

        match = re.search(r"[-+]?\d+", raw)

        if not match:
            raise ValueError(f"LLM did not return an integer score: {raw!r}")

        value = max(-self.score_limit, min(self.score_limit, int(match.group)))

        self.cache[key] = float(value)

        return float(value)


class LLMPlayer:
    def __init__(self, client: LLMClient):
        self.client = client


    def choose_move(self, board: chess.Board):
        legal_moves = [move.uci() for move in board.legal_moves]

        if not legal_moves:
            return None

        prompt = (
            "Choose one legal chess move. You are playing as " \
            f"{'White' if board.turn else 'Black'}. "
            "Evaluate the position yourself and select the move " \
            "you believe is strongest. " \
            "Return ONLY a UCI move from the legal-move list.\n" \
            f"FEN: {board.fen()}\n"
            f"Legal UCI moves: {', '.join(legal_moves)}"
        )

        raw = self.client.chat(messages=[{"role": "system",
                                          "content": ("You are a strong chess player. "
                                                      "Never invent an illegal move.")},
                                         {"role": "user",
                                          "content": prompt}],
                                max_tokens=16_384)

        if not raw:
            raise ValueError("LLM returned an empty move.")

        token = raw.strip().split()[0].strip("`.,;:")

        try:
            move = chess.Move.from_uci(token)
        except ValueError:
            raise ValueError(f"LLM returned an invalide UCI move: {raw!r}")

        if move not in board.legal_moves:
            raise ValueError(f"LLM returned an illegal move: {token}")

        return move