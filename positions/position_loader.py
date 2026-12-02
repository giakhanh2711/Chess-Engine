import json
from pathlib import Path

import chess


def _snapshots_from_lines(data, category):
    """Build named FEN positions from SAN opening lines."""
    positions = []

    if data.get("starting_position"):
        board = chess.Board()
        positions.append({
            "name": "starting_position",
            "category": "opening",
            "fen": board.fen(),
        })

    for line in data["lines"]:
        board = chess.Board()
        moves = line["moves"].split()
        requested = data["snapshot_plies"]

        # "end" means the final ply in the SAN sequence.
        plies = sorted({
            len(moves) if p == "end" else int(p)
            for p in requested
        })

        for ply, san in enumerate(moves, start=1):
            board.push_san(san)
            if ply in plies:
                actual_category = category
                positions.append({
                    "name": f'{line["name"]}_ply_{ply}',
                    "category": actual_category,
                    "fen": board.fen(),
                })

    return positions


def load_positions(path="positions"):
    """
    Load one JSON file or all position JSON files in a directory.

    Returns a list of dictionaries with name, category, and fen.
    """
    path = Path(path)
    if path.is_dir():
        files = sorted(path.glob("*.json"))
    else:
        files = [path]

    positions = []

    for file_path in files:
        with file_path.open("r", encoding="utf-8") as f:
            data = json.load(f)

        if isinstance(data, dict) and "lines" in data:
            if file_path.stem == "opening_positions" or "opening" in file_path.stem:
                category = "opening"
            elif file_path.stem == "middlegame_positions" or "middle" in file_path.stem:
                category = "middlegame"
            elif "positions" not in file_path.stem:
                raise ValueError(
                    f"Cannot infer category for opening lines in {file_path}"
                )
            positions.extend(_snapshots_from_lines(data, category))

        elif isinstance(data, list):
            for item in data:
                board = chess.Board(item["fen"])
                if not board.is_valid():
                    raise ValueError(
                        f'Invalid chess position "{item["name"]}" in {file_path}'
                    )
                positions.append({
                    "name": item["name"],
                    "category": item["category"],
                    "fen": board.fen(),
                })
        else:
            raise ValueError(f"Unsupported position-file format: {file_path}")

    # Check generated FENs too, and catch duplicate names.
    seen_names = set()
    for item in positions:
        board = chess.Board(item["fen"])
        if not board.is_valid():
            raise ValueError(f'Invalid position "{item["name"]}": {item["fen"]}')
        if item["name"] in seen_names:
            raise ValueError(f'Duplicate position name: {item["name"]}')
        seen_names.add(item["name"])

    print(positions)
    return positions
