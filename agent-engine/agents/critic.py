from __future__ import annotations

import os

from orchestrator.core import GraphState, Node, NodeResult, NodeStatus


CRITIC_TOOL_SCHEMA = {
    "name": "critique_play",
    "parameters": {
        "type": "object",
        "properties": {
            "decision": {"type": "string", "enum": ["approve", "revise"]},
            "feedback": {"type": "string"},
            "confidence": {"type": "number"},
            "risk_factors": {
                "type": "array",
                "items": {"type": "string"},
            },
        },
        "required": ["decision", "feedback", "confidence"],
    },
}


class CriticNode(Node):
    name = "critic"

    def __init__(self, nim_client=None, model: str | None = None, epsilon: float = 0.01, min_iterations: int = 2):
        self.nim_client = nim_client
        self.model = model or os.getenv("CRITIC_MODEL", "meta/llama-3.1-70b-instruct")
        self.epsilon = epsilon
        self.min_iterations = min_iterations

    def run(self, state: GraphState) -> NodeResult:
        if self.nim_client:
            critique = self._live_critique(state)
        else:
            critique = self._deterministic_critique(state)

        next_iteration = state.iteration + 1
        hard_cap = next_iteration >= state.max_iterations
        below_min = next_iteration < self.min_iterations
        approved = critique["decision"] == "approve" and not below_min
        diminishing_returns = self._diminishing_returns(state) and not below_min
        converged = approved or diminishing_returns

        # Force revision if below min iterations
        if below_min and critique["decision"] == "approve":
            critique = {
                **critique,
                "decision": "revise",
                "feedback": f"Exploring alternatives before converging (iteration {next_iteration}/{self.min_iterations} minimum). {critique['feedback']}",
            }
        stop = converged or hard_cap
        if hard_cap and not converged:
            critique = {
                **critique,
                "decision": "revise",
                "feedback": f"Stopped at hard cap of {state.max_iterations} iterations without convergence. {critique['feedback']}",
            }
        elif diminishing_returns and not approved:
            critique = {
                **critique,
                "decision": "approve",
                "feedback": f"Accepting because win-probability improvement is below epsilon {self.epsilon}. {critique['feedback']}",
            }

        return NodeResult(
            status=NodeStatus.SUCCEEDED,
            state_patch={
                "iteration": next_iteration,
                "critiques": [*state.critiques, critique],
                "converged": converged,
                **self._best_proposal_override(state, converged),
            },
            next_node="report" if stop else "coach",
        )

    def _best_proposal_override(self, state: GraphState, converged: bool) -> dict:
        """If converging, ensure the final proposal is the best simulated option."""
        if not converged or not state.simulation_results:
            return {}
        best_sim = max(state.simulation_results, key=lambda s: s.get("win_probability_delta", 0))
        last_proposal = state.proposals[-1]
        if best_sim.get("play_type") and best_sim["play_type"] != last_proposal.get("play_type"):
            override = {
                "play_type": best_sim["play_type"],
                "formation": best_sim.get("formation", last_proposal.get("formation", "unknown")),
                "rationale": f"Overridden to best simulated option: {best_sim['play_type']} (WPA={best_sim['win_probability_delta']})",
                "confidence": last_proposal.get("confidence", 0.7),
            }
            return {"proposals": [*state.proposals, override]}
        return {}

    def _live_critique(self, state: GraphState) -> dict:
        # Include ranked options so critic can ground its evaluation
        options_context = ""
        if state.ranked_options:
            options_context = f"\nAll viable options ranked by WPA: {[{k: o[k] for k in ('play_type', 'win_probability_delta', 'success_rate', 'risk_score')} for o in state.ranked_options]}"

        # Build history of what's been tried
        tried_plays = [p["play_type"] for p in state.proposals]
        iteration_context = f"\nIteration: {state.iteration + 1}/{state.max_iterations}. Plays tried so far: {tried_plays}."

        messages = [
            {
                "role": "system",
                "content": (
                    "You are an NFL analytics critic. Your job is to evaluate THE CURRENT PROPOSAL "
                    "against simulation data and game context.\n\n"
                    "CRITICAL: 'approve' means you endorse THE CURRENTLY PROPOSED PLAY. "
                    "'revise' means you want a DIFFERENT play proposed next.\n\n"
                    "RULES:\n"
                    "- APPROVE if the current proposal has the highest win_probability_delta "
                    "among all options AND acceptable risk for the game context.\n"
                    "- APPROVE if the coach re-proposes a play and defends it with data that "
                    "shows it is the best option — respect the coach's conviction.\n"
                    "- REVISE if a DIFFERENT play_type has clearly higher WPA. In feedback, name that "
                    "specific play_type and cite its WPA, success_rate, and risk_score.\n"
                    "- NEVER approve while recommending a different play. If you think another "
                    "play is better, you MUST revise.\n"
                    "Return only the requested structured routing decision."
                ),
            },
            {
                "role": "user",
                "content": str(
                    {
                        "game_situation": state.game_situation,
                        "latest_proposal": state.proposals[-1],
                        "latest_simulation": state.simulation_results[-1],
                        "history": state.critiques,
                    }
                ) + options_context + iteration_context,
            },
        ]
        return validate_critique(self.nim_client.chat_tool_call(self.model, messages, CRITIC_TOOL_SCHEMA))

    def _deterministic_critique(self, state: GraphState) -> dict:
        latest = state.simulation_results[-1]
        sit = state.game_situation
        score_diff = float(sit.get("score_differential", 0))
        seconds = float(sit.get("seconds_remaining", 120))

        risk_factors = []
        wpa = latest["win_probability_delta"]
        success = latest["success_rate"]
        turnover = latest["turnover_rate"]
        risk_score = latest.get("risk_score", 0)

        # Gather risk factors
        if turnover > 0.05:
            risk_factors.append(f"High turnover rate ({turnover:.1%})")
        if latest.get("turnover_impact", "").startswith("critical"):
            risk_factors.append("Turnover gives opponent scoring position")
        if risk_score > 0.5:
            risk_factors.append(f"Elevated risk score ({risk_score:.2f})")

        # Context-aware thresholds
        if score_diff < -7 and seconds < 300:
            # Trailing badly late: accept more risk
            wpa_threshold = 0.02
            success_threshold = 0.35
        elif score_diff > 7 and seconds < 300:
            # Leading comfortably: demand safety
            wpa_threshold = 0.01
            success_threshold = 0.6
        else:
            wpa_threshold = 0.045
            success_threshold = 0.5

        # Decision logic
        if wpa >= wpa_threshold or success >= success_threshold:
            if risk_score > 0.7 and score_diff > 0:
                decision = "revise"
                feedback = f"Success rate is acceptable ({success:.1%}) but risk is too high when leading. Seek a safer option."
            else:
                decision = "approve"
                feedback = f"Clears thresholds (WPA={wpa:.4f}, success={success:.1%}) for this game context."
        else:
            decision = "revise"
            feedback = f"Below threshold (WPA={wpa:.4f}<{wpa_threshold}, success={success:.1%}<{success_threshold:.0%}). Seek a higher upside call."

        return {
            "decision": decision,
            "feedback": feedback,
            "confidence": 0.72,
            "risk_factors": risk_factors,
        }

    def _diminishing_returns(self, state: GraphState) -> bool:
        if len(state.simulation_results) < 2:
            return False
        current = state.simulation_results[-1]["win_probability_delta"]
        previous = state.simulation_results[-2]["win_probability_delta"]
        improvement = current - previous
        return 0 <= improvement < self.epsilon


def validate_critique(critique: dict) -> dict:
    required = {"decision", "feedback", "confidence"}
    missing = required - set(critique)
    if missing:
        raise ValueError(f"Critique missing required fields: {sorted(missing)}")
    if critique["decision"] not in {"approve", "revise"}:
        raise ValueError(f"Invalid critique decision: {critique['decision']}")
    critique["confidence"] = float(critique["confidence"])
    return critique
