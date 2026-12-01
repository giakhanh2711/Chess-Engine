import json
from pathlib import Path
from datetime import datetime, timezone


class GameLogger:
    def __init__(self, output_path="results/game_logs.jsonl"):
        self.output_path = Path(output_path)
        self.output_path.parent.mkdir(parents=True, exist_ok=True)

    def _write(self, record):
        record["timestamp"] = datetime.now(timezone.utc).isoformat()

        with self.output_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")
            f.flush()

    def log_game_start(
        self, game_id, variant_a, variant_b,
        white_variant, black_variant, start_board,
        position_id, repeat, color_swapped, depth
    ):
        self._write({
            "event": "game_start",
            "game_id": game_id,
            "variant_a": variant_a,
            "variant_b": variant_b,
            "white": white_variant,
            "black": black_variant,
            "position_id": position_id,
            "repeat": repeat,
            "color_swapped": color_swapped,
            "depth": depth,
            "starting_fen": start_board.fen()
        })

    def log_move(self, game_id, move):
        self._write({
            "event": "move",
            "game_id": game_id,
            **move
        })

    def log_game_end(
        self, game_id, final_board, result, termination, moves_count
    ):
        self._write({
            "event": "game_end",
            "game_id": game_id,
            "final_fen": final_board.fen(),
            "result": result,
            "termination": termination,
            "moves_count": moves_count
        })