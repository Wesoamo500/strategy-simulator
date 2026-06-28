from dataclasses import replace
import time

from orchestrator.core import GraphState, Node, NodeResult, NodeStatus
from orchestrator.logging_config import get_logger, set_run_id
from orchestrator.models import NodeExecutionError

logger = get_logger("executor")


class GraphExecutor:
    def __init__(
        self,
        nodes: dict[str, Node],
        entry: str,
        state_store: "StateStore",
        max_retries: int = 2,
        retry_backoff_seconds: float = 0.05,
    ):
        self.nodes = nodes
        self.entry = entry
        self.state_store = state_store
        self.max_retries = max_retries
        self.retry_backoff_seconds = retry_backoff_seconds

    def run(self, initial_state: GraphState) -> GraphState:
        set_run_id(initial_state.run_id)
        state = initial_state
        current = self.entry
        self.state_store.checkpoint(state, node=current)
        logger.info("Starting graph execution, entry=%s, max_iterations=%d", current, state.max_iterations)

        while current is not None:
            node = self.nodes[current]
            start = time.perf_counter()
            result = self._run_node_with_retry(node, state)
            elapsed_ms = (time.perf_counter() - start) * 1000

            if result.status == NodeStatus.FAILED:
                logger.error("Node '%s' FAILED after %.1fms: %s", current, elapsed_ms, result.error)
                state = self._handle_failure(node, state, result.error)
                break

            logger.info("Node '%s' succeeded in %.1fms, next=%s", current, elapsed_ms, result.next_node)
            state = self._apply_patch(state, result.state_patch)
            self.state_store.checkpoint(state, node=current)
            current = result.next_node

        logger.info("Graph execution complete. converged=%s, iterations=%d", state.converged, state.iteration)
        return state

    def _run_node_with_retry(self, node: Node, state: GraphState) -> NodeResult:
        attempts = self.max_retries + 1
        for attempt in range(attempts):
            try:
                return node.run(state)
            except Exception as exc:
                if attempt < attempts - 1:
                    wait = self.retry_backoff_seconds * (2 ** attempt)
                    logger.warning(
                        "Node '%s' attempt %d/%d failed (%s), retrying in %.2fs",
                        node.name, attempt + 1, attempts, exc, wait
                    )
                    time.sleep(wait)
                else:
                    return NodeResult(NodeStatus.FAILED, {}, None, exc)
        return NodeResult(NodeStatus.FAILED, {}, None, RuntimeError("unreachable retry state"))

    def _apply_patch(self, state: GraphState, patch: dict) -> GraphState:
        unknown = set(patch) - set(GraphState.__dataclass_fields__)
        if unknown:
            raise NodeExecutionError("executor", f"State patch contains unknown fields: {sorted(unknown)}")
        return replace(state, **patch)

    def _handle_failure(self, node: Node, state: GraphState, error: Exception | None) -> GraphState:
        failed_state = replace(
            state,
            failed=True,
            failed_node=node.name,
            error_message=str(error) if error else "Unknown node failure",
        )
        self.state_store.checkpoint(failed_state, node=node.name)
        return failed_state
