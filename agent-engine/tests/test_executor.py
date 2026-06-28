from orchestrator.core import GraphState, Node, NodeResult, NodeStatus
from orchestrator.executor import GraphExecutor
from orchestrator.state_store import InMemoryStateStore


class RecordingNode(Node):
    """Test double: deterministic node used to exercise graph routing."""

    def __init__(self, name, handler):
        self.name = name
        self.handler = handler
        self.calls = 0

    def run(self, state):
        self.calls += 1
        return self.handler(state)


def test_executor_follows_cycle_and_checkpoints_every_node():
    store = InMemoryStateStore()

    def coach(state):
        proposals = [*state.proposals, {"play_type": "run", "iteration": state.iteration + 1}]
        return NodeResult(NodeStatus.SUCCEEDED, {"proposals": proposals}, "critic")

    def critic(state):
        critiques = [*state.critiques, {"decision": "revise"}]
        return NodeResult(
            NodeStatus.SUCCEEDED,
            {"iteration": state.iteration + 1, "critiques": critiques},
            "coach" if state.iteration == 0 else None,
        )

    executor = GraphExecutor(
        nodes={"coach": RecordingNode("coach", coach), "critic": RecordingNode("critic", critic)},
        entry="coach",
        state_store=store,
    )

    final_state = executor.run(GraphState(run_id="cycle-test", game_situation={"down": 4}))

    assert final_state.iteration == 2
    assert len(final_state.proposals) == 2
    checkpoints = store.history("cycle-test")
    assert [record["node"] for record in checkpoints] == ["coach", "coach", "critic", "coach", "critic"]


def test_executor_records_failed_node_and_stops():
    store = InMemoryStateStore()

    def fail(_state):
        return NodeResult(NodeStatus.FAILED, {}, None, RuntimeError("boom"))

    executor = GraphExecutor(
        nodes={"coach": RecordingNode("coach", fail)},
        entry="coach",
        state_store=store,
        max_retries=0,
    )

    final_state = executor.run(GraphState(run_id="fail-test", game_situation={}))

    assert final_state.failed is True
    assert final_state.failed_node == "coach"
    assert "boom" in final_state.error_message


def test_state_store_resumes_latest_checkpoint():
    store = InMemoryStateStore()
    store.checkpoint(GraphState(run_id="resume-test", game_situation={"down": 4}), "coach")
    store.checkpoint(
        GraphState(run_id="resume-test", game_situation={"down": 4}, iteration=1, converged=True),
        "critic",
    )

    resumed = store.resume("resume-test")

    assert resumed.iteration == 1
    assert resumed.converged is True
