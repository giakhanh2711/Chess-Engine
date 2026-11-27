
import json
from pathlib import Path
from datetime import datetime, timezone


class GameLogger:
    def __init__(self, output_path="results/game_logs.jsonl"):
        self.output_path = Path(output_path)
        self.output_path.parent.mkdir(
            parents=True, exist_ok=True
        )

    def log_game(
        self,
        game_id,
        variant_a,
        variant_b,
        white_variant,
        black_variant,
        start_board,
        final_board,
        moves,
        result,
        termination,
        depth,
        position_id,
        repeat,
        color_swapped,
    ):
        record = {
            "game_id": game_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "variant_a": variant_a,
            "variant_b": variant_b,
            "white": white_variant,
            "black": black_variant,
            "position_id": position_id,
            "repeat": repeat,
            "color_swapped": color_swapped,
            "depth": depth,
            "starting_fen": start_board.fen(),
            "moves": moves,
            "final_fen": final_board.fen(),
            "result": result,
            "termination": termination,
        }

        with self.output_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")
