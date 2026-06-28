from dataclasses import asdict, dataclass, field
from enum import Enum


class NodeStatus(Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


@dataclass
class GraphState:
    """JSON-serializable state passed between graph nodes."""

    run_id: str
    game_situation: dict
    iteration: int = 0
    max_iterations: int = 5
    ranked_options: list[dict] = field(default_factory=list)
    proposals: list[dict] = field(default_factory=list)
    simulation_results: list[dict] = field(default_factory=list)
    critiques: list[dict] = field(default_factory=list)
    converged: bool = False
    final_report: str | None = None
    failed: bool = False
    failed_node: str | None = None
    error_message: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "GraphState":
        return cls(**data)


@dataclass
class NodeResult:
    status: NodeStatus
    state_patch: dict
    next_node: str | None
    error: Exception | None = None


class Node:
    name: str

    def run(self, state: GraphState) -> NodeResult:
        raise NotImplementedError
