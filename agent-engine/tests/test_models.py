"""Tests for internal models, validation, and exception hierarchy."""
import pytest

from orchestrator.models import (
    GameSituation,
    ValidationError,
    NodeExecutionError,
    LLMClientError,
    PlayType,
    VALID_TEAMS,
)


class TestGameSituation:
    def test_valid_minimal(self):
        gs = GameSituation(down=4, distance=2, yardline=38)
        assert gs.down == 4
        assert gs.quarter == 4  # default

    def test_valid_full(self):
        gs = GameSituation(
            down=3, distance=7, yardline=55, quarter=3,
            seconds_remaining=900, score_differential=-7,
            timeouts_remaining=2, opponent_timeouts=1,
            opponent_team="KC", is_home=False,
        )
        assert gs.opponent_team == "KC"
        assert gs.is_home is False

    def test_invalid_down_zero(self):
        with pytest.raises(ValidationError, match="down must be 1-4"):
            GameSituation(down=0, distance=2, yardline=38)

    def test_invalid_down_five(self):
        with pytest.raises(ValidationError, match="down must be 1-4"):
            GameSituation(down=5, distance=2, yardline=38)

    def test_invalid_distance_zero(self):
        with pytest.raises(ValidationError, match="distance must be 1-40"):
            GameSituation(down=4, distance=0, yardline=38)

    def test_invalid_distance_too_large(self):
        with pytest.raises(ValidationError, match="distance must be 1-40"):
            GameSituation(down=4, distance=41, yardline=38)

    def test_invalid_yardline_zero(self):
        with pytest.raises(ValidationError, match="yardline must be 1-99"):
            GameSituation(down=4, distance=2, yardline=0)

    def test_invalid_yardline_100(self):
        with pytest.raises(ValidationError, match="yardline must be 1-99"):
            GameSituation(down=4, distance=2, yardline=100)

    def test_invalid_quarter(self):
        with pytest.raises(ValidationError, match="quarter must be 1-5"):
            GameSituation(down=4, distance=2, yardline=38, quarter=6)

    def test_invalid_seconds_negative(self):
        with pytest.raises(ValidationError, match="seconds_remaining must be 0-3600"):
            GameSituation(down=4, distance=2, yardline=38, seconds_remaining=-1)

    def test_invalid_timeouts(self):
        with pytest.raises(ValidationError, match="timeouts_remaining must be 0-3"):
            GameSituation(down=4, distance=2, yardline=38, timeouts_remaining=4)

    def test_invalid_opponent_team(self):
        with pytest.raises(ValidationError, match="Invalid opponent_team"):
            GameSituation(down=4, distance=2, yardline=38, opponent_team="INVALID")

    def test_valid_all_teams(self):
        for team in VALID_TEAMS:
            gs = GameSituation(down=4, distance=2, yardline=38, opponent_team=team)
            assert gs.opponent_team == team

    def test_to_dict_and_from_dict_roundtrip(self):
        gs = GameSituation(
            down=4, distance=2, yardline=38, score_differential=-4,
            seconds_remaining=110, timeouts_remaining=1, opponent_team="KC",
        )
        d = gs.to_dict()
        gs2 = GameSituation.from_dict(d)
        assert gs == gs2

    def test_to_dict_excludes_none_opponent(self):
        gs = GameSituation(down=4, distance=2, yardline=38)
        d = gs.to_dict()
        assert "opponent_team" not in d

    def test_immutable(self):
        gs = GameSituation(down=4, distance=2, yardline=38)
        with pytest.raises(Exception):
            gs.down = 3


class TestExceptions:
    def test_validation_error_is_strategy_simulator_error(self):
        from orchestrator.models import StrategySimulatorError
        assert issubclass(ValidationError, StrategySimulatorError)

    def test_node_execution_error_includes_node_name(self):
        exc = NodeExecutionError("coach", "something broke", cause=ValueError("x"))
        assert "coach" in str(exc)
        assert exc.node_name == "coach"
        assert isinstance(exc.cause, ValueError)

    def test_llm_client_error(self):
        exc = LLMClientError("timeout")
        assert "timeout" in str(exc)


class TestPlayType:
    def test_all_values(self):
        assert set(PlayType) == {
            PlayType.RUN, PlayType.SHORT_PASS, PlayType.DEEP_PASS,
            PlayType.TRICK_PLAY, PlayType.PUNT, PlayType.FIELD_GOAL,
        }

    def test_string_comparison(self):
        assert PlayType.RUN == "run"
        assert PlayType.FIELD_GOAL == "field_goal"
