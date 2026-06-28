from __future__ import annotations

import os

from orchestrator.core import GraphState, Node, NodeResult, NodeStatus


COACH_TOOL_SCHEMA = {
    "name": "propose_play",
    "parameters": {
        "type": "object",
        "properties": {
            "play_type": {"type": "string", "enum": ["run", "short_pass", "deep_pass", "trick_play", "punt", "field_goal"]},
            "formation": {"type": "string"},
            "rationale": {"type": "string"},
            "confidence": {"type": "number"},
        },
        "required": ["play_type", "formation", "rationale", "confidence"],
    },
}


class CoachNode(Node):
    name = "coach"

    def __init__(self, nim_client=None, model: str | None = None):
        self.nim_client = nim_client
        self.model = model or os.getenv("COACH_MODEL", "meta/llama-3.1-70b-instruct")

    def run(self, state: GraphState) -> NodeResult:
        if self.nim_client:
            proposal = self._live_proposal(state)
        else:
            proposal = self._deterministic_proposal(state)
        return NodeResult(
            status=NodeStatus.SUCCEEDED,
            state_patch={"proposals": [*state.proposals, proposal]},
            next_node="simulate",
        )

    def _live_proposal(self, state: GraphState) -> dict:
        # Build constraint block from pre-computed options
        options_block = ""
        if state.ranked_options:
            options_summary = [
                {
                    "play_type": o["play_type"],
                    "win_probability_delta": o["win_probability_delta"],
                    "success_rate": o["success_rate"],
                    "turnover_rate": o["turnover_rate"],
                    "risk_score": o["risk_score"],
                    "mean_yards": o["mean_yards"],
                }
                for o in state.ranked_options
            ]
            options_block = f"\nPre-computed options ranked by WPA (YOU MUST select from these): {options_summary}"

        # Build rejected plays list — but if critic recommends a play back, un-reject it
        rejected_plays = _get_rejected_play_types(state)
        recommended = _get_critic_recommendation(state)
        if recommended and recommended in rejected_plays:
            rejected_plays.remove(recommended)

        rejected_block = ""
        if rejected_plays:
            rejected_block = f"\nREJECTED play_types (DO NOT propose these again): {rejected_plays}"

        recommend_block = ""
        if recommended:
            recommend_block = f"\nCRITIC RECOMMENDS: {recommended} — you should strongly consider proposing this."

        messages = [
            {
                "role": "system",
                "content": (
                    "You are an NFL strategy coach. Consider game situation urgency, "
                    "timeouts, field position, and score differential. "
                    "You MUST select your play_type from the pre-computed options provided. "
                    "Do NOT invent a play_type outside of those options. "
                    "If the critic RECOMMENDS a specific play, you should follow that recommendation "
                    "OR defend your previous choice with a data-backed counter-argument. "
                    "You ARE allowed to re-propose a previously rejected play if you believe "
                    "it has the best data support — but you must explain WHY with specific metrics. "
                    "Return only the requested structured play proposal."
                ),
            },
            {
                "role": "user",
                "content": str(
                    {
                        "game_situation": state.game_situation,
                        "urgency": _assess_urgency(state.game_situation),
                        "risk_tolerance": _risk_tolerance(state.game_situation),
                        "prior_proposals": state.proposals,
                        "simulation_results": state.simulation_results,
                        "critiques": state.critiques,
                    }
                ) + options_block + rejected_block + recommend_block,
            },
        ]
        proposal = self.nim_client.chat_tool_call(self.model, messages, COACH_TOOL_SCHEMA)
        proposal = validate_proposal(proposal)

        # Hard guard: only override if LLM picks a play that's genuinely rejected
        # (not one the critic just recommended back)
        if proposal["play_type"] in rejected_plays and state.ranked_options:
            target = recommended
            if not target or target in rejected_plays:
                target = next((o["play_type"] for o in state.ranked_options if o["play_type"] not in rejected_plays), None)
            if target:
                opt = next((o for o in state.ranked_options if o["play_type"] == target), state.ranked_options[0])
                proposal["play_type"] = opt["play_type"]
                proposal["formation"] = opt["formation"]
                proposal["rationale"] = f"Following critic recommendation: {opt['play_type']} (WPA={opt['win_probability_delta']})"


        return proposal

    def _deterministic_proposal(self, state: GraphState) -> dict:
        sit = state.game_situation
        distance = float(sit.get("distance", 2))
        yardline = float(sit.get("yardline", 50))
        score_differential = float(sit.get("score_differential", 0))
        seconds = float(sit.get("seconds_remaining", 120))
        timeouts = int(sit.get("timeouts_remaining", 3))
        previous_feedback = state.critiques[-1]["feedback"] if state.critiques else ""

        urgency = _assess_urgency(sit)
        risk_tol = _risk_tolerance(sit)

        # React to critic feedback — avoid repeating the same play type
        previous_play = state.proposals[-1]["play_type"] if state.proposals else None
        if state.iteration > 0 and "higher upside" in previous_feedback:
            if previous_play != "short_pass":
                play_type = "short_pass"
                formation = "shotgun trips"
            else:
                play_type = "deep_pass"
                formation = "shotgun spread"
            rationale = "Switching to higher-upside concept per critic feedback"
        elif state.iteration > 0 and "risk" in previous_feedback.lower():
            if previous_play == "deep_pass":
                play_type = "short_pass"
                formation = "shotgun bunch"
                rationale = "Reducing risk with shorter, higher-percentage passing concept"
            elif previous_play == "short_pass":
                play_type = "run"
                formation = "heavy personnel"
                rationale = "De-risking with power run to minimize turnover exposure"
            else:
                play_type = "short_pass"
                formation = "shotgun trips"
                rationale = "Balancing risk/reward with controlled short passing game"
        # Desperation: trailing late with no timeouts
        elif urgency == "desperate" and score_differential < -7:
            play_type = "deep_pass"
            formation = "shotgun spread"
            rationale = f"Desperate: trailing by {abs(score_differential)} with {seconds:.0f}s left, need chunk play"
        # Urgent: trailing late, must be aggressive
        elif urgency == "urgent" and score_differential < 0:
            if distance <= 3:
                play_type = "short_pass"
                formation = "shotgun trips"
            else:
                play_type = "deep_pass"
                formation = "shotgun spread"
            rationale = f"Urgent: trailing, {seconds:.0f}s remaining, aggressive approach needed"
        # Conservative: leading, run clock
        elif risk_tol == "conservative" and score_differential > 0:
            if distance <= 2:
                play_type = "run"
                formation = "heavy personnel"
                rationale = "Leading late, short yardage — power run to convert and drain clock"
            else:
                play_type = "punt"
                formation = "special_teams"
                rationale = "Leading late, pin them deep rather than risk turnover"
        # Standard field-goal range
        elif yardline >= 65 and score_differential >= -3 and distance > 3:
            play_type = "field_goal"
            formation = "special_teams"
            rationale = f"In FG range (yardline {yardline}), within one score, take the points"
        # Standard punt territory
        elif yardline < 45 and distance > 6 and score_differential >= 0:
            play_type = "punt"
            formation = "special_teams"
            rationale = "Deep in own territory with long distance, punt and play field position"
        # Go-for-it logic
        elif distance <= 2:
            play_type = "run"
            formation = "heavy personnel"
            rationale = f"Short yardage ({distance}yd), power run is highest-percentage conversion"
        elif distance <= 6:
            play_type = "short_pass"
            formation = "shotgun bunch"
            rationale = f"Medium distance ({distance}yd), high-percentage short passing concept"
        else:
            play_type = "deep_pass"
            formation = "shotgun spread"
            rationale = f"Long distance ({distance}yd), need chunk play to convert"

        confidence = _compute_confidence(play_type, distance, yardline, risk_tol)
        return {
            "play_type": play_type,
            "formation": formation,
            "rationale": rationale,
            "confidence": confidence,
        }


def _get_rejected_play_types(state: GraphState) -> list[str]:
    """Return play_types that were proposed and then rejected by the critic."""
    rejected = []
    for i, critique in enumerate(state.critiques):
        if critique["decision"] == "revise" and i < len(state.proposals):
            rejected.append(state.proposals[i]["play_type"])
    return rejected


def _get_critic_recommendation(state: GraphState) -> str | None:
    """Extract the play_type the critic recommended in its latest feedback."""
    if not state.critiques:
        return None
    feedback = state.critiques[-1].get("feedback", "").lower()
    play_types = ["run", "short_pass", "deep_pass", "field_goal", "punt", "trick_play"]
    for pt in play_types:
        # Match patterns like "consider a run play" or "recommend run"
        if pt.replace("_", " ") in feedback or pt in feedback:
            return pt
    return None


def _assess_urgency(situation: dict) -> str:
    """Categorize game urgency based on time/score/timeouts."""
    seconds = float(situation.get("seconds_remaining", 120))
    score_diff = float(situation.get("score_differential", 0))
    timeouts = int(situation.get("timeouts_remaining", 3))

    if score_diff < 0 and seconds < 120 and timeouts == 0:
        return "desperate"
    if score_diff < 0 and seconds < 300:
        return "urgent"
    if score_diff > 0 and seconds < 300:
        return "protect_lead"
    return "normal"


def _risk_tolerance(situation: dict) -> str:
    """How much risk should the play call accept?"""
    score_diff = float(situation.get("score_differential", 0))
    seconds = float(situation.get("seconds_remaining", 120))
    quarter = int(situation.get("quarter", 4))

    if score_diff > 7 and seconds < 300:
        return "conservative"
    if score_diff < -14:
        return "aggressive"
    if score_diff < 0 and quarter >= 4:
        return "aggressive"
    return "moderate"


def _compute_confidence(play_type: str, distance: float, yardline: float, risk_tol: str) -> float:
    """Heuristic confidence based on situation fit."""
    base = 0.65
    if play_type == "run" and distance <= 2:
        base = 0.78
    elif play_type == "short_pass" and distance <= 5:
        base = 0.72
    elif play_type == "field_goal" and yardline >= 65:
        base = 0.80
    elif play_type == "punt":
        base = 0.85
    elif play_type == "deep_pass":
        base = 0.55

    if risk_tol == "aggressive":
        base -= 0.05  # Lower confidence in desperation
    return round(base, 2)


def validate_proposal(proposal: dict) -> dict:
    required = {"play_type", "formation", "rationale", "confidence"}
    missing = required - set(proposal)
    if missing:
        raise ValueError(f"Coach proposal missing required fields: {sorted(missing)}")
    if proposal["play_type"] not in {"run", "short_pass", "deep_pass", "trick_play", "punt", "field_goal"}:
        raise ValueError(f"Invalid play_type: {proposal['play_type']}")
    proposal["confidence"] = float(proposal["confidence"])
    return proposal
