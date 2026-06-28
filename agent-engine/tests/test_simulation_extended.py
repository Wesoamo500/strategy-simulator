"""Extended tests for the simulation engine: confidence intervals, risk, caching, edge cases."""
import pytest

from simulation.engine import (
    SimulationEngine,
    bucket_distance,
    bucket_yardline,
    _compute_risk_score,
    _turnover_field_position_cost,
    _viable_play_types,
)


class TestConfidenceIntervals:
    def test_confidence_interval_present_in_output(self):
        engine = SimulationEngine(seed=42, simulations=100)
        result = engine.evaluate(
            {"down": 4, "distance": 2, "yardline": 38},
            {"play_type": "run", "formation": "heavy personnel"},
        )
        ci = result["confidence_interval"]
        assert "yards_p10" in ci
        assert "yards_p90" in ci
        assert "wpa_p10" in ci
        assert "wpa_p90" in ci

    def test_p90_greater_than_p10(self):
        engine = SimulationEngine(seed=42, simulations=500)
        result = engine.evaluate(
            {"down": 4, "distance": 5, "yardline": 50},
            {"play_type": "short_pass", "formation": "shotgun"},
        )
        ci = result["confidence_interval"]
        assert ci["yards_p90"] >= ci["yards_p10"]
        assert ci["wpa_p90"] >= ci["wpa_p10"]

    def test_deep_pass_has_wider_interval(self):
        engine = SimulationEngine(seed=42, simulations=500)
        short = engine.evaluate(
            {"down": 4, "distance": 2, "yardline": 38},
            {"play_type": "run", "formation": "heavy personnel"},
        )
        deep = engine.evaluate(
            {"down": 4, "distance": 10, "yardline": 38},
            {"play_type": "deep_pass", "formation": "shotgun spread"},
        )
        short_range = short["confidence_interval"]["yards_p90"] - short["confidence_interval"]["yards_p10"]
        deep_range = deep["confidence_interval"]["yards_p90"] - deep["confidence_interval"]["yards_p10"]
        assert deep_range > short_range


class TestRiskScore:
    def test_risk_score_in_range(self):
        engine = SimulationEngine(seed=42, simulations=100)
        result = engine.evaluate(
            {"down": 4, "distance": 2, "yardline": 38},
            {"play_type": "run", "formation": "heavy personnel"},
        )
        assert 0 <= result["risk_score"] <= 1

    def test_high_yardline_amplifies_risk(self):
        # Same play, different field position
        low_risk = _compute_risk_score(0.05, {"yardline": 30, "score_differential": 0, "seconds_remaining": 600})
        high_risk = _compute_risk_score(0.05, {"yardline": 70, "score_differential": 0, "seconds_remaining": 600})
        assert high_risk > low_risk

    def test_leading_late_amplifies_risk(self):
        normal = _compute_risk_score(0.05, {"yardline": 50, "score_differential": 0, "seconds_remaining": 600})
        leading_late = _compute_risk_score(0.05, {"yardline": 50, "score_differential": 7, "seconds_remaining": 200})
        assert leading_late > normal

    def test_capped_at_one(self):
        result = _compute_risk_score(0.9, {"yardline": 90, "score_differential": 10, "seconds_remaining": 60})
        assert result <= 1.0


class TestTurnoverImpact:
    def test_critical_in_opponent_territory(self):
        assert "critical" in _turnover_field_position_cost({"yardline": 75})

    def test_high_in_plus_territory(self):
        assert "high" in _turnover_field_position_cost({"yardline": 50})

    def test_moderate_in_own_territory(self):
        assert "moderate" in _turnover_field_position_cost({"yardline": 30})


class TestOpponentFiltering:
    def test_prefers_opponent_specific_stats(self):
        stats = [
            {
                "down": 4, "distance_bucket": "short", "yardline_bucket": "own",
                "play_type": "run", "formation": "any", "defteam": "KC",
                "success_rate": 0.40, "mean_yards": 2.0, "stddev_yards": 1.0,
                "turnover_rate": 0.05, "win_probability_delta": 0.02, "sample_size": 50,
                "_source_priority": 1,
            },
            {
                "down": 4, "distance_bucket": "short", "yardline_bucket": "own",
                "play_type": "run", "formation": "any", "defteam": None,
                "success_rate": 0.60, "mean_yards": 3.5, "stddev_yards": 1.5,
                "turnover_rate": 0.02, "win_probability_delta": 0.05, "sample_size": 500,
                "_source_priority": 1,
            },
        ]
        engine = SimulationEngine(stats=stats, seed=42, simulations=100)
        result = engine.evaluate(
            {"down": 4, "distance": 1, "yardline": 38, "opponent_team": "KC"},
            {"play_type": "run", "formation": "heavy"},
        )
        # Should use KC-specific stats (lower success rate)
        assert result["matched_bucket"]["match_level"] == "opponent_specific"
        assert result["sample_size"] == 50

    def test_falls_back_when_no_opponent_data(self):
        stats = [
            {
                "down": 4, "distance_bucket": "short", "yardline_bucket": "own",
                "play_type": "run", "formation": "any", "defteam": None,
                "success_rate": 0.60, "mean_yards": 3.5, "stddev_yards": 1.5,
                "turnover_rate": 0.02, "win_probability_delta": 0.05, "sample_size": 500,
            },
        ]
        engine = SimulationEngine(stats=stats, seed=42, simulations=100)
        result = engine.evaluate(
            {"down": 4, "distance": 1, "yardline": 38, "opponent_team": "BUF"},
            {"play_type": "run", "formation": "heavy"},
        )
        assert result["matched_bucket"]["match_level"] != "opponent_specific"
        assert result["sample_size"] == 500


class TestCaching:
    def test_cache_returns_same_result(self):
        engine = SimulationEngine(seed=42, simulations=100)
        sit = {"down": 4, "distance": 2, "yardline": 38}
        prop = {"play_type": "run", "formation": "heavy personnel"}
        first = engine.evaluate(sit, prop)
        second = engine.evaluate(sit, prop)
        assert first is second  # Same object from cache

    def test_different_situations_not_cached_together(self):
        engine = SimulationEngine(seed=42, simulations=100)
        prop = {"play_type": "run", "formation": "heavy personnel"}
        r1 = engine.evaluate({"down": 4, "distance": 2, "yardline": 38}, prop)
        r2 = engine.evaluate({"down": 4, "distance": 2, "yardline": 50}, prop)
        assert r1 is not r2


class TestEvaluateAllOptions:
    def test_returns_multiple_options(self):
        engine = SimulationEngine(seed=42, simulations=100)
        results = engine.evaluate_all_options({"down": 4, "distance": 3, "yardline": 50})
        assert len(results) >= 2

    def test_sorted_by_wpa_descending(self):
        engine = SimulationEngine(seed=42, simulations=100)
        results = engine.evaluate_all_options({"down": 4, "distance": 3, "yardline": 50})
        wpas = [r["win_probability_delta"] for r in results]
        assert wpas == sorted(wpas, reverse=True)

    def test_fg_only_in_range(self):
        engine = SimulationEngine(seed=42, simulations=100)
        results = engine.evaluate_all_options({"down": 4, "distance": 3, "yardline": 30})
        play_types = [r["play_type"] for r in results]
        assert "field_goal" not in play_types  # yardline 30 is too far for FG

    def test_punt_not_in_opponent_territory(self):
        engine = SimulationEngine(seed=42, simulations=100)
        results = engine.evaluate_all_options({"down": 4, "distance": 3, "yardline": 70})
        play_types = [r["play_type"] for r in results]
        assert "punt" not in play_types


class TestViablePlayTypes:
    def test_short_yardage_includes_run(self):
        options = _viable_play_types({"distance": 2, "yardline": 50})
        play_types = [o[0] for o in options]
        assert "run" in play_types

    def test_always_includes_deep_pass(self):
        options = _viable_play_types({"distance": 1, "yardline": 80})
        play_types = [o[0] for o in options]
        assert "deep_pass" in play_types


class TestBucketFunctions:
    def test_bucket_distance_boundaries(self):
        assert bucket_distance(1) == "short"
        assert bucket_distance(2) == "short"
        assert bucket_distance(3) == "medium"
        assert bucket_distance(6) == "medium"
        assert bucket_distance(7) == "long"
        assert bucket_distance(40) == "long"

    def test_bucket_yardline_boundaries(self):
        assert bucket_yardline(1) == "own"
        assert bucket_yardline(49) == "own"
        assert bucket_yardline(50) == "midfield"
        assert bucket_yardline(79) == "midfield"
        assert bucket_yardline(80) == "red_zone"
        assert bucket_yardline(99) == "red_zone"


class TestEdgeCases:
    def test_yardline_1(self):
        engine = SimulationEngine(seed=42, simulations=50)
        result = engine.evaluate(
            {"down": 4, "distance": 10, "yardline": 1},
            {"play_type": "punt", "formation": "special_teams"},
        )
        assert result["success_rate"] >= 0

    def test_yardline_99(self):
        engine = SimulationEngine(seed=42, simulations=50)
        result = engine.evaluate(
            {"down": 4, "distance": 1, "yardline": 99},
            {"play_type": "run", "formation": "heavy personnel"},
        )
        assert result["turnover_impact"] == "critical: opponent gets ball in scoring position"

    def test_distance_40(self):
        engine = SimulationEngine(seed=42, simulations=50)
        result = engine.evaluate(
            {"down": 4, "distance": 40, "yardline": 50},
            {"play_type": "deep_pass", "formation": "shotgun spread"},
        )
        assert result["success_rate"] < 0.5  # Very unlikely to convert 40 yards

    def test_zero_seconds(self):
        engine = SimulationEngine(seed=42, simulations=50)
        result = engine.evaluate(
            {"down": 4, "distance": 5, "yardline": 70, "seconds_remaining": 0},
            {"play_type": "field_goal", "formation": "special_teams"},
        )
        assert "risk_score" in result
