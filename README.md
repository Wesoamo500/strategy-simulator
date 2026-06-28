# Strategy Simulator

A cyclic multi-agent orchestration prototype for NFL fourth-down strategy decisions.

Implemented scope:

- Custom graph executor with cycle support: `coach -> simulate -> critic -> coach/report`.
- State-store abstraction with PostgreSQL for run state and checkpoints.
- Deterministic simulation engine with bucket fallback for sparse situations.
- Offline deterministic Coach/Critic/Report nodes for reproducible local runs and tests.
- Optional NVIDIA NIM wrapper using the OpenAI-compatible client when `NVIDIA_API_KEY` is configured.
- FastAPI backend with run creation, state lookup, replay, history, SSE events, and instant quick-eval.
- CLI for local non-frontend demos.
- **Confidence intervals** (p10/p90) for yards gained and WPA on every simulation.
- **Opponent-specific stats** — filter simulation data by defensive team when available.
- **Game-context-aware coaching** — urgency detection, risk tolerance, timeout awareness.
- **Structured JSON reports** with decision, confidence intervals, risk factors, and game context.
- **Quick-eval endpoint** for sub-second pre-computed results across all viable play types.
- **In-memory caching** of simulation results for repeated lookups.

Frontend is intentionally not implemented yet.

## Run Locally

```bash
python cli.py --down 4 --distance 2 --yardline 38 --score-differential -4 --seconds-remaining 110 --timeouts-remaining 1 --opponent-team KC
```

Start the API with the DuckDB analytics store explicitly selected:

```bash
STATS_DB_PATH=data/situational_stats.duckdb uvicorn api.main:app --reload
```

On PowerShell:

```powershell
$env:STATS_DB_PATH="data/situational_stats.duckdb"
uvicorn api.main:app --reload
```

### Quick Eval (instant, no agent loop)

```bash
curl -X POST http://localhost:8000/quick-eval \
  -H "Content-Type: application/json" \
  -d '{"down": 4, "distance": 2, "yardline": 38, "score_differential": -4, "seconds_remaining": 110, "timeouts_remaining": 1}'
```

Returns all viable play options ranked by WPA in sub-second time.

## Game Situation Parameters

| Parameter | Description | Default |
|-----------|-------------|---------|
| `down` | Current down (1-4) | 4 |
| `distance` | Yards to first down | 2 |
| `yardline` | Offensive field position (1-99) | 38 |
| `score_differential` | Your score minus opponent | 0 |
| `seconds_remaining` | Seconds left in game | 120 |
| `quarter` | Current quarter (1-5) | 4 |
| `timeouts_remaining` | Your timeouts left (0-3) | 3 |
| `opponent_timeouts` | Opponent timeouts left (0-3) | 3 |
| `opponent_team` | Defensive team abbreviation | None |
| `is_home` | Home team advantage | true |



## Runtime State Storage

PostgreSQL is used for run state, checkpoints, and event storage:

```bash
pip install "psycopg[binary]"
python cli.py --runs-db-path postgresql://user:password@localhost:5432/strategy_sim
```

The backend uses the same setting through environment variables:

```bash
RUNS_DB_PATH=postgresql://user:password@localhost:5432/strategy_sim
STATE_STORE_BACKEND=postgres
```

The football analytics store at `data/situational_stats.duckdb` is separate from run state. `RUNS_DB_PATH` stores orchestration checkpoints, events, replay history, and final run state; `--stats-db-path` controls the simulator's historical football data source.

## Analytics Storage

Recommended layout:

```text
Postgres        -> orchestration run state, checkpoints, events, reports
DuckDB          -> queryable situational_stats analytics store
Parquet         -> portable/versioned aggregate artifacts
```

Build DuckDB for runtime simulation:

```bash
python simulation/build_situational_table.py --seasons 2020-2024 --output-db data/situational_stats.duckdb
```

Build Parquet as a portable artifact:

```bash
python simulation/build_situational_table.py --seasons 2020-2024 --output-db data/situational_stats.parquet
```

The simulator can read `.duckdb` and `.parquet` files via `--stats-db-path`.

## Getting NFL Data

The easiest path is to use nflverse's Python loader package, `nflreadpy`, instead of manually downloading release files from GitHub.

```bash
pip install nflreadpy duckdb polars
python simulation/build_situational_table.py --seasons 2021-2024 --output-db data/situational_stats.duckdb
```

You can also use a local nflfastR/nflverse play-by-play CSV:

```bash
python simulation/build_situational_table.py --input-csv path/to/play_by_play.csv --output-db data/situational_stats.duckdb
```

What this data contributes to the project:

- `down`, `ydstogo`, and `yardline_100` become the situation buckets used by the simulator.
- `play_type`, plus `air_yards` for pass depth, maps plays into `run`, `short_pass`, `deep_pass`, `punt`, and `field_goal` strategy options.
- `yards_gained` gives success rate and yards-gained distributions.
- `interception`, `fumble_lost`, or `turnover` estimate turnover risk.
- `wpa` is used as the win-probability delta, so the simulator is grounded in nflverse's historical play-by-play analytics rather than LLM guesses.
- `defteam` enables opponent-specific tendency filtering for targeted recommendations.

The recommended analytics store is `data/situational_stats.duckdb`. The builder can also write portable Parquet artifacts with `--output-db data/situational_stats.parquet`. The simulator loads the format based on extension and falls back to bundled sample stats only when the analytics store is missing.

## Validate

```bash
python -m pytest -p no:cacheprovider tests
```

## Architecture: What The System Evaluates

```
Game Situation (expanded)
├── down, distance, yardline
├── score_differential, quarter, seconds_remaining
├── timeouts_remaining, opponent_timeouts
├── opponent_team (for tendency filtering)
└── is_home

Simulation Output (per play option)
├── success_rate
├── mean_yards
├── win_probability_delta
├── turnover_rate + turnover_impact (field position context)
├── confidence_interval {yards_p10, yards_p90, wpa_p10, wpa_p90}
└── risk_score (0-1 composite)

Report Output (structured JSON)
├── decision + formation
├── rationale
├── simulation metrics + confidence intervals
├── risk_factors[]
├── critic_verdict
├── game_context summary
└── alternatives_considered count
```

## Evidence Notes

The bundled simulator stats are baseline sample data so the project is runnable without downloading nflfastR data. To ground results in real historical data, run `simulation/build_situational_table.py` against an nflfastR play-by-play CSV and replace/load the resulting table in the simulation layer. No real NVIDIA model availability is asserted here; model IDs are configurable and should be checked against NVIDIA's official catalog before live use.
