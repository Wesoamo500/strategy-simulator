"""Integration tests: full graph execution and structured report validation."""
import json

import pytest

from agents.coach import CoachNode
from agents.critic import CriticNode
from agents.report_writer import ReportWriterNode
from orchestrator.core import GraphState
from orchestrator.executor import GraphExecutor
from orchestrator.nodes import SimulateNode
from orchestrator.state_store import InMemoryStateStore
from simulation.engine import SimulationEngine


def _build_executor(store):
    engine = SimulationEngine(seed=42, simulations=200)
    nodes = {
        "coach": CoachNode(),
        "simulate": SimulateNode(engine),
        "critic": CriticNode(),
        "report": ReportWriterNode(),
    }
    return GraphExecutor(nodes=nodes, entry="coach", state_store=store)


class TestFullGraphExecution:
    def test_converges_and_produces_report(self):
        store = InMemoryStateStore()
        executor = _build_executor(store)
        state = GraphState(
            run_id="integration-1",
            game_situation={
                "down": 4, "distance": 2, "yardline": 38,
                "score_differential": -4, "seconds_remaining": 110,
                "quarter": 4, "timeouts_remaining": 1, "opponent_timeouts": 3,
            },
            max_iterations=5,
        )
        final = executor.run(state)

        assert not final.failed
        assert final.final_report is not None
        assert final.iteration >= 1

    def test_report_is_valid_json(self):
        store = InMemoryStateStore()
        executor = _build_executor(store)
        state = GraphState(
            run_id="integration-2",
            game_situation={
                "down": 4, "distance": 2, "yardline": 38,
                "score_differential": -4, "seconds_remaining": 110,
                "quarter": 4, "timeouts_remaining": 1, "opponent_timeouts": 3,
            },
            max_iterations=5,
        )
        final = executor.run(state)
        report = json.loads(final.final_report)

        # Validate report structure
        assert "decision" in report
        assert "formation" in report
        assert "rationale" in report
        assert "simulation" in report
        assert "confidence_interval" in report["simulation"]
        assert "risk_factors" in report
        assert "game_context" in report
        assert "alternatives_considered" in report
        assert report["alternatives_considered"] >= 1

    def test_report_simulation_metrics(self):
        store = InMemoryStateStore()
        executor = _build_executor(store)
        state = GraphState(
            run_id="integration-3",
            game_situation={
                "down": 4, "distance": 5, "yardline": 55,
                "score_differential": 0, "seconds_remaining": 600,
                "quarter": 3, "timeouts_remaining": 3,
            },
            max_iterations=3,
        )
        final = executor.run(state)
        report = json.loads(final.final_report)

        sim = report["simulation"]
        assert 0 <= sim["success_rate"] <= 1
        assert sim["turnover_rate"] >= 0
        assert "turnover_impact" in sim
        assert 0 <= sim["risk_score"] <= 1
        ci = sim["confidence_interval"]
        assert ci["yards_p90"] >= ci["yards_p10"]

    def test_checkpoints_saved_for_every_node(self):
        store = InMemoryStateStore()
        executor = _build_executor(store)
        state = GraphState(
            run_id="integration-4",
            game_situation={"down": 4, "distance": 2, "yardline": 38},
            max_iterations=2,
        )
        executor.run(state)

        history = store.history("integration-4")
        nodes_visited = [h["node"] for h in history]
        # Should always visit: entry coach, coach, simulate, critic, and then either loop or report
        assert "coach" in nodes_visited
        assert "simulate" in nodes_visited
        assert "critic" in nodes_visited

    def test_desperate_scenario_still_converges(self):
        store = InMemoryStateStore()
        executor = _build_executor(store)
        state = GraphState(
            run_id="integration-5",
            game_situation={
                "down": 4, "distance": 15, "yardline": 25,
                "score_differential": -14, "seconds_remaining": 45,
                "quarter": 4, "timeouts_remaining": 0,
            },
            max_iterations=5,
        )
        final = executor.run(state)
        assert not final.failed
        assert final.final_report is not None

    def test_leading_conservative_scenario(self):
        store = InMemoryStateStore()
        executor = _build_executor(store)
        state = GraphState(
            run_id="integration-6",
            game_situation={
                "down": 4, "distance": 8, "yardline": 30,
                "score_differential": 14, "seconds_remaining": 180,
                "quarter": 4, "timeouts_remaining": 2,
            },
            max_iterations=3,
        )
        final = executor.run(state)
        report = json.loads(final.final_report)
        # Leading big late: should recommend punt or conservative play
        assert report["decision"] in ("punt", "run", "short_pass")


class TestQuickEvalAPI:
    def test_quick_eval_returns_options(self, monkeypatch):
        from fastapi.testclient import TestClient
        from api.main import create_app
        import api.runs as runs_module

        monkeypatch.setattr(runs_module, "create_state_store", lambda *a, **kw: InMemoryStateStore())

        client = TestClient(create_app(use_background_tasks=False))
        response = client.post("/quick-eval", json={
            "down": 4, "distance": 3, "yardline": 50,
            "score_differential": -3, "seconds_remaining": 200,
        })
        assert response.status_code == 200
        data = response.json()
        assert "options" in data
        assert len(data["options"]) >= 2
        # Check they're sorted by WPA
        wpas = [o["win_probability_delta"] for o in data["options"]]
        assert wpas == sorted(wpas, reverse=True)

    def test_quick_eval_rejects_invalid_team(self, monkeypatch):
        from fastapi.testclient import TestClient
        from api.main import create_app
        import api.runs as runs_module

        monkeypatch.setattr(runs_module, "create_state_store", lambda *a, **kw: InMemoryStateStore())

        client = TestClient(create_app(use_background_tasks=False))
        response = client.post("/quick-eval", json={
            "down": 4, "distance": 3, "yardline": 50,
            "opponent_team": "INVALID_TEAM",
        })
        assert response.status_code == 422

    def test_health_endpoint(self, monkeypatch):
        from fastapi.testclient import TestClient
        from api.main import create_app
        import api.runs as runs_module

        monkeypatch.setattr(runs_module, "create_state_store", lambda *a, **kw: InMemoryStateStore())

        client = TestClient(create_app(use_background_tasks=False))
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json()["status"] == "healthy"
