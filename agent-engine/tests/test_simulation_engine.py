from pathlib import Path

from simulation.engine import SimulationEngine


def test_simulation_is_deterministic_for_fixed_seed():
    engine = SimulationEngine(seed=7, simulations=200)
    situation = {"down": 4, "distance": 2, "yardline": 38, "score_differential": -4}
    proposal = {"play_type": "short_pass", "formation": "shotgun"}

    first = engine.evaluate(situation, proposal)
    second = SimulationEngine(seed=7, simulations=200).evaluate(situation, proposal)

    assert first == second
    assert 0 <= first["success_rate"] <= 1
    assert "fallback_used" in first
    assert first["simulations"] == 200


def test_simulation_uses_broader_fallback_for_unknown_exact_bucket():
    stats = [
        {
            "down": 4,
            "distance_bucket": "short",
            "yardline_bucket": "own",
            "play_type": "run",
            "formation": "any",
            "success_rate": 0.64,
            "mean_yards": 3.1,
            "stddev_yards": 1.0,
            "turnover_rate": 0.02,
            "win_probability_delta": 0.08,
            "sample_size": 80,
        }
    ]
    engine = SimulationEngine(stats=stats, seed=1, simulations=50)

    result = engine.evaluate(
        {"down": 4, "distance": 1, "yardline": 41},
        {"play_type": "run", "formation": "heavy"},
    )

    assert result["fallback_used"] is True
    assert result["sample_size"] == 80



def test_special_teams_simulation_uses_strategy_success_not_first_down_yards():
    stats = [
        {
            "down": 4,
            "distance_bucket": "long",
            "yardline_bucket": "own",
            "play_type": "punt",
            "formation": "special_teams",
            "success_rate": 0.95,
            "mean_yards": 40.0,
            "stddev_yards": 5.0,
            "turnover_rate": 0.01,
            "win_probability_delta": 0.02,
            "sample_size": 100,
        }
    ]
    engine = SimulationEngine(stats=stats, seed=2, simulations=100)

    result = engine.evaluate(
        {"down": 4, "distance": 60, "yardline": 30},
        {"play_type": "punt", "formation": "special_teams"},
    )

    assert result["play_type"] == "punt"
    assert result["success_rate"] > 0.8



def test_lookup_does_not_fallback_to_different_play_type_when_strategy_exists_elsewhere():
    stats = [
        {
            "down": 4,
            "distance_bucket": "medium",
            "yardline_bucket": "own",
            "play_type": "short_pass",
            "formation": "any",
            "success_rate": 0.5,
            "mean_yards": 6.0,
            "stddev_yards": 1.0,
            "turnover_rate": 0.02,
            "win_probability_delta": 0.01,
            "sample_size": 200,
        },
        {
            "down": 4,
            "distance_bucket": "short",
            "yardline_bucket": "red_zone",
            "play_type": "field_goal",
            "formation": "special_teams",
            "success_rate": 0.8,
            "mean_yards": 0.0,
            "stddev_yards": 0.0,
            "turnover_rate": 0.0,
            "win_probability_delta": 0.04,
            "sample_size": 20,
        },
    ]
    engine = SimulationEngine(stats=stats, seed=4, simulations=50)

    result = engine.evaluate(
        {"down": 4, "distance": 4, "yardline": 70},
        {"play_type": "field_goal", "formation": "special_teams"},
    )

    assert result["sample_size"] == 20
    assert result["mean_yards"] == 0.0
    assert result["fallback_used"] is True
