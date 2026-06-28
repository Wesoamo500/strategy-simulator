"""Tests for structured logging and report writer structured output."""
import json
import logging

import pytest

from agents.report_writer import ReportWriterNode
from orchestrator.core import GraphState
from orchestrator.logging_config import CorrelatedFormatter, set_run_id, get_run_id, get_logger


class TestCorrelatedLogging:
    def test_set_and_get_run_id(self):
        set_run_id("test-run-123")
        assert get_run_id() == "test-run-123"

    def test_formatter_injects_run_id(self):
        set_run_id("fmt-test")
        formatter = CorrelatedFormatter(fmt="[%(run_id)s] %(message)s")
        record = logging.LogRecord(
            name="test", level=logging.INFO, pathname="", lineno=0,
            msg="hello", args=(), exc_info=None,
        )
        output = formatter.format(record)
        assert "[fmt-test]" in output

    def test_formatter_shows_dash_when_no_run_id(self):
        set_run_id(None)
        formatter = CorrelatedFormatter(fmt="[%(run_id)s] %(message)s")
        record = logging.LogRecord(
            name="test", level=logging.INFO, pathname="", lineno=0,
            msg="hello", args=(), exc_info=None,
        )
        output = formatter.format(record)
        assert "[-]" in output

    def test_get_logger_namespaced(self):
        logger = get_logger("test_module")
        assert logger.name == "strategy_sim.test_module"


class TestReportWriterStructuredOutput:
    def _make_state(self):
        return GraphState(
            run_id="report-test",
            game_situation={
                "down": 4, "distance": 2, "yardline": 38,
                "score_differential": -4, "seconds_remaining": 110,
                "timeouts_remaining": 1, "quarter": 4,
            },
            iteration=2,
            proposals=[
                {"play_type": "run", "formation": "heavy", "rationale": "first try", "confidence": 0.6},
                {"play_type": "short_pass", "formation": "shotgun trips", "rationale": "adjusted", "confidence": 0.7},
            ],
            simulation_results=[
                {
                    "play_type": "run", "success_rate": 0.4, "win_probability_delta": 0.02,
                    "turnover_rate": 0.03, "turnover_impact": "moderate", "mean_yards": 2.5,
                    "confidence_interval": {"yards_p10": 0.5, "yards_p90": 5.0, "wpa_p10": -0.01, "wpa_p90": 0.04},
                    "risk_score": 0.15,
                },
                {
                    "play_type": "short_pass", "success_rate": 0.55, "win_probability_delta": 0.05,
                    "turnover_rate": 0.025, "turnover_impact": "moderate", "mean_yards": 5.2,
                    "confidence_interval": {"yards_p10": 1.0, "yards_p90": 10.0, "wpa_p10": -0.005, "wpa_p90": 0.06},
                    "risk_score": 0.12,
                },
            ],
            critiques=[
                {"decision": "revise", "feedback": "Need higher upside", "confidence": 0.7, "risk_factors": ["Low WPA"]},
                {"decision": "approve", "feedback": "Acceptable", "confidence": 0.75, "risk_factors": []},
            ],
            converged=True,
        )

    def test_report_is_valid_json(self):
        node = ReportWriterNode()
        result = node.run(self._make_state())
        report = json.loads(result.state_patch["final_report"])
        assert isinstance(report, dict)

    def test_report_has_all_required_fields(self):
        node = ReportWriterNode()
        result = node.run(self._make_state())
        report = json.loads(result.state_patch["final_report"])

        required_keys = {"decision", "formation", "rationale", "status", "iterations",
                         "simulation", "risk_factors", "critic_verdict", "game_context",
                         "alternatives_considered"}
        assert required_keys.issubset(set(report.keys()))

    def test_report_simulation_has_confidence_interval(self):
        node = ReportWriterNode()
        result = node.run(self._make_state())
        report = json.loads(result.state_patch["final_report"])
        ci = report["simulation"]["confidence_interval"]
        assert "yards_p10" in ci
        assert "wpa_p90" in ci

    def test_report_deduplicates_risk_factors(self):
        state = self._make_state()
        # Add duplicate risk factors across critiques
        state = GraphState(**{
            **state.to_dict(),
            "critiques": [
                {"decision": "revise", "feedback": "x", "confidence": 0.7, "risk_factors": ["High turnover", "Low WPA"]},
                {"decision": "approve", "feedback": "y", "confidence": 0.7, "risk_factors": ["High turnover"]},
            ],
        })
        node = ReportWriterNode()
        result = node.run(state)
        report = json.loads(result.state_patch["final_report"])
        assert report["risk_factors"].count("High turnover") == 1

    def test_report_game_context(self):
        node = ReportWriterNode()
        result = node.run(self._make_state())
        report = json.loads(result.state_patch["final_report"])
        ctx = report["game_context"]
        assert ctx["score_differential"] == -4
        assert ctx["seconds_remaining"] == 110
        assert ctx["timeouts_remaining"] == 1

    def test_report_next_node_is_none(self):
        node = ReportWriterNode()
        result = node.run(self._make_state())
        assert result.next_node is None

class FakeReportClient:
    def __init__(self):
        self.calls = []

    def chat_tool_call(self, model, messages, tool_schema):
        self.calls.append({"model": model, "messages": messages, "tool_schema": tool_schema})
        return {
            "decision": "short_pass",
            "formation": "shotgun trips",
            "rationale": "Live model narrative",
            "critic_verdict": "Live model critic summary",
            "risk_factors": ["Live risk"],
        }


def test_report_writer_uses_live_client_when_provided():
    fake_client = FakeReportClient()
    node = ReportWriterNode(nim_client=fake_client, model="report-model")

    result = node.run(TestReportWriterStructuredOutput()._make_state())
    report = json.loads(result.state_patch["final_report"])

    assert len(fake_client.calls) == 1
    assert fake_client.calls[0]["model"] == "report-model"
    assert report["rationale"] == "Live model narrative"
    assert report["critic_verdict"] == "Live model critic summary"
    assert "Live risk" in report["risk_factors"]
    assert report["report_source"] == "live_llm"


class FailingReportClient:
    def chat_tool_call(self, model, messages, tool_schema):
        raise RuntimeError("live report failed")


def test_report_writer_marks_deterministic_fallback_when_live_report_fails():
    node = ReportWriterNode(nim_client=FailingReportClient(), model="report-model")

    result = node.run(TestReportWriterStructuredOutput()._make_state())
    report = json.loads(result.state_patch["final_report"])

    assert report["report_source"] == "deterministic_fallback"
    assert report["decision"] == "short_pass"
