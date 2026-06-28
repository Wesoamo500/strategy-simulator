from fastapi.testclient import TestClient
from fastapi import APIRouter

import api.main as main_module

from api.main import create_app
from orchestrator.state_store import InMemoryStateStore
import api.runs as runs_module


def test_post_runs_rejects_invalid_situation(monkeypatch):
    monkeypatch.setattr(runs_module, "create_state_store", lambda *a, **kw: InMemoryStateStore())
    client = TestClient(create_app(use_background_tasks=False, live_llm=False))

    response = client.post("/runs", json={"down": 5, "distance": 2, "yardline": 50})

    assert response.status_code == 422


def test_run_lifecycle_and_replay(monkeypatch):
    monkeypatch.setattr(runs_module, "create_state_store", lambda *a, **kw: InMemoryStateStore())
    client = TestClient(create_app(use_background_tasks=False, live_llm=False))

    response = client.post(
        "/runs",
        json={
            "down": 4,
            "distance": 2,
            "yardline": 38,
            "quarter": 4,
            "seconds_remaining": 110,
            "score_differential": -4,
            "max_iterations": 2,
        },
    )

    assert response.status_code == 200
    run_id = response.json()["run_id"]

    state_response = client.get(f"/runs/{run_id}")
    assert state_response.status_code == 200
    state = state_response.json()
    assert state["run_id"] == run_id
    assert state["final_report"]

    replay_response = client.get(f"/runs/{run_id}/replay")
    assert replay_response.status_code == 200
    assert len(replay_response.json()["checkpoints"]) >= 4


def test_create_app_passes_explicit_stats_db_path_to_simulation_engine(monkeypatch):
    monkeypatch.setattr(runs_module, "create_state_store", lambda *a, **kw: InMemoryStateStore())

    created = {}

    class FakeSimulationEngine:
        def __init__(self, *, seed, simulations, db_path=None):
            created["seed"] = seed
            created["simulations"] = simulations
            created["db_path"] = db_path

        def evaluate_all_options(self, situation):
            return []

    monkeypatch.setattr(runs_module, "SimulationEngine", FakeSimulationEngine)

    client = TestClient(
        create_app(
            use_background_tasks=False,
            live_llm=False,
            stats_db_path="data/custom.duckdb",
        )
    )
    response = client.post("/quick-eval", json={"down": 4, "distance": 2, "yardline": 38})

    assert response.status_code == 200
    assert created == {"seed": 42, "simulations": 500, "db_path": "data/custom.duckdb"}

def test_create_app_uses_runs_db_path_from_environment(monkeypatch):
    captured = {}

    def fake_create_runs_router(**kwargs):
        captured.update(kwargs)
        return APIRouter()

    monkeypatch.setenv("RUNS_DB_PATH", "postgresql://example.com/env-db")
    monkeypatch.setenv("STATE_STORE_BACKEND", "postgres")
    monkeypatch.setattr(main_module, "create_runs_router", fake_create_runs_router)

    create_app()

    assert captured["db_path"] == "postgresql://example.com/env-db"
    assert captured["state_store_backend"] == "postgres"


