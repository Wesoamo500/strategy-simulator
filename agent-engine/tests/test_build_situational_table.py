import logging
from pathlib import Path

from simulation.build_situational_table import build_table_from_records, normalize_play, parse_seasons
import simulation.build_situational_table as builder


def test_normalize_play_uses_wpa_and_turnover_columns():
    row = {
        "down": 4,
        "ydstogo": 2,
        "yardline_100": 62,
        "play_type": "pass",
        "air_yards": 3,
        "yards_gained": 4,
        "wpa": 0.08,
        "interception": 1,
    }

    normalized = normalize_play(row)

    assert normalized["play_type"] == "short_pass"
    assert normalized["success"] is True
    assert normalized["turnover"] is True
    assert normalized["wp_delta"] == 0.08


def test_build_table_from_records_writes_duckdb(monkeypatch):
    called = {}

    def fake_writer(groups, output_path):
        called["groups"] = groups
        called["output_path"] = Path(output_path)

    monkeypatch.setattr(builder, "write_groups_to_duckdb", fake_writer)

    records = [
        {
            "down": 4,
            "ydstogo": 2,
            "yardline_100": 62,
            "play_type": "run",
            "yards_gained": 3,
            "wpa": 0.04,
        },
        {
            "down": 4,
            "ydstogo": 2,
            "yardline_100": 62,
            "play_type": "run",
            "yards_gained": 1,
            "wpa": -0.03,
            "fumble_lost": 1,
        },
    ]

    build_table_from_records(records, "data/situational_stats.duckdb")

    assert called["output_path"].suffix == ".duckdb"
    assert len(called["groups"]) >= 1


def test_parse_seasons_accepts_ranges_and_commas():
    assert parse_seasons("2021-2023,2025") == [2021, 2022, 2023, 2025]



def test_build_table_logs_progress(caplog, monkeypatch):
    called = {}

    def fake_writer(groups, output_path):
        called["groups"] = groups

    monkeypatch.setattr(builder, "write_groups_to_duckdb", fake_writer)

    records = [
        {
            "down": 4,
            "ydstogo": 2,
            "yardline_100": 62,
            "play_type": "run",
            "yards_gained": 3,
            "wpa": 0.04,
        }
    ]

    caplog.set_level(logging.INFO)

    build_table_from_records(records, "data/situational_stats.duckdb", progress_interval=1)

    messages = [record.getMessage() for record in caplog.records]
    assert any("Processed 1 rows" in message for message in messages)
    assert any("Wrote 1 plays across 1 buckets" in message for message in messages)


def test_build_table_logs_progress_when_interval_row_is_skipped(caplog, monkeypatch):
    called = {}

    def fake_writer(groups, output_path):
        called["groups"] = groups

    monkeypatch.setattr(builder, "write_groups_to_duckdb", fake_writer)

    records = [
        {
            "down": 4,
            "ydstogo": 2,
            "yardline_100": 62,
            "play_type": "run",
            "yards_gained": 3,
            "wpa": 0.04,
        },
        {"play_type": "kickoff"},
    ]

    caplog.set_level(logging.INFO)

    build_table_from_records(records, "data/situational_stats.duckdb", progress_interval=2)

    messages = [record.getMessage() for record in caplog.records]
    assert any("Processed 2 rows (1 accepted, 1 skipped" in message for message in messages)



def test_normalize_play_keeps_punts_and_field_goals_as_strategy_options():
    punt = normalize_play(
        {
            "down": 4,
            "ydstogo": 8,
            "yardline_100": 65,
            "play_type": "punt",
            "yards_gained": 42,
            "wpa": 0.02,
        }
    )
    field_goal = normalize_play(
        {
            "down": 4,
            "ydstogo": 4,
            "yardline_100": 28,
            "play_type": "field_goal",
            "field_goal_result": "made",
            "wpa": 0.06,
        }
    )

    assert punt["play_type"] == "punt"
    assert punt["success"] is True
    assert field_goal["play_type"] == "field_goal"
    assert field_goal["success"] is True
    assert field_goal["yards"] == 0.0
