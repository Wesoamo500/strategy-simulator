from __future__ import annotations

import os
import random
from pathlib import Path
from statistics import mean


DEFAULT_STATS_DB_PATH = "data/situational_stats.duckdb"


DEFAULT_STATS = [
    {
        "down": 4,
        "distance_bucket": "short",
        "yardline_bucket": "own",
        "play_type": "run",
        "formation": "any",
        "defteam": None,
        "success_rate": 0.58,
        "mean_yards": 3.0,
        "stddev_yards": 1.7,
        "turnover_rate": 0.015,
        "win_probability_delta": 0.045,
        "sample_size": 500,
    },
    {
        "down": 4,
        "distance_bucket": "short",
        "yardline_bucket": "own",
        "play_type": "short_pass",
        "formation": "any",
        "defteam": None,
        "success_rate": 0.62,
        "mean_yards": 4.4,
        "stddev_yards": 3.2,
        "turnover_rate": 0.025,
        "win_probability_delta": 0.06,
        "sample_size": 500,
    },
    {
        "down": 4,
        "distance_bucket": "medium",
        "yardline_bucket": "own",
        "play_type": "short_pass",
        "formation": "any",
        "defteam": None,
        "success_rate": 0.47,
        "mean_yards": 5.5,
        "stddev_yards": 4.0,
        "turnover_rate": 0.03,
        "win_probability_delta": 0.025,
        "sample_size": 400,
    },
    {
        "down": 4,
        "distance_bucket": "long",
        "yardline_bucket": "own",
        "play_type": "deep_pass",
        "formation": "any",
        "defteam": None,
        "success_rate": 0.28,
        "mean_yards": 11.0,
        "stddev_yards": 8.0,
        "turnover_rate": 0.06,
        "win_probability_delta": -0.01,
        "sample_size": 300,
    },
    {
        "down": 4,
        "distance_bucket": "long",
        "yardline_bucket": "own",
        "play_type": "punt",
        "formation": "special_teams",
        "defteam": None,
        "success_rate": 0.96,
        "mean_yards": 42.0,
        "stddev_yards": 8.0,
        "turnover_rate": 0.01,
        "win_probability_delta": 0.015,
        "sample_size": 500,
    },
    {
        "down": 4,
        "distance_bucket": "medium",
        "yardline_bucket": "red_zone",
        "play_type": "field_goal",
        "formation": "special_teams",
        "defteam": None,
        "success_rate": 0.82,
        "mean_yards": 0.0,
        "stddev_yards": 0.0,
        "turnover_rate": 0.0,
        "win_probability_delta": 0.035,
        "sample_size": 350,
    },
]


class SimulationEngine:
    def __init__(
        self,
        stats: list[dict] | None = None,
        seed: int = 42,
        simulations: int = 1000,
        db_path: str | Path | None = None,
    ):
        if stats is not None:
            self.stats = stats
        else:
            loaded_stats = load_stats(db_path or os.getenv("STATS_DB_PATH", DEFAULT_STATS_DB_PATH))
            self.stats = [*loaded_stats, *DEFAULT_STATS] if loaded_stats else DEFAULT_STATS
        self.seed = seed
        self.simulations = simulations
        self._cache: dict[tuple, dict] = {}

    def evaluate(self, game_situation: dict, proposal: dict) -> dict:
        cache_key = self._cache_key(game_situation, proposal)
        if cache_key in self._cache:
            return self._cache[cache_key]

        stat, fallback_used, matched_bucket = self._lookup(game_situation, proposal)
        rng = random.Random(self.seed)
        yards = []
        successes = 0
        turnovers = 0
        wpa_samples = []
        distance = float(game_situation.get("distance", 1))

        for _ in range(self.simulations):
            turnover = rng.random() < float(stat["turnover_rate"])
            gained = max(0.0, rng.gauss(float(stat["mean_yards"]), float(stat["stddev_yards"])))
            model_success = rng.random() < float(stat["success_rate"])
            if stat["play_type"] in {"punt", "field_goal"}:
                success = (not turnover) and model_success
            else:
                success = (not turnover) and gained >= distance and model_success
            yards.append(gained)
            successes += int(success)
            turnovers += int(turnover)
            # Approximate per-sim WPA
            if success:
                wpa_samples.append(float(stat["win_probability_delta"]))
            elif turnover:
                wpa_samples.append(-abs(float(stat["win_probability_delta"])) * 2)
            else:
                wpa_samples.append(-abs(float(stat["win_probability_delta"])) * 0.5)

        success_rate = successes / self.simulations
        turnover_rate = turnovers / self.simulations
        base_success_rate = max(float(stat["success_rate"]), 0.01)
        win_probability_delta = float(stat["win_probability_delta"]) * (success_rate / base_success_rate)

        # Confidence intervals
        sorted_yards = sorted(yards)
        sorted_wpa = sorted(wpa_samples)
        p10_idx = int(self.simulations * 0.1)
        p90_idx = int(self.simulations * 0.9)

        result = {
            "play_type": proposal.get("play_type"),
            "formation": proposal.get("formation"),
            "success_rate": round(success_rate, 4),
            "mean_yards": round(mean(yards), 3),
            "turnover_rate": round(turnover_rate, 4),
            "turnover_impact": _turnover_field_position_cost(game_situation),
            "win_probability_delta": round(win_probability_delta, 4),
            "confidence_interval": {
                "yards_p10": round(sorted_yards[p10_idx], 2),
                "yards_p90": round(sorted_yards[p90_idx], 2),
                "wpa_p10": round(sorted_wpa[p10_idx], 4),
                "wpa_p90": round(sorted_wpa[p90_idx], 4),
            },
            "risk_score": round(_compute_risk_score(turnover_rate, game_situation), 3),
            "sample_size": int(stat["sample_size"]),
            "fallback_used": fallback_used,
            "matched_bucket": matched_bucket,
            "simulations": self.simulations,
        }
        self._cache[cache_key] = result
        return result

    def evaluate_all_options(self, game_situation: dict) -> list[dict]:
        """Pre-compute all viable play types for a situation."""
        options = _viable_play_types(game_situation)
        results = []
        for play_type, formation in options:
            proposal = {"play_type": play_type, "formation": formation}
            results.append(self.evaluate(game_situation, proposal))
        return sorted(results, key=lambda r: r["win_probability_delta"], reverse=True)

    def _cache_key(self, situation: dict, proposal: dict) -> tuple:
        return (
            situation.get("down"),
            situation.get("distance"),
            situation.get("yardline"),
            situation.get("opponent_team"),
            proposal.get("play_type"),
            proposal.get("formation"),
        )

    def _lookup(self, situation: dict, proposal: dict) -> tuple[dict, bool, dict]:
        down = int(situation.get("down", 4))
        distance_bucket = bucket_distance(float(situation.get("distance", 1)))
        yardline_bucket = bucket_yardline(float(situation.get("yardline", 50)))
        play_type = proposal.get("play_type", "short_pass")
        formation = proposal.get("formation", "any")
        opponent_team = situation.get("opponent_team")

        bucket_info = {"down": down, "distance_bucket": distance_bucket, "yardline_bucket": yardline_bucket, "play_type": play_type}

        # Try opponent-specific first
        if opponent_team:
            opponent_match = [
                row for row in self.stats
                if row["down"] == down
                and row["distance_bucket"] == distance_bucket
                and row["yardline_bucket"] == yardline_bucket
                and row["play_type"] == play_type
                and row.get("defteam") == opponent_team
            ]
            if opponent_match:
                return best_stat(opponent_match), False, {**bucket_info, "match_level": "opponent_specific"}

        exact = [
            row for row in self.stats
            if row["down"] == down
            and row["distance_bucket"] == distance_bucket
            and row["yardline_bucket"] == yardline_bucket
            and row["play_type"] == play_type
            and row["formation"] == formation
        ]
        if exact:
            return best_stat(exact), False, {**bucket_info, "match_level": "exact"}

        broader = [
            row for row in self.stats
            if row["down"] == down
            and row["distance_bucket"] == distance_bucket
            and row["yardline_bucket"] == yardline_bucket
            and row["play_type"] == play_type
        ]
        if broader:
            return best_stat(broader), True, {**bucket_info, "match_level": "ignore_formation"}

        same_play_type = [
            row for row in self.stats
            if row["down"] == down and row["play_type"] == play_type
        ]
        if same_play_type:
            return best_stat(same_play_type), True, {**bucket_info, "match_level": "down_and_play_type"}

        same_distance = [
            row for row in self.stats
            if row["down"] == down and row["distance_bucket"] == distance_bucket
        ]
        if same_distance:
            return best_stat(same_distance), True, {**bucket_info, "match_level": "down_and_distance"}

        return best_stat(self.stats), True, {**bucket_info, "match_level": "global_fallback"}


def _turnover_field_position_cost(situation: dict) -> str:
    """Describe what a turnover means in this field position."""
    yardline = float(situation.get("yardline", 50))
    if yardline >= 60:
        return "critical: opponent gets ball in scoring position"
    if yardline >= 40:
        return "high: opponent starts in plus territory"
    return "moderate: opponent starts in own territory"


def _compute_risk_score(turnover_rate: float, situation: dict) -> float:
    """0-1 risk score combining turnover probability with game context."""
    score_diff = float(situation.get("score_differential", 0))
    seconds = float(situation.get("seconds_remaining", 120))
    yardline = float(situation.get("yardline", 50))

    # Base risk from turnovers
    risk = turnover_rate * 3.0

    # Field position amplifies risk
    if yardline >= 60:
        risk *= 1.5

    # Leading late = higher risk of going for it
    if score_diff > 0 and seconds < 300:
        risk *= 1.3

    return min(risk, 1.0)


def _viable_play_types(situation: dict) -> list[tuple[str, str]]:
    """Return play_type/formation pairs that make sense for the situation."""
    yardline = float(situation.get("yardline", 50))
    distance = float(situation.get("distance", 2))
    options = []

    # Always consider going for it
    if distance <= 2:
        options.append(("run", "heavy personnel"))
    if distance <= 6:
        options.append(("short_pass", "shotgun bunch"))
    options.append(("deep_pass", "shotgun spread"))

    # Special teams options
    if yardline < 60:
        options.append(("punt", "special_teams"))
    if yardline >= 55:
        options.append(("field_goal", "special_teams"))

    return options


def bucket_distance(distance: float) -> str:
    if distance <= 2:
        return "short"
    if distance <= 6:
        return "medium"
    return "long"


def bucket_yardline(yardline: float) -> str:
    if yardline < 50:
        return "own"
    if yardline < 80:
        return "midfield"
    return "red_zone"


STAT_COLUMNS = [
    "down",
    "distance_bucket",
    "yardline_bucket",
    "play_type",
    "formation",
    "defteam",
    "success_rate",
    "mean_yards",
    "stddev_yards",
    "turnover_rate",
    "win_probability_delta",
    "sample_size",
]


def load_stats(db_path: str | Path) -> list[dict]:
    path = Path(db_path)
    if not path.exists():
        return []
    suffix = path.suffix.lower()
    if suffix == ".duckdb":
        return load_stats_from_duckdb(path)
    if suffix == ".parquet":
        return load_stats_from_parquet(path)
    return []


def load_stats_from_duckdb(db_path: str | Path) -> list[dict]:
    try:
        import duckdb
    except ImportError as exc:
        raise RuntimeError("DuckDB stats loading requires `duckdb`. Install with `pip install duckdb`.") from exc

    conn = duckdb.connect(str(db_path), read_only=True)
    try:
        rows = conn.execute(
            """
            SELECT down, distance_bucket, yardline_bucket, play_type, formation,
                   defteam, success_rate, mean_yards, stddev_yards, turnover_rate,
                   win_probability_delta, sample_size
            FROM situational_stats
            """
        ).fetchall()
    finally:
        conn.close()
    return [dict(zip(STAT_COLUMNS, row)) | {"_source_priority": 1} for row in rows]


def load_stats_from_parquet(parquet_path: str | Path) -> list[dict]:
    try:
        import polars as pl
    except ImportError as exc:
        raise RuntimeError("Parquet stats loading requires `polars`. Install with `pip install polars`.") from exc

    rows = pl.read_parquet(parquet_path).to_dicts()
    return [{**row, "_source_priority": 1} for row in rows]


def best_stat(rows: list[dict]) -> dict:
    return max(rows, key=lambda row: (int(row.get("_source_priority", 0)), int(row["sample_size"])))
