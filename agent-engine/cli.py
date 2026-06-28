from __future__ import annotations

import argparse
import json
import os
from uuid import uuid4

from agents.coach import CoachNode
from agents.critic import CriticNode
from agents.report_writer import ReportWriterNode
from orchestrator.core import GraphState
from orchestrator.executor import GraphExecutor
from orchestrator.nodes import SimulateNode
from orchestrator.state_store import create_state_store
from simulation.engine import SimulationEngine


def build_executor(
    runs_db_path: str,
    stats_db_path: str,
    live_llm: bool = False,
    state_store_backend: str | None = None,
) -> GraphExecutor:
    store = create_state_store(runs_db_path, backend=state_store_backend)
    nim = None
    if live_llm:
        from nim_client import NimClient
        nim = NimClient()
    nodes = {
        "coach": CoachNode(nim_client=nim),
        "simulate": SimulateNode(engine=SimulationEngine(db_path=stats_db_path)),
        "critic": CriticNode(nim_client=nim),
        "report": ReportWriterNode(nim_client=nim),
    }
    return GraphExecutor(nodes=nodes, entry="coach", state_store=store)


def main() -> None:
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass

    parser = argparse.ArgumentParser(description="Run a strategy simulation")
    parser.add_argument("--down", type=int, default=4)
    parser.add_argument("--distance", type=int, default=2)
    parser.add_argument("--yardline", type=int, default=38)
    parser.add_argument("--score-differential", type=int, default=-4)
    parser.add_argument("--seconds-remaining", type=int, default=110)
    parser.add_argument("--quarter", type=int, default=4)
    parser.add_argument("--timeouts-remaining", type=int, default=3)
    parser.add_argument("--opponent-timeouts", type=int, default=3)
    parser.add_argument("--opponent-team", type=str, default=None, help="Defensive team abbreviation e.g. KC, BUF")
    parser.add_argument("--max-iterations", type=int, default=5)
    parser.add_argument("--runs-db-path", default=os.getenv("RUNS_DB_PATH", "postgresql://localhost:5432/strategy_sim"))
    parser.add_argument("--state-store-backend", default=os.getenv("STATE_STORE_BACKEND", "postgres"), choices=["postgres", "postgresql"])
    parser.add_argument("--stats-db-path", default="data/situational_stats.duckdb")
    parser.add_argument("--live-llm", action="store_true", help="Use NVIDIA NIM LLM agents instead of deterministic logic")
    args = parser.parse_args()

    game_situation = {
        "down": args.down,
        "distance": args.distance,
        "yardline": args.yardline,
        "score_differential": args.score_differential,
        "seconds_remaining": args.seconds_remaining,
        "quarter": args.quarter,
        "timeouts_remaining": args.timeouts_remaining,
        "opponent_timeouts": args.opponent_timeouts,
    }
    if args.opponent_team:
        game_situation["opponent_team"] = args.opponent_team

    state = GraphState(
        run_id=str(uuid4()),
        game_situation=game_situation,
        max_iterations=args.max_iterations,
        ranked_options=SimulationEngine(db_path=args.stats_db_path).evaluate_all_options(game_situation),
    )
    final_state = build_executor(
        args.runs_db_path,
        args.stats_db_path,
        args.live_llm,
        state_store_backend=args.state_store_backend,
    ).run(state)
    print(json.dumps(final_state.to_dict(), indent=2))


if __name__ == "__main__":
    main()
