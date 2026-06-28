"""Tests for the coach agent's game-context-aware decision making."""
import pytest

from agents.coach import CoachNode, _assess_urgency, _risk_tolerance, _compute_confidence, validate_proposal
from orchestrator.core import GraphState


class TestUrgencyDetection:
    def test_desperate_trailing_late_no_timeouts(self):
        sit = {"score_differential": -7, "seconds_remaining": 60, "timeouts_remaining": 0}
        assert _assess_urgency(sit) == "desperate"

    def test_urgent_trailing_under_5min(self):
        sit = {"score_differential": -3, "seconds_remaining": 200, "timeouts_remaining": 2}
        assert _assess_urgency(sit) == "urgent"

    def test_protect_lead_winning_under_5min(self):
        sit = {"score_differential": 7, "seconds_remaining": 200, "timeouts_remaining": 3}
        assert _assess_urgency(sit) == "protect_lead"

    def test_normal_early_game(self):
        sit = {"score_differential": 0, "seconds_remaining": 1800, "timeouts_remaining": 3}
        assert _assess_urgency(sit) == "normal"

    def test_normal_when_tied_late(self):
        sit = {"score_differential": 0, "seconds_remaining": 200, "timeouts_remaining": 2}
        # tied, not trailing — not urgent
        assert _assess_urgency(sit) == "normal"


class TestRiskTolerance:
    def test_conservative_leading_big_late(self):
        sit = {"score_differential": 10, "seconds_remaining": 200, "quarter": 4}
        assert _risk_tolerance(sit) == "conservative"

    def test_aggressive_trailing_big(self):
        sit = {"score_differential": -17, "seconds_remaining": 600, "quarter": 3}
        assert _risk_tolerance(sit) == "aggressive"

    def test_aggressive_trailing_in_4th_quarter(self):
        sit = {"score_differential": -3, "seconds_remaining": 600, "quarter": 4}
        assert _risk_tolerance(sit) == "aggressive"

    def test_moderate_normal_game(self):
        sit = {"score_differential": 3, "seconds_remaining": 900, "quarter": 2}
        assert _risk_tolerance(sit) == "moderate"


class TestComputeConfidence:
    def test_run_short_yardage_high_confidence(self):
        assert _compute_confidence("run", 1, 50, "moderate") == 0.78

    def test_deep_pass_lower_confidence(self):
        assert _compute_confidence("deep_pass", 10, 50, "moderate") == 0.55

    def test_field_goal_in_range(self):
        assert _compute_confidence("field_goal", 5, 70, "moderate") == 0.80

    def test_aggressive_reduces_confidence(self):
        base = _compute_confidence("deep_pass", 10, 50, "moderate")
        aggressive = _compute_confidence("deep_pass", 10, 50, "aggressive")
        assert aggressive < base


class TestCoachNodeDeterministic:
    def _make_state(self, **overrides):
        situation = {
            "down": 4, "distance": 2, "yardline": 38,
            "score_differential": 0, "seconds_remaining": 120,
            "quarter": 4, "timeouts_remaining": 3, "opponent_timeouts": 3,
        }
        situation.update(overrides.pop("situation_overrides", {}))
        defaults = {
            "run_id": "test", "game_situation": situation,
            "iteration": 0, "proposals": [], "simulation_results": [],
            "critiques": [],
        }
        defaults.update(overrides)
        return GraphState(**defaults)

    def test_short_yardage_picks_run(self):
        state = self._make_state(situation_overrides={"distance": 1})
        node = CoachNode()
        result = node.run(state)
        proposal = result.state_patch["proposals"][-1]
        assert proposal["play_type"] == "run"
        assert proposal["formation"] == "heavy personnel"

    def test_medium_distance_picks_short_pass(self):
        state = self._make_state(situation_overrides={"distance": 5, "yardline": 50})
        node = CoachNode()
        result = node.run(state)
        proposal = result.state_patch["proposals"][-1]
        assert proposal["play_type"] == "short_pass"

    def test_desperate_trailing_picks_deep_pass(self):
        state = self._make_state(situation_overrides={
            "score_differential": -10, "seconds_remaining": 60, "timeouts_remaining": 0
        })
        node = CoachNode()
        result = node.run(state)
        proposal = result.state_patch["proposals"][-1]
        assert proposal["play_type"] == "deep_pass"

    def test_leading_late_punts_on_long_distance(self):
        state = self._make_state(situation_overrides={
            "score_differential": 10, "seconds_remaining": 200, "distance": 8, "yardline": 30
        })
        node = CoachNode()
        result = node.run(state)
        proposal = result.state_patch["proposals"][-1]
        assert proposal["play_type"] == "punt"

    def test_fg_range_takes_points(self):
        # score=0, plenty of time, so not urgent/aggressive — FG logic should fire
        state = self._make_state(situation_overrides={
            "yardline": 70, "distance": 7, "score_differential": 0,
            "seconds_remaining": 900, "quarter": 3,
        })
        node = CoachNode()
        result = node.run(state)
        proposal = result.state_patch["proposals"][-1]
        assert proposal["play_type"] == "field_goal"

    def test_reacts_to_risk_feedback(self):
        state = self._make_state(
            iteration=1,
            proposals=[{"play_type": "deep_pass", "formation": "shotgun spread", "rationale": "initial", "confidence": 0.6}],
            critiques=[{"decision": "revise", "feedback": "Too much risk in this spot", "confidence": 0.7}],
        )
        node = CoachNode()
        result = node.run(state)
        proposal = result.state_patch["proposals"][-1]
        # Should pick a safer option than the previous deep_pass
        assert proposal["play_type"] in ("run", "short_pass")
        assert proposal["play_type"] != "deep_pass"

    def test_proposal_has_rationale(self):
        state = self._make_state()
        node = CoachNode()
        result = node.run(state)
        proposal = result.state_patch["proposals"][-1]
        assert len(proposal["rationale"]) > 10


class TestValidateProposal:
    def test_missing_field_raises(self):
        with pytest.raises(ValueError, match="missing required fields"):
            validate_proposal({"play_type": "run"})

    def test_invalid_play_type_raises(self):
        with pytest.raises(ValueError, match="Invalid play_type"):
            validate_proposal({
                "play_type": "hail_mary",
                "formation": "x",
                "rationale": "y",
                "confidence": 0.5,
            })

    def test_confidence_cast_to_float(self):
        result = validate_proposal({
            "play_type": "run",
            "formation": "heavy",
            "rationale": "test",
            "confidence": "0.75",
        })
        assert result["confidence"] == 0.75
        assert isinstance(result["confidence"], float)
