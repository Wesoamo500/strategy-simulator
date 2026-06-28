"""Shared domain models and exception hierarchy for the strategy simulator."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


# Valid NFL team abbreviations
VALID_TEAMS = frozenset({
    "ARI", "ATL", "BAL", "BUF", "CAR", "CHI", "CIN", "CLE",
    "DAL", "DEN", "DET", "GB", "HOU", "IND", "JAX", "KC",
    "LA", "LAC", "LV", "MIA", "MIN", "NE", "NO", "NYG",
    "NYJ", "PHI", "PIT", "SEA", "SF", "TB", "TEN", "WAS",
})


class PlayType(str, Enum):
    RUN = "run"
    SHORT_PASS = "short_pass"
    DEEP_PASS = "deep_pass"
    TRICK_PLAY = "trick_play"
    PUNT = "punt"
    FIELD_GOAL = "field_goal"


@dataclass(frozen=True)
class GameSituation:
    """Validated, immutable game situation used internally across all nodes."""
    down: int
    distance: int
    yardline: int
    quarter: int = 4
    seconds_remaining: int = 120
    score_differential: int = 0
    timeouts_remaining: int = 3
    opponent_timeouts: int = 3
    opponent_team: str | None = None
    is_home: bool = True

    def __post_init__(self):
        if not 1 <= self.down <= 4:
            raise ValidationError(f"down must be 1-4, got {self.down}")
        if not 1 <= self.distance <= 40:
            raise ValidationError(f"distance must be 1-40, got {self.distance}")
        if not 1 <= self.yardline <= 99:
            raise ValidationError(f"yardline must be 1-99, got {self.yardline}")
        if not 1 <= self.quarter <= 5:
            raise ValidationError(f"quarter must be 1-5, got {self.quarter}")
        if not 0 <= self.seconds_remaining <= 3600:
            raise ValidationError(f"seconds_remaining must be 0-3600, got {self.seconds_remaining}")
        if not 0 <= self.timeouts_remaining <= 3:
            raise ValidationError(f"timeouts_remaining must be 0-3, got {self.timeouts_remaining}")
        if not 0 <= self.opponent_timeouts <= 3:
            raise ValidationError(f"opponent_timeouts must be 0-3, got {self.opponent_timeouts}")
        if self.opponent_team and self.opponent_team.upper() not in VALID_TEAMS:
            raise ValidationError(f"Invalid opponent_team: {self.opponent_team}. Must be one of {sorted(VALID_TEAMS)}")

    def to_dict(self) -> dict:
        d = {
            "down": self.down,
            "distance": self.distance,
            "yardline": self.yardline,
            "quarter": self.quarter,
            "seconds_remaining": self.seconds_remaining,
            "score_differential": self.score_differential,
            "timeouts_remaining": self.timeouts_remaining,
            "opponent_timeouts": self.opponent_timeouts,
            "is_home": self.is_home,
        }
        if self.opponent_team:
            d["opponent_team"] = self.opponent_team.upper()
        return d

    @classmethod
    def from_dict(cls, data: dict) -> "GameSituation":
        return cls(
            down=int(data.get("down", 4)),
            distance=int(data.get("distance", 2)),
            yardline=int(data.get("yardline", 50)),
            quarter=int(data.get("quarter", 4)),
            seconds_remaining=int(data.get("seconds_remaining", 120)),
            score_differential=int(data.get("score_differential", 0)),
            timeouts_remaining=int(data.get("timeouts_remaining", 3)),
            opponent_timeouts=int(data.get("opponent_timeouts", 3)),
            opponent_team=data.get("opponent_team"),
            is_home=bool(data.get("is_home", True)),
        )


# --- Exception hierarchy ---

class StrategySimulatorError(Exception):
    """Base exception for all strategy simulator errors."""


class ValidationError(StrategySimulatorError):
    """Raised when input validation fails."""


class SimulationError(StrategySimulatorError):
    """Raised when the simulation engine encounters an unrecoverable error."""


class NodeExecutionError(StrategySimulatorError):
    """Raised when a graph node fails during execution."""

    def __init__(self, node_name: str, message: str, cause: Exception | None = None):
        self.node_name = node_name
        self.cause = cause
        super().__init__(f"[{node_name}] {message}")


class LLMClientError(StrategySimulatorError):
    """Raised when the NIM/LLM client encounters an error."""
