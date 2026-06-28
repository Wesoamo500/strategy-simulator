from __future__ import annotations

from pydantic import BaseModel, Field


class GameSituationIn(BaseModel):
    down: int = Field(ge=1, le=4)
    distance: int = Field(gt=0, le=40)
    yardline: int = Field(ge=1, le=99, description="Offense field position, 1-99")
    quarter: int = Field(default=4, ge=1, le=5)
    seconds_remaining: int = Field(default=120, ge=0, le=3600)
    score_differential: int = Field(default=0, ge=-60, le=60)
    timeouts_remaining: int = Field(default=3, ge=0, le=3)
    opponent_timeouts: int = Field(default=3, ge=0, le=3)
    opponent_team: str | None = Field(default=None, description="Defensive team abbreviation e.g. KC, BUF")
    is_home: bool = Field(default=True)
    max_iterations: int = Field(default=5, ge=1, le=10)

    def state_payload(self) -> dict:
        payload = {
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
            payload["opponent_team"] = self.opponent_team
        return payload
