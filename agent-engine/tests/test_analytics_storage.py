from pathlib import Path

import pytest

import simulation.build_situational_table as builder
import simulation.engine as engine_module
from simulation.engine import SimulationEngine


SAMPLE_GROUPS = {
    (4, "short", "own", "run", "any", None): [
        {"yards": 3.0, "success": True, "turnover": False, "wp_delta": 0.04},
        {"yards": 1.0, "success": False, "turnover": True, "wp_delta": -0.03},
    ]
}


def test_aggregate_groups_returns_portable_rows():
    rows = builder.aggregate_groups(SAMPLE_GROUPS)

    assert rows == [
        {
            "down": 4,
            "distance_bucket": "short",
            "yardline_bucket": "own",
            "play_type": "run",
            "formation": "any",
            "defteam": None,
            "success_rate": 0.5,
            "mean_yards": 2.0,
            "stddev_yards": 1.0,
            "turnover_rate": 0.5,
            "win_probability_delta": 0.005000000000000001,
            "sample_size": 2,
        }
    ]


def test_write_groups_dispatches_duckdb_by_extension(monkeypatch):
    called = {}

    def fake_writer(groups, output_path):
        called["groups"] = groups
        called["output_path"] = Path(output_path)

    monkeypatch.setattr(builder, "write_groups_to_duckdb", fake_writer)

    builder.write_groups(SAMPLE_GROUPS, "data/situational_stats.duckdb")

    assert called["groups"] == SAMPLE_GROUPS
    assert called["output_path"].suffix == ".duckdb"


def test_write_groups_dispatches_parquet_by_extension(monkeypatch):
    called = {}

    def fake_writer(groups, output_path):
        called["groups"] = groups
        called["output_path"] = Path(output_path)

    monkeypatch.setattr(builder, "write_groups_to_parquet", fake_writer)

    builder.write_groups(SAMPLE_GROUPS, "data/situational_stats.parquet")

    assert called["groups"] == SAMPLE_GROUPS
    assert called["output_path"].suffix == ".parquet"


def test_write_groups_rejects_unknown_extension():
    with pytest.raises(ValueError, match="Unsupported analytics output format"):
        builder.write_groups(SAMPLE_GROUPS, "data/situational_stats.txt")


def test_load_stats_dispatches_duckdb_by_extension(monkeypatch):
    monkeypatch.setattr(Path, "exists", lambda self: True)
    monkeypatch.setattr(engine_module, "load_stats_from_duckdb", lambda path: [{"play_type": "run"}])

    assert engine_module.load_stats("data/situational_stats.duckdb") == [{"play_type": "run"}]


def test_load_stats_dispatches_parquet_by_extension(monkeypatch):
    monkeypatch.setattr(Path, "exists", lambda self: True)
    monkeypatch.setattr(engine_module, "load_stats_from_parquet", lambda path: [{"play_type": "punt"}])

    assert engine_module.load_stats("data/situational_stats.parquet") == [{"play_type": "punt"}]


def test_simulation_engine_uses_generic_stats_loader(monkeypatch):
    loaded = [
        {
            "down": 4,
            "distance_bucket": "short",
            "yardline_bucket": "own",
            "play_type": "run",
            "formation": "any",
            "defteam": None,
            "success_rate": 0.9,
            "mean_yards": 3.0,
            "stddev_yards": 1.0,
            "turnover_rate": 0.0,
            "win_probability_delta": 0.1,
            "sample_size": 10,
            "_source_priority": 1,
        }
    ]
    monkeypatch.setattr(engine_module, "load_stats", lambda path: loaded)

    engine = SimulationEngine(db_path="data/situational_stats.duckdb", seed=1, simulations=20)
    result = engine.evaluate({"down": 4, "distance": 1, "yardline": 40}, {"play_type": "run", "formation": "any"})

    assert result["sample_size"] == 10


def test_resolve_output_path_defaults_directory_to_duckdb_file():
    assert builder.resolve_output_path("data/") == Path("data") / "situational_stats.duckdb"


def test_write_groups_defaults_directory_output_to_duckdb(monkeypatch):
    called = {}

    def fake_writer(groups, output_path):
        called["groups"] = groups
        called["output_path"] = Path(output_path)

    monkeypatch.setattr(builder, "write_groups_to_duckdb", fake_writer)

    builder.write_groups(SAMPLE_GROUPS, "data/")

    assert called["groups"] == SAMPLE_GROUPS
    assert called["output_path"] == Path("data") / "situational_stats.duckdb"
