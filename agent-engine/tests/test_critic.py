"""Tests for the critic agent's context-aware evaluation logic."""
import pytest

from agents.critic import CriticNode, validate_critique
from orchestrator.core import GraphState


class TestCriticDeterministic:
    def _make_state(self, sim_result, situation_overrides=None, iteration=0, prior_results=None):
        situation = {
            "down": 4, "distance": 2, "yardline": 38,
            "score_differential": 0, "seconds_remaining": 120,
            "quarter": 4, "timeouts_remaining": 3,
        }
        if situation_overrides:
            situation.update(situation_overrides)
        results = (prior_results or []) + [sim_result]
        return GraphState(
            run_id="test",
            game_situation=situation,
            iteration=iteration,
            proposals=[{"play_type": "run", "formation": "heavy", "rationale": "x", "confidence": 0.7}],
            simulation_results=results,
            critiques=[],
        )

    def test_approves_high_wpa(self):
        sim = {"win_probability_delta": 0.06, "success_rate": 0.6, "turnover_rate": 0.02, "risk_score": 0.1}
        state = self._make_state(sim, iteration=1)
        node = CriticNode()
        result = node.run(state)
        critique = result.state_patch["critiques"][-1]
        assert critique["decision"] == "approve"

    def test_revises_low_wpa_and_success(self):
        sim = {"win_probability_delta": 0.01, "success_rate": 0.3, "turnover_rate": 0.02, "risk_score": 0.1}
        state = self._make_state(sim)
        node = CriticNode()
        result = node.run(state)
        critique = result.state_patch["critiques"][-1]
        assert critique["decision"] == "revise"
        assert "higher upside" in critique["feedback"]

    def test_trailing_badly_accepts_lower_threshold(self):
        # Trailing by 10 with under 5 min: should accept WPA=0.03 which normally would be rejected
        sim = {"win_probability_delta": 0.03, "success_rate": 0.4, "turnover_rate": 0.02, "risk_score": 0.1}
        state = self._make_state(sim, situation_overrides={"score_differential": -10, "seconds_remaining": 200}, iteration=1)
        node = CriticNode()
        result = node.run(state)
        critique = result.state_patch["critiques"][-1]
        assert critique["decision"] == "approve"

    def test_leading_big_demands_safety(self):
        # Leading by 10, late: WPA threshold is 0.01, success threshold is 0.6
        # WPA=0.005 < 0.01 should trigger revise
        sim = {"win_probability_delta": 0.005, "success_rate": 0.55, "turnover_rate": 0.02, "risk_score": 0.1}
        state = self._make_state(sim, situation_overrides={"score_differential": 10, "seconds_remaining": 200})
        node = CriticNode()
        result = node.run(state)
        critique = result.state_patch["critiques"][-1]
        assert critique["decision"] == "revise"

    def test_high_risk_score_when_leading_triggers_revise(self):
        sim = {"win_probability_delta": 0.05, "success_rate": 0.55, "turnover_rate": 0.03, "risk_score": 0.8}
        state = self._make_state(sim, situation_overrides={"score_differential": 3})
        node = CriticNode()
        result = node.run(state)
        critique = result.state_patch["critiques"][-1]
        assert critique["decision"] == "revise"
        assert "risk" in critique["feedback"].lower()

    def test_risk_factors_populated_on_high_turnover(self):
        sim = {
            "win_probability_delta": 0.06, "success_rate": 0.6,
            "turnover_rate": 0.08, "risk_score": 0.6,
            "turnover_impact": "critical: opponent gets ball in scoring position",
        }
        state = self._make_state(sim, iteration=1)
        node = CriticNode()
        result = node.run(state)
        critique = result.state_patch["critiques"][-1]
        assert len(critique["risk_factors"]) >= 2

    def test_diminishing_returns_accepts(self):
        # Second result barely improves over first — should trigger diminishing returns
        # Use a scenario where the current result would NOT normally approve on its own
        prior = {"win_probability_delta": 0.03, "success_rate": 0.4, "turnover_rate": 0.02, "risk_score": 0.1}
        current = {"win_probability_delta": 0.035, "success_rate": 0.4, "turnover_rate": 0.02, "risk_score": 0.1}
        state = self._make_state(current, prior_results=[prior], iteration=1)
        node = CriticNode(epsilon=0.01)
        result = node.run(state)
        critique = result.state_patch["critiques"][-1]
        assert critique["decision"] == "approve"
        assert "epsilon" in critique["feedback"]

    def test_hard_cap_stops_iteration(self):
        sim = {"win_probability_delta": 0.01, "success_rate": 0.3, "turnover_rate": 0.02, "risk_score": 0.1}
        state = self._make_state(sim, iteration=4)
        state = GraphState(**{**state.to_dict(), "max_iterations": 5})
        node = CriticNode()
        result = node.run(state)
        assert result.next_node == "report"

    def test_routes_to_coach_on_revise(self):
        sim = {"win_probability_delta": 0.01, "success_rate": 0.3, "turnover_rate": 0.02, "risk_score": 0.1}
        state = self._make_state(sim, iteration=0)
        node = CriticNode()
        result = node.run(state)
        assert result.next_node == "coach"

    def test_routes_to_report_on_approve(self):
        sim = {"win_probability_delta": 0.06, "success_rate": 0.6, "turnover_rate": 0.02, "risk_score": 0.1}
        state = self._make_state(sim, iteration=1)
        node = CriticNode()
        result = node.run(state)
        assert result.next_node == "report"

    def test_min_iterations_forces_revise_on_first_pass(self):
        sim = {"win_probability_delta": 0.06, "success_rate": 0.6, "turnover_rate": 0.02, "risk_score": 0.1}
        state = self._make_state(sim, iteration=0)
        node = CriticNode(min_iterations=2)
        result = node.run(state)
        critique = result.state_patch["critiques"][-1]
        assert critique["decision"] == "revise"
        assert result.next_node == "coach"


class TestValidateCritique:
    def test_missing_field_raises(self):
        with pytest.raises(ValueError, match="missing required fields"):
            validate_critique({"decision": "approve"})

    def test_invalid_decision_raises(self):
        with pytest.raises(ValueError, match="Invalid critique decision"):
            validate_critique({"decision": "maybe", "feedback": "x", "confidence": 0.5})
