from __future__ import annotations

from orchestrator.core import GraphState, Node, NodeResult, NodeStatus
from simulation.engine import SimulationEngine


class SimulateNode(Node):
    name = "simulate"

    def __init__(self, engine: SimulationEngine | None = None):
        self.engine = engine or SimulationEngine()

    def run(self, state: GraphState) -> NodeResult:
        if not state.proposals:
            raise ValueError("SimulateNode requires at least one proposal")
        result = self.engine.evaluate(state.game_situation, state.proposals[-1])
        return NodeResult(
            NodeStatus.SUCCEEDED,
            {"simulation_results": [*state.simulation_results, result]},
            "critic",
        )
