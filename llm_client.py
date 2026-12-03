import getpass
import os
import re
import chess
from dotenv import load_dotenv
from openai import OpenAI, RateLimitError, BadRequestError, APIConnectionError, APIError
import time
import json
import logging
from pathlib import Path

import utils
import configs

Path("results").mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    filename="results/experiment_ab_his_swap.log",
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    filemode="a",
    force=True
)

logger = logging.getLogger(__name__)

class LLMClient:
    def __init__(self,
                 api_url = configs.TAMU_BASE_URL,
                 model_name=configs.SONNET_MODEL,
                 timeout=45):

        load_dotenv(".env")

        self.model = model_name
        self.rate_limited = False

        api_key = os.environ.get("TAMU_API_KEY") or getpass.getpass("TAMU_API_KEY: ")
        raw = os.environ.get("CF_COOKIE") or getpass.getpass("CF_COOKIE: ")

        if not api_key or not raw:
            raise EnvironmentError("Missing credentials.")
        
        self.client = OpenAI(
            api_key=api_key,
            base_url=api_url,
            default_headers={"Cookie": utils.normalize_cf_cookie(raw)},
            timeout=timeout,
            max_retries=0)
        self.last_call = 0.0
        self.cache_hits = 0
        self.cache_misses = 0


    def _visible_content(self, response):
        """Extract visible text from TAMU SSE or OpenAI-compatible responses."""

        if isinstance(response, str):

            if "Cloudflare Access" in response and "Sign in" in response:
                raise RuntimeError(
                    "TAMU gateway returned the Cloudflare sign-in page. "
                    "Refresh CF_COOKIE."
                )

            if response.lstrip().startswith("data:"):
                pieces = []

                for line in response.splitlines():
                    if not line.startswith("data:"):
                        continue

                    payload = line[5:].strip()

                    if not payload or payload == "[DONE]":
                        continue

                    try:
                        event = json.loads(payload)
                    except json.JSONDecodeError:
                        continue

                    for choice in event.get("choices", []):
                        piece = choice.get("delta", {}).get("content")

                        if isinstance(piece, str):
                            pieces.append(piece)

                if pieces:
                    content = "".join(pieces)

                    content = re.sub(
                        r"<think>.*?</think>",
                        "",
                        content,
                        flags=re.DOTALL
                    ).strip()

                    return content

                raise ValueError("No text content found in SSE response.")

            return response.strip()

        if isinstance(response, dict):
            choices = response.get("choices", [])

            if choices:
                return choices[0].get("message", {}).get("content", "") or ""

        try:
            return response.choices[0].message.content or ""

        except (AttributeError, IndexError, KeyError, TypeError) as exc:
            raise TypeError(
                f"Unsupported TAMU response: {type(response).__name__}"
            ) from exc

    
    def chat(self, messages, temperature=0.0, max_tokens=256):
        if self.rate_limited:
            raise RuntimeError("API rate limit was already reached.")

        max_retries = 4
        min_delay = 1.0

        for attempt in range(max_retries):
            try:
                elapsed = time.monotonic() - self.last_call

                if elapsed < min_delay:
                    time.sleep(min_delay - elapsed)

                logger.info(
                    "Sending API request | model=%s | attempt=%d/%d",
                    self.model, attempt + 1, max_retries
                )

                start = time.perf_counter()

                response = self.client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    stream=False
                )

                visible = self._visible_content(response)

                request_time = time.perf_counter() - start
                self.last_call = time.monotonic()

                logger.info(
                    "API response received | time=%.2fs | chars=%d",
                    request_time, len(visible)
                )

                if not visible:
                    raise ValueError("LLM returned empty content.")

                return visible

            except RateLimitError:
                self.rate_limited = True
                logger.error("API rate limit reached.")
                raise

            except BadRequestError:
                logger.exception("API Bad Request")
                raise

            except (APIConnectionError, APIError):
                logger.exception("API request failed")

                if attempt == max_retries - 1:
                    raise

                wait = 2 ** attempt
                logger.info("Retrying in %d seconds...", wait)
                time.sleep(wait)


    def close(self):
        self.client.close()


class LLMEvaluator:
    CACHE_VERSION = 1

    def __init__(
        self,
        client: LLMClient,
        score_limit=1000,
        cache_path="cache/llm_evaluations_swap.json",
        save_interval=10
    ):
        self.client = client
        self.score_limit = score_limit

        self.cache_path = Path(cache_path)
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)

        self.cache = {}
        self.save_interval = save_interval
        self.new_entries = 0

        self.cache_hits = 0
        self.cache_misses = 0
        self.api_calls = 0

        self.load_cache()


    def load_cache(self):
        if not self.cache_path.exists():
            print("No existing LLM cache found.")
            return

        try:
            with open(self.cache_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            # Avoid reusing scores from an incompatible model/configuration.
            if data.get("version") != self.CACHE_VERSION:
                print("LLM cache version mismatch. Starting fresh.")
                return

            if data.get("model") != self.client.model:
                print("LLM model mismatch. Starting fresh.")
                return

            if data.get("score_limit") != self.score_limit:
                print("Score limit mismatch. Starting fresh.")
                return

            for item in data.get("evaluations", []):
                key = (item["fen"], item["temperature"])
                self.cache[key] = float(item["score"])

            print(f"Loaded {len(self.cache)} LLM evaluations.")

        except (json.JSONDecodeError, KeyError, TypeError, ValueError) as e:
            print(f"Could not load LLM cache: {e}")


    def save_cache(self):
        data = {
            "version": self.CACHE_VERSION,
            "model": self.client.model,
            "score_limit": self.score_limit,
            "evaluations": [
                {
                    "fen": fen,
                    "temperature": temperature,
                    "score": score
                }
                for (fen, temperature), score in self.cache.items()
            ]
        }

        temp_path = self.cache_path.with_suffix(".tmp")

        with open(temp_path, "w", encoding="utf-8") as f:
            json.dump(data, f)

        temp_path.replace(self.cache_path)

        self.new_entries = 0

        print(f"Saved {len(self.cache)} LLM evaluations.")


    def score(self, board, temperature=0.0):
        """
        LLM as the evaluator for a position in the engine in place of heuristic functions.
        """
        key = (board.fen(), temperature)

        if key in self.cache:
            logger.info("Cache evaluator hit")
            self.cache_hits += 1
            return self.cache[key]

        self.cache_misses += 1
        prompt = (
            "You are an expert chess position evaluator. "
            "Evaluate the following chess position from White's perspective.\n\n"

            "Return ONLY one integer score between -1000 and +1000. For example:\n"
            "+1000: White has a decisive winning advantage.\n"
            "+500: White has a significant advantage.\n"
            "+100: White has a slight advantage.\n"
            "0: The position is approximately equal.\n"
            "-100: Black has a slight advantage.\n"
            "-500: Black has a significant advantage.\n"
            "-1000: Black has a decisive winning advantage.\n\n"

            "Consider the overall position, including its strategic and "
            "tactical characteristics. Assess the position holistically "
            "and use your chess knowledge to identify relevant advantages "
            "and disadvantages. Do not restrict your evaluation to any "
            "fixed set of factors.\n\n"

            "Always express the score from White's perspective, regardless "
            "of the side to move.\n\n"

            "This is a heuristic centipawn-like evaluation, not an exact "
            "engine centipawn score.\n\n"

            "IMPORTANT OUTPUT FORMAT:\n"
            "Return exactly one integer, optionally preceded by a minus sign. "
            "Do not include explanations, Markdown, asterisks, labels, "
            "punctuation, or code blocks.\n\n"

            f"FEN: {board.fen()}\n"
            f"Side to move: {'White' if board.turn else 'Black'}"
        )

        raw = self.client.chat(messages=[
            {
                "role": "system",
                "content": (
                        "You are a silent chess evaluation engine. "
                        "Output ONLY a single integer between -1000 and 1000. "
                        "Never output words, reasoning, analysis, or punctuation."
                    ),
            },
            {"role": "user", "content": prompt}
        ], temperature=temperature, max_tokens=256)

        if not raw:
            raise ValueError("LLM returned an empty evaluation.")

        match = re.fullmatch(r"\s*\*{0,}\s*[-+]?\d+\s*\*{0,}\s*", raw)

        if not match:
            raise ValueError(
                f"LLM did not return a single integer score: {raw!r}"
            )

        value = max(
            -self.score_limit,
            min(self.score_limit, int(match.group().strip()))
        )

        self.cache[key] = float(value)
        self.new_entries += 1

        # Save every 10 new evaluations.
        if self.new_entries >= self.save_interval:
            self.save_cache()

        return float(value)


class LLMPlayer:
    def __init__(self, client: LLMClient):
        self.client = client


    def choose_move(self, board: chess.Board, temperature=0.0, max_tokens=256):
        legal_moves = [move.uci() for move in board.legal_moves]

        if not legal_moves:
            return None

        move_history = board.move_stack

        move_history_san = []
        temp_board = board.root()

        for move in move_history:
            move_history_san.append(temp_board.san(move))
            temp_board.push(move)

        history = " ".join(move_history_san)

        prompt = (
            "You are an expert chess player. "
            f"You are playing as {'White' if board.turn else 'Black'}. "
            "Choose the strongest move in the current position.\n\n"

            "Analyze the position using your chess knowledge. "
            "Consider the possible consequences of your move and "
            "the opponent's likely responses. Use your own judgment "
            "to identify the most promising move.\n\n"

            "You MUST choose exactly one move from the legal-move list below.\n\n"

            "IMPORTANT OUTPUT FORMAT:\n"
            "Return ONLY the selected move in UCI format. "
            "Do not include explanations, Markdown, labels, "
            "or any additional text.\n\n"

            f"Move history (SAN): {history}\n\n"
            f"FEN: {board.fen()}\n"
            f"Only choose moves from this list: Legal UCI moves: {', '.join(legal_moves)}"
        )
        
        raw = self.client.chat(messages=[{"role": "system", "content": "You are a strong chess player. "},
                                         {"role": "user", "content": prompt}],
                                max_tokens=max_tokens,
                                temperature=temperature)

        if not raw:
            raise ValueError("LLM returned an empty move.")

        # Find all UCI-formatted tokens in the response
        candidates = re.findall(r"\b[a-h][1-8][a-h][1-8][qrbn]?\b", raw.lower())

        # Filter to moves that are actually legal on the current board
        valid_candidates = [c for c in candidates if c in legal_moves]

        if valid_candidates:
            # Take the last mentioned legal move (handles chain-of-thought output)
            return chess.Move.from_uci(valid_candidates[-1])

        raise ValueError(f"LLM returned no legal move. Raw output: {raw!r}")