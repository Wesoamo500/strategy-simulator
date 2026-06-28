from __future__ import annotations

import json
from abc import ABC, abstractmethod
from typing import Any

from orchestrator.core import GraphState


class StateStoreBase(ABC):
    @abstractmethod
    def checkpoint(self, state: GraphState, node: str) -> None:
        raise NotImplementedError

    @abstractmethod
    def resume(self, run_id: str) -> GraphState:
        raise NotImplementedError

    @abstractmethod
    def history(self, run_id: str) -> list[dict]:
        raise NotImplementedError

    @abstractmethod
    def list_runs(self) -> list[dict]:
        raise NotImplementedError

    @abstractmethod
    def events(self, run_id: str, after_sequence: int = -1) -> list[dict]:
        raise NotImplementedError

    def _summarize(self, state: GraphState, node: str) -> str:
        if state.failed:
            return state.error_message or "Run failed"
        if node == "report":
            return "Final report generated"
        if node == "critic" and state.critiques:
            return state.critiques[-1].get("feedback", "Critique recorded")
        if node == "simulate" and state.simulation_results:
            return "Simulation completed"
        if node == "coach" and state.proposals:
            return state.proposals[-1].get("rationale", "Proposal recorded")
        return "Run started"


class PostgresStateStore(StateStoreBase):
    def __init__(self, database_url: str):
        try:
            import psycopg
        except ImportError as exc:
            raise RuntimeError("PostgresStateStore requires `psycopg`. Install with `pip install psycopg[binary]`.") from exc

        self._psycopg = psycopg
        self._database_url = database_url
        # Initialize schema on a dedicated connection
        with psycopg.connect(database_url) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS checkpoints (
                    run_id TEXT NOT NULL,
                    step INTEGER NOT NULL,
                    sequence INTEGER NOT NULL,
                    node TEXT NOT NULL,
                    state_json JSONB NOT NULL,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                    PRIMARY KEY (run_id, sequence)
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS events (
                    run_id TEXT NOT NULL,
                    sequence INTEGER NOT NULL,
                    node TEXT NOT NULL,
                    status TEXT NOT NULL,
                    iteration INTEGER NOT NULL,
                    summary TEXT NOT NULL,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                    PRIMARY KEY (run_id, sequence)
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_checkpoints_run_sequence ON checkpoints (run_id, sequence DESC)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_events_run_sequence ON events (run_id, sequence)")
            conn.commit()

    def _conn(self):
        return self._psycopg.connect(self._database_url, autocommit=True)

    def checkpoint(self, state: GraphState, node: str) -> None:
        with self._psycopg.connect(self._database_url) as conn:
            sequence = self._next_sequence_with(conn, state.run_id)
            state_json = json.dumps(state.to_dict())
            with conn.transaction():
                conn.execute(
                    """
                    INSERT INTO checkpoints (run_id, step, sequence, node, state_json)
                    VALUES (%s, %s, %s, %s, %s::jsonb)
                    """,
                    (state.run_id, state.iteration, sequence, node, state_json),
                )
                conn.execute(
                    """
                    INSERT INTO events (run_id, sequence, node, status, iteration, summary)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    (
                        state.run_id,
                        sequence,
                        node,
                        "failed" if state.failed else "succeeded",
                        state.iteration,
                        self._summarize(state, node),
                    ),
                )

    def resume(self, run_id: str) -> GraphState:
        with self._conn() as conn:
            row = conn.execute(
                """
                SELECT state_json FROM checkpoints
                WHERE run_id = %s
                ORDER BY sequence DESC
                LIMIT 1
                """,
                (run_id,),
            ).fetchone()
        if row is None:
            raise KeyError(f"No checkpoints found for run_id={run_id}")
        return GraphState.from_dict(_json_value(row[0]))

    def history(self, run_id: str) -> list[dict]:
        with self._conn() as conn:
            rows = conn.execute(
                """
                SELECT run_id, step, sequence, node, state_json, created_at
                FROM checkpoints
                WHERE run_id = %s
                ORDER BY sequence ASC
                """,
                (run_id,),
            ).fetchall()
        return [
            {
                "run_id": row[0],
                "step": row[1],
                "sequence": row[2],
                "node": row[3],
                "state": _json_value(row[4]),
                "created_at": row[5].isoformat() if hasattr(row[5], "isoformat") else str(row[5]),
            }
            for row in rows
        ]

    def list_runs(self) -> list[dict]:
        with self._conn() as conn:
            rows = conn.execute(
                """
                SELECT c.run_id, c.state_json, c.created_at
                FROM checkpoints c
                JOIN (
                    SELECT run_id, MAX(sequence) AS max_sequence
                    FROM checkpoints
                    GROUP BY run_id
                ) latest ON c.run_id = latest.run_id AND c.sequence = latest.max_sequence
                ORDER BY c.created_at DESC
                """
            ).fetchall()
        return [
            {
                "run_id": row[0],
                "state": _json_value(row[1]),
                "created_at": row[2].isoformat() if hasattr(row[2], "isoformat") else str(row[2]),
            }
            for row in rows
        ]

    def events(self, run_id: str, after_sequence: int = -1) -> list[dict]:
        with self._conn() as conn:
            rows = conn.execute(
                """
                SELECT run_id, sequence, node, status, iteration, summary, created_at
                FROM events
                WHERE run_id = %s AND sequence > %s
                ORDER BY sequence ASC
                """,
                (run_id, after_sequence),
            ).fetchall()
        return [
            {
                "run_id": row[0],
                "sequence": row[1],
                "node": row[2],
                "status": row[3],
                "iteration": row[4],
                "summary": row[5],
                "created_at": row[6].isoformat() if hasattr(row[6], "isoformat") else str(row[6]),
            }
            for row in rows
        ]

    def _next_sequence_with(self, conn, run_id: str) -> int:
        row = conn.execute(
            "SELECT COALESCE(MAX(sequence), -1) + 1 FROM checkpoints WHERE run_id = %s",
            (run_id,),
        ).fetchone()
        return int(row[0])


class InMemoryStateStore(StateStoreBase):
    """Lightweight in-memory store for tests and local dev without a database."""

    def __init__(self):
        self._checkpoints: list[dict] = []
        self._events: list[dict] = []

    def checkpoint(self, state: GraphState, node: str) -> None:
        seq = len([c for c in self._checkpoints if c["run_id"] == state.run_id])
        self._checkpoints.append({
            "run_id": state.run_id,
            "step": state.iteration,
            "sequence": seq,
            "node": node,
            "state": state.to_dict(),
            "created_at": "now",
        })
        self._events.append({
            "run_id": state.run_id,
            "sequence": seq,
            "node": node,
            "status": "failed" if state.failed else "succeeded",
            "iteration": state.iteration,
            "summary": self._summarize(state, node),
            "created_at": "now",
        })

    def resume(self, run_id: str) -> GraphState:
        matches = [c for c in self._checkpoints if c["run_id"] == run_id]
        if not matches:
            raise KeyError(f"No checkpoints found for run_id={run_id}")
        return GraphState.from_dict(matches[-1]["state"])

    def history(self, run_id: str) -> list[dict]:
        return [c for c in self._checkpoints if c["run_id"] == run_id]

    def list_runs(self) -> list[dict]:
        seen: dict[str, dict] = {}
        for c in self._checkpoints:
            seen[c["run_id"]] = c
        return list(seen.values())

    def events(self, run_id: str, after_sequence: int = -1) -> list[dict]:
        return [e for e in self._events if e["run_id"] == run_id and e["sequence"] > after_sequence]


# Backward-compatible alias used by existing code
StateStore = InMemoryStateStore


def create_state_store(database_url: str | None = None, backend: str | None = None) -> StateStoreBase:
    url = database_url or "postgresql://localhost:5432/strategy_sim"
    if url == ":memory:":
        return InMemoryStateStore()
    return PostgresStateStore(url)


def _json_value(value: Any) -> dict:
    if isinstance(value, str):
        return json.loads(value)
    return value
