from __future__ import annotations

import argparse
import csv
import logging
from collections.abc import Iterable
from pathlib import Path
from typing import Any

try:
    from simulation.engine import bucket_distance, bucket_yardline
except ModuleNotFoundError:  # Allows `python simulation/build_situational_table.py ...` from repo root.
    from engine import bucket_distance, bucket_yardline


LOGGER = logging.getLogger(__name__)
PASS_DEPTH_CUTOFF = 10
DEFAULT_ANALYTICS_FILENAME = "situational_stats.duckdb"


def resolve_output_path(output_path: str | Path) -> Path:
    path = Path(output_path)
    raw_path = str(output_path)
    if raw_path.endswith(("/", "\\")) or path.suffix == "":
        return path / DEFAULT_ANALYTICS_FILENAME
    return path


def build_table_from_csv(input_csv: str | Path, output_db: str | Path) -> None:
    LOGGER.info("Reading local play-by-play CSV from %s", input_csv)
    with open(input_csv, newline="", encoding="utf-8") as handle:
        build_table_from_records(csv.DictReader(handle), output_db)


def build_table_from_nflreadpy(
    seasons: list[int],
    output_db: str | Path,
    progress_interval: int = 50_000,
) -> None:
    """Download nflverse play-by-play data through nflreadpy and build the analytics table."""
    try:
        import nflreadpy as nfl
    except ImportError as exc:
        raise RuntimeError(
            "nflreadpy is not installed. Install it with `pip install nflreadpy`, "
            "or use --input-csv with an already downloaded nflfastR/nflverse CSV."
        ) from exc

    LOGGER.info("Downloading nflverse play-by-play data for seasons: %s", seasons)
    pbp = nfl.load_pbp(seasons)
    row_count = getattr(pbp, "height", None) or getattr(pbp, "shape", [None])[0]
    if row_count is not None:
        LOGGER.info("Loaded %s play-by-play rows from nflreadpy", row_count)
    else:
        LOGGER.info("Loaded play-by-play data from nflreadpy")
    build_table_from_records(pbp.iter_rows(named=True), output_db, progress_interval=progress_interval)


def build_table_from_records(
    records: Iterable[dict[str, Any]],
    output_db: str | Path,
    progress_interval: int = 50_000,
) -> None:
    output_path = resolve_output_path(output_db)
    groups: dict[tuple, list[dict]] = {}
    skipped = 0
    processed = 0
    LOGGER.info("Building situational stats into %s", output_path)
    for row in records:
        processed += 1
        normalized = normalize_play(row)
        if normalized is None:
            skipped += 1
        else:
            defteam = value_as_text(row.get("defteam")) or None
            # Aggregate bucket (all teams)
            key_all = (
                normalized["down"],
                bucket_distance(normalized["distance"]),
                bucket_yardline(100 - normalized["yardline_100"]),
                normalized["play_type"],
                "any",
                None,  # defteam
            )
            groups.setdefault(key_all, []).append(normalized)
            # Per-opponent bucket
            if defteam:
                key_team = (
                    normalized["down"],
                    bucket_distance(normalized["distance"]),
                    bucket_yardline(100 - normalized["yardline_100"]),
                    normalized["play_type"],
                    "any",
                    defteam,
                )
                groups.setdefault(key_team, []).append(normalized)
        if progress_interval > 0 and processed % progress_interval == 0:
            accepted = processed - skipped
            LOGGER.info(
                "Processed %s rows (%s accepted, %s skipped, %s buckets)",
                processed,
                accepted,
                skipped,
                len(groups),
            )

    if processed and (progress_interval <= 0 or processed % progress_interval != 0):
        accepted = processed - skipped
        LOGGER.info(
            "Processed %s rows (%s accepted, %s skipped, %s buckets)",
            processed,
            accepted,
            skipped,
            len(groups),
        )
    write_groups(groups, output_path)
    written = sum(len(rows) for rows in groups.values())
    LOGGER.info("Wrote %s plays across %s buckets to %s", written, len(groups), output_path)
    if skipped:
        LOGGER.info("Skipped %s rows that were missing required fields or were not supported strategy plays", skipped)


def normalize_play(row: dict[str, Any]) -> dict[str, Any] | None:
    play_type_raw = value_as_text(row.get("play_type"))
    if play_type_raw not in {"run", "pass", "punt", "field_goal"}:
        return None
    if row.get("down") in {None, ""}:
        return None

    distance = value_as_float(row.get("ydstogo"), default=None)
    yardline_100 = value_as_float(row.get("yardline_100"), default=None)
    yards_default = 0.0 if play_type_raw in {"punt", "field_goal"} else None
    yards = value_as_float(row.get("yards_gained"), default=yards_default)
    if distance is None or yardline_100 is None or yards is None:
        return None

    air_yards = value_as_float(row.get("air_yards"), default=0.0)
    if play_type_raw == "pass" and air_yards >= PASS_DEPTH_CUTOFF:
        play_type = "deep_pass"
    elif play_type_raw == "pass":
        play_type = "short_pass"
    elif play_type_raw == "field_goal":
        play_type = "field_goal"
    elif play_type_raw == "punt":
        play_type = "punt"
    else:
        play_type = "run"

    return {
        "down": int(float(row["down"])),
        "distance": distance,
        "yardline_100": yardline_100,
        "play_type": play_type,
        "yards": yards,
        "success": play_success(row, play_type, yards, distance),
        "turnover": is_turnover(row),
        "wp_delta": win_probability_delta(row),
    }



def play_success(row: dict[str, Any], play_type: str, yards: float, distance: float) -> bool:
    if play_type == "field_goal":
        return value_as_text(row.get("field_goal_result")) == "made"
    if play_type == "punt":
        return not is_turnover(row)
    return yards >= distance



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


def aggregate_groups(groups: dict[tuple, list[dict]]) -> list[dict]:
    rows = []
    for key, plays in groups.items():
        yards = [row["yards"] for row in plays]
        mean_yards = sum(yards) / len(yards)
        variance = sum((value - mean_yards) ** 2 for value in yards) / len(yards)
        rows.append(
            {
                "down": key[0],
                "distance_bucket": key[1],
                "yardline_bucket": key[2],
                "play_type": key[3],
                "formation": key[4],
                "defteam": key[5],
                "success_rate": sum(row["success"] for row in plays) / len(plays),
                "mean_yards": mean_yards,
                "stddev_yards": variance**0.5,
                "turnover_rate": sum(row["turnover"] for row in plays) / len(plays),
                "win_probability_delta": sum(row["wp_delta"] for row in plays) / len(plays),
                "sample_size": len(plays),
            }
        )
    return rows


def write_groups(groups: dict[tuple, list[dict]], output_path: str | Path) -> None:
    output_path = resolve_output_path(output_path)
    suffix = output_path.suffix.lower()
    if suffix == ".duckdb":
        write_groups_to_duckdb(groups, output_path)
    elif suffix == ".parquet":
        write_groups_to_parquet(groups, output_path)
    else:
        raise ValueError(
            f"Unsupported analytics output format: {suffix}. Use .duckdb or .parquet."
        )


def write_groups_to_duckdb(groups: dict[tuple, list[dict]], output_db: str | Path) -> None:
    try:
        import duckdb
    except ImportError as exc:
        raise RuntimeError("DuckDB output requires `duckdb`. Install with `pip install duckdb`.") from exc

    Path(output_db).parent.mkdir(parents=True, exist_ok=True)
    rows = aggregate_groups(groups)
    LOGGER.info("Writing %s aggregate buckets to DuckDB", len(rows))
    conn = duckdb.connect(str(output_db))
    try:
        conn.execute(
            """
            CREATE OR REPLACE TABLE situational_stats (
                down INTEGER, distance_bucket VARCHAR, yardline_bucket VARCHAR,
                play_type VARCHAR, formation VARCHAR, defteam VARCHAR,
                success_rate DOUBLE, mean_yards DOUBLE,
                stddev_yards DOUBLE, turnover_rate DOUBLE, win_probability_delta DOUBLE,
                sample_size INTEGER
            )
            """
        )
        if rows:
            conn.executemany(
                "INSERT INTO situational_stats VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [tuple(row[column] for column in STAT_COLUMNS) for row in rows],
            )
    finally:
        conn.close()


def write_groups_to_parquet(groups: dict[tuple, list[dict]], output_path: str | Path) -> None:
    try:
        import polars as pl
    except ImportError as exc:
        raise RuntimeError("Parquet output requires `polars`. Install with `pip install polars`.") from exc

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    rows = aggregate_groups(groups)
    LOGGER.info("Writing %s aggregate buckets to Parquet", len(rows))
    pl.DataFrame(rows, schema=STAT_COLUMNS).write_parquet(output_path)


def is_turnover(row: dict[str, Any]) -> bool:
    if value_as_float(row.get("turnover"), default=0.0) == 1:
        return True
    if value_as_float(row.get("interception"), default=0.0) == 1:
        return True
    if value_as_float(row.get("fumble_lost"), default=0.0) == 1:
        return True
    return False


def win_probability_delta(row: dict[str, Any]) -> float:
    wpa = value_as_float(row.get("wpa"), default=None)
    if wpa is not None:
        return wpa
    wp = value_as_float(row.get("wp"), default=None)
    post_wp = value_as_float(row.get("post_wp"), default=None)
    if wp is not None and post_wp is not None:
        return post_wp - wp
    return 0.0


def value_as_float(value: Any, default: float | None = 0.0) -> float | None:
    if value is None or value == "":
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def value_as_text(value: Any) -> str:
    return "" if value is None else str(value).strip().lower()


def parse_seasons(raw: str) -> list[int]:
    seasons: list[int] = []
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            start, end = part.split("-", 1)
            seasons.extend(range(int(start), int(end) + 1))
        else:
            seasons.append(int(part))
    if not seasons:
        raise ValueError("At least one season is required")
    return seasons


def main() -> None:
    parser = argparse.ArgumentParser(description="Build situational NFL play-calling stats from nflverse data")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--input-csv", help="Local nflfastR/nflverse play-by-play CSV")
    source.add_argument("--seasons", help="Comma/range seasons to download through nflreadpy, e.g. 2021-2024 or 2022,2023")
    parser.add_argument("--output-db", default="data/situational_stats.duckdb", help="Output analytics store: .duckdb recommended; .parquet for portable artifacts")
    parser.add_argument("--progress-interval", type=int, default=50_000, help="Log progress every N input rows")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s - %(message)s")

    if args.input_csv:
        LOGGER.info("Starting situational table build from local CSV")
        with open(args.input_csv, newline="", encoding="utf-8") as handle:
            build_table_from_records(csv.DictReader(handle), args.output_db, progress_interval=args.progress_interval)
    else:
        LOGGER.info("Starting situational table build from nflreadpy")
        build_table_from_nflreadpy(parse_seasons(args.seasons), args.output_db, progress_interval=args.progress_interval)


if __name__ == "__main__":
    main()
