
import json
from pathlib import Path

file_path = Path("game_logs.jsonl")


def print_chess_moves(moves):
    print(f"{'Move':<8}{'White':<15}{'Black':<15}")
    print("-" * 38)

    for i in range(0, len(moves), 2):
        move_number = i // 2 + 1

        white_move = moves[i]["san"]
        black_move = moves[i + 1]["san"] if i + 1 < len(moves) else ""

        print(f"{move_number:<8}{white_move:<15}{black_move:<15}")


with file_path.open("r", encoding="utf-8") as file:
    for line_number, line in enumerate(file, start=1):
        if not line.strip():
            continue

        game = json.loads(line)

        print("=" * 80)
        print(f"GAME {game['game_id']}")
        print("=" * 80)

        # Print game information
        for key, value in game.items():
            if key != "moves":
                print(f"{key}: {value}")

        # Print moves in a readable format
        print("\nMOVES:")
        print_chess_moves(game["moves"])
        print("\nFINAL POSITION:")
        print(game["final_fen"])
        print(f"Result: {game['result']}")
        print(f"Termination: {game['termination']}")
        print()
