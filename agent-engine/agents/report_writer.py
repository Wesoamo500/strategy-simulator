from __future__ import annotations

import json
import os

from orchestrator.logging_config import get_logger
from orchestrator.core import GraphState, Node, NodeResult, NodeStatus


logger = get_logger("report_writer")


class ReportWriterNode(Node):
    name = "report"

    def __init__(self, nim_client=None, model: str | None = None):
        self.nim_client = nim_client
        self.model = model or os.getenv("REPORT_MODEL", "meta/llama-3.1-70b-instruct")

    def run(self, state: GraphState) -> NodeResult:
        if self.nim_client:
            try:
                report = self._live_report(state)
            except Exception as exc:
                logger.warning("Live report generation failed; using deterministic fallback: %s", exc)
                report = self._deterministic_report(state, report_source="deterministic_fallback")
        else:
            report = self._deterministic_report(state, report_source="deterministic")
        return NodeResult(NodeStatus.SUCCEEDED, {"final_report": report}, None)

    def _matching_simulation(self, state: GraphState, proposal: dict) -> dict:
        """Find the simulation result matching the final proposal's play_type."""
        play_type = proposal.get("play_type")
        for sim in reversed(state.simulation_results):
            if sim.get("play_type") == play_type:
                return sim
        return state.simulation_results[-1] if state.simulation_results else {}

    def _live_report(self, state: GraphState) -> str:
        latest_proposal = state.proposals[-1] if state.proposals else {}
        latest_result = self._matching_simulation(state, latest_proposal)

        messages = [
            {
                "role": "system",
                "content": (
                    "You are an NFL analytics report writer. Generate a structured report. "
                    "CRITICAL RULES:\n"
                    f"- 'decision' MUST be exactly the play_type: one of {list(latest_proposal.get('play_type', 'unknown'))} from the final proposal. Use: '{latest_proposal.get('play_type', 'unknown')}'\n"
                    f"- 'formation' MUST be: '{latest_proposal.get('formation', 'unknown')}'\n"
                    "- 'rationale' should explain WHY this play was chosen for this game context\n"
                    "- 'critic_verdict' should summarize the critic's final assessment\n"
                    "- Do NOT use 'approve' or 'revise' as the decision value"
                ),
            },
            {
                "role": "user",
                "content": str({
                    "game_situation": state.game_situation,
                    "final_proposal": latest_proposal,
                    "final_simulation": latest_result,
                    "critiques": state.critiques,
                    "converged": state.converged,
                    "iterations": state.iteration,
                }),
            },
        ]
        tool_schema = {
            "name": "write_report",
            "parameters": {
                "type": "object",
                "properties": {
                    "decision": {"type": "string", "enum": ["run", "short_pass", "deep_pass", "trick_play", "punt", "field_goal"]},
                    "formation": {"type": "string"},
                    "rationale": {"type": "string"},
                    "critic_verdict": {"type": "string"},
                    "risk_factors": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["decision", "formation", "rationale", "critic_verdict"],
            },
        }
        result = self.nim_client.chat_tool_call(self.model, messages, tool_schema)

        # Merge LLM narrative fields with hard simulation data from state
        all_risk_factors = result.get("risk_factors", [])
        for c in state.critiques:
            all_risk_factors.extend(c.get("risk_factors", []))
        unique_risks = list(dict.fromkeys(all_risk_factors))

        report_data = {
            "decision": result.get("decision", latest_proposal.get("play_type", "unknown")),
            "formation": result.get("formation", latest_proposal.get("formation", "unknown")),
            "rationale": result.get("rationale", latest_proposal.get("rationale", "")),
            "status": "converged" if state.converged else "stopped without convergence",
            "iterations": state.iteration,
            "simulation": {
                "success_rate": latest_result.get("success_rate"),
                "win_probability_delta": latest_result.get("win_probability_delta"),
                "turnover_rate": latest_result.get("turnover_rate"),
                "turnover_impact": latest_result.get("turnover_impact"),
                "mean_yards": latest_result.get("mean_yards"),
                "confidence_interval": latest_result.get("confidence_interval", {}),
                "risk_score": latest_result.get("risk_score"),
            },
            "risk_factors": unique_risks,
            "critic_verdict": result.get("critic_verdict", "No critique recorded"),
            "game_context": {
                "score_differential": state.game_situation.get("score_differential"),
                "seconds_remaining": state.game_situation.get("seconds_remaining"),
                "timeouts_remaining": state.game_situation.get("timeouts_remaining"),
                "field_position": state.game_situation.get("yardline"),
            },
            "alternatives_considered": len(state.proposals),
            "report_source": "live_llm",
        }
        return json.dumps(report_data, indent=2)

    def _deterministic_report(self, state: GraphState, report_source: str = "deterministic") -> str:
        latest_proposal = state.proposals[-1] if state.proposals else {}
        latest_result = self._matching_simulation(state, latest_proposal)
        latest_critique = state.critiques[-1] if state.critiques else {}
        status = "converged" if state.converged else "stopped without convergence"

        # Gather all risk factors from critiques
        all_risk_factors = []
        for c in state.critiques:
            all_risk_factors.extend(c.get("risk_factors", []))
        unique_risks = list(dict.fromkeys(all_risk_factors))  # dedupe preserving order

        # Build structured report
        report_data = {
            "decision": latest_proposal.get("play_type", "unknown"),
            "formation": latest_proposal.get("formation", "unknown"),
            "rationale": latest_proposal.get("rationale", ""),
            "status": status,
            "iterations": state.iteration,
            "simulation": {
                "success_rate": latest_result.get("success_rate"),
                "win_probability_delta": latest_result.get("win_probability_delta"),
                "turnover_rate": latest_result.get("turnover_rate"),
                "turnover_impact": latest_result.get("turnover_impact"),
                "mean_yards": latest_result.get("mean_yards"),
                "confidence_interval": latest_result.get("confidence_interval", {}),
                "risk_score": latest_result.get("risk_score"),
            },
            "risk_factors": unique_risks,
            "critic_verdict": latest_critique.get("feedback", "No critique recorded"),
            "game_context": {
                "score_differential": state.game_situation.get("score_differential"),
                "seconds_remaining": state.game_situation.get("seconds_remaining"),
                "timeouts_remaining": state.game_situation.get("timeouts_remaining"),
                "field_position": state.game_situation.get("yardline"),
            },
            "alternatives_considered": len(state.proposals),
            "report_source": report_source,
        }

        return json.dumps(report_data, indent=2)
