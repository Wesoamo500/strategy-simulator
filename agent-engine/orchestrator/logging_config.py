"""Structured logging with run_id correlation for the strategy simulator."""
from __future__ import annotations

import logging
import threading
from contextvars import ContextVar

_run_id_var: ContextVar[str | None] = ContextVar("run_id", default=None)


def set_run_id(run_id: str) -> None:
    _run_id_var.set(run_id)


def get_run_id() -> str | None:
    return _run_id_var.get()


class CorrelatedFormatter(logging.Formatter):
    """Formatter that injects run_id into every log line."""

    def format(self, record: logging.LogRecord) -> str:
        record.run_id = _run_id_var.get() or "-"
        return super().format(record)


def setup_logging(level: int = logging.INFO) -> None:
    formatter = CorrelatedFormatter(
        fmt="%(asctime)s %(levelname)s [run_id=%(run_id)s] %(name)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    handler = logging.StreamHandler()
    handler.setFormatter(formatter)

    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level)


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(f"strategy_sim.{name}")
