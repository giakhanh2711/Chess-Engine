# Chess-Engine

## Setup

### 1. Create and activate the virtual environment

**macOS / Linux**
```bash
python3 -m venv venv
source venv/bin/activate
```

**Windows**
```bash
python -m venv venv
venv\Scripts\activate
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

## Running Experiments

### 1. Compare Heuristic Functions Against Stockfish

Run the benchmark to compare the move choices made by different heuristic evaluation functions against Stockfish:

```bash
python3 benchmark_stockfish.py
```

### 2. Compare Heuristic Functions Through Head-to-Head Matches

Run matches between different heuristic evaluation functions:

```bash
python3 experiment.py \
  --positions positions/positions \
  --variants material pst pawn king classical \
  --depth 3 \
  --repeats 1 \
  --max_plies 180 \
  --output results/heuristics_results.csv \
  --game-log results/heuristics_results.jsonl
```

**Configuration:**
- `--positions`: Input positions used for the experiments.
- `--variants`: Heuristic evaluation functions to compare (`material`, `pst`, `pawn`, `king`, `classical`).
- `--depth`: Search depth.
- `--repeats`: Number of repetitions per position.
- `--max_plies`: Maximum number of half-moves per game.
- `--output`: Path to save the experiment results in CSV format.
- `--game-log`: Path to save detailed game logs in JSONL format.

### 3. Compare LLM-as-Evaluator Against LLM-as-Player

Compare two approaches:
- **LLM-as-Evaluator (`llm`)**: Uses an LLM to evaluate chess positions within the search algorithm.
- **LLM-as-Player (`llm_direct`)**: Uses an LLM to directly select moves without the traditional search-based engine.

Run the experiment:

```bash
python3 experiment.py \
  --positions positions/llm_opening_positions.json \
  --variants llm llm_direct \
  --depth 2 \
  --repeats 1 \
  --max_plies 180 \
  --output results/llm/llm_vs_direct.csv \
  --game-log results/llm/llm_vs_direct.jsonl
```

**Configuration:**
- `--positions`: Opening and middlegame positions used for the comparison.
- `--variants`: The two approaches being compared (`llm` and `llm_direct`).
- `--depth`: Search depth (used by the search-based engine).
- `--repeats`: Number of repetitions per position.
- `--max_plies`: Maximum number of half-moves per game.
- `--output`: Path to save the experiment results in CSV format.
- `--game-log`: Path to save detailed game logs in JSONL format.

---

## Results

Experiment outputs are saved in the `results/` directory:

- `.csv`: Summary of match results and statistics.
- `.jsonl`: Detailed game logs, including game information and move-by-move records.
