from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from agents.coach import CoachNode
from agents.critic import CriticNode
from agents.report_writer import ReportWriterNode
from api.schemas import GameSituationIn
from nim_client import NimClient
from orchestrator.core import GraphState
from orchestrator.executor import GraphExecutor
from orchestrator.logging_config import get_logger
from orchestrator.models import GameSituation, ValidationError
from orchestrator.nodes import SimulateNode
from orchestrator.state_store import create_state_store
from simulation.engine import SimulationEngine

logger = get_logger("api.runs")
DEFAULT_STATS_DB_PATH = "data/situational_stats.duckdb"


def create_runs_router(
    db_path: str | Path = "postgresql://localhost:5432/strategy_sim",
    use_background_tasks: bool = True,
    live_llm: bool | None = None,
    state_store_backend: str | None = None,
    stats_db_path: str | Path | None = None,
) -> APIRouter:
    router = APIRouter()
    store = create_state_store(str(db_path), backend=state_store_backend)
    resolved_stats_db_path = stats_db_path or os.getenv("STATS_DB_PATH", DEFAULT_STATS_DB_PATH)
    engine: SimulationEngine | None = None

    def get_engine() -> SimulationEngine:
        nonlocal engine
        if engine is None:
            logger.info("Loading simulation stats from %s", resolved_stats_db_path)
            engine = SimulationEngine(seed=42, simulations=500, db_path=resolved_stats_db_path)
        return engine

    def build_executor() -> GraphExecutor:
        api_key = os.getenv("NVIDIA_API_KEY")
        use_live_llm = bool(api_key) if live_llm is None else live_llm
        nim = NimClient(api_key=api_key) if use_live_llm else None
        nodes = {
            "coach": CoachNode(nim_client=nim),
            "simulate": SimulateNode(get_engine()),
            "critic": CriticNode(nim_client=nim),
            "report": ReportWriterNode(nim_client=nim),
        }
        return GraphExecutor(nodes=nodes, entry="coach", state_store=store)

    def execute(initial_state: GraphState) -> None:
        build_executor().run(initial_state)

    @router.post("/runs")
    async def start_run(situation: GameSituationIn) -> dict:
        # Validate internally
        try:
            GameSituation.from_dict(situation.state_payload())
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=str(exc))

        run_id = str(uuid4())
        initial_state = GraphState(
            run_id=run_id,
            game_situation=situation.state_payload(),
            max_iterations=situation.max_iterations,
            ranked_options=get_engine().evaluate_all_options(situation.state_payload()),
        )
        logger.info("Starting run %s: down=%d, distance=%d, yardline=%d",
                    run_id, situation.down, situation.distance, situation.yardline)
        if use_background_tasks:
            asyncio.create_task(asyncio.to_thread(execute, initial_state))
        else:
            execute(initial_state)
        return {"run_id": run_id}

    @router.post("/quick-eval")
    async def quick_eval(situation: GameSituationIn) -> dict:
        """Instant evaluation of all viable play options — no agent loop, sub-second."""
        try:
            GameSituation.from_dict(situation.state_payload())
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=str(exc))

        results = get_engine().evaluate_all_options(situation.state_payload())
        return {"situation": situation.state_payload(), "options": results}

    @router.get("/runs/{run_id}")
    async def get_run(run_id: str) -> dict:
        try:
            return store.resume(run_id).to_dict()
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @router.get("/runs")
    async def list_runs() -> dict:
        return {"runs": store.list_runs()}

    @router.get("/runs/{run_id}/replay")
    async def replay_run(run_id: str) -> dict:
        checkpoints = store.history(run_id)
        if not checkpoints:
            raise HTTPException(status_code=404, detail=f"No checkpoints found for run_id={run_id}")
        return {"run_id": run_id, "checkpoints": checkpoints}

    @router.get("/runs/{run_id}/events")
    async def stream_events(run_id: str):
        async def event_gen():
            last_sequence = -1
            max_wait_seconds = 600  # 10 min max for long NIM calls
            elapsed = 0.0
            poll_interval = 1.0
            while elapsed < max_wait_seconds:
                records = store.events(run_id, after_sequence=last_sequence)
                if records:
                    elapsed = 0.0  # reset on activity
                    for record in records:
                        last_sequence = record["sequence"]
                        yield f"data: {json.dumps(record)}\n\n"
                else:
                    elapsed += poll_interval
                try:
                    state = store.resume(run_id)
                    if state.final_report or state.failed:
                        # Emit any remaining events
                        remaining = store.events(run_id, after_sequence=last_sequence)
                        for record in remaining:
                            yield f"data: {json.dumps(record)}\n\n"
                        break
                except KeyError:
                    pass
                await asyncio.sleep(poll_interval)

        return StreamingResponse(event_gen(), media_type="text/event-stream")

    return router
