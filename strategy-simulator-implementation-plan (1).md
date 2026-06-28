# Strategy Simulator — Implementation Plan
### A production-grade, cyclic multi-agent orchestration system for sports play-calling strategy

---

## 1. Project Summary

**What you're building:** a system where a **Coach agent** proposes a play-calling strategy for a specific game situation, a deterministic **Simulation Engine** evaluates the strategy against real statistical outcome data, and a **Critic agent** decides whether to accept the strategy or send it back to the Coach with specific feedback — looping until the strategy converges or a max-iteration safeguard fires. A final **Report agent** writes up the recommendation with full reasoning trail.

This is *not* a linear pipeline. It's a cyclic graph: `Coach → Simulate → Critique → (loop back to Coach, or terminate)`. That cycle is the entire point of the project — it's the orchestration pattern most tutorials skip and most frameworks make you trust a black box for. You're building the graph executor, the state machine, and the loop-termination logic yourself.

**Domain:** NFL 4th-down / end-of-game play-calling decisions (e.g., "4th-and-2, own 38, down 4, 1:50 left — what's the call?"). This domain is chosen deliberately: public, well-documented play-by-play data exists (`nflverse`/`nflfastR`), so your simulator can be grounded in real outcome distributions instead of LLM-hallucinated football knowledge. The architecture generalizes to any sport with situational outcome data — basketball end-game ATOs, soccer set pieces — but NFL has the richest free public dataset to start with.

**Why this is a strong portfolio piece:** it demonstrates a cyclic graph (harder than DAGs), a hand-built orchestration engine (not "I called CrewAI"), grounding an LLM agent in real data via a deterministic tool rather than letting it freelance, and the full set of production concerns — state persistence, retries, rate-limit handling, observability, tests — running on a free inference backend (NVIDIA NIM) with real constraints you have to engineer around.

**How it's served:** the orchestration engine and simulation logic (Sections 3–5) are plain Python with no web dependency. A thin FastAPI backend (Section 6) wraps the executor and streams progress over Server-Sent Events, and a small React frontend (Section 7) renders the iteration trail live as it happens — Coach proposes, Simulate runs, Critic decides, loop or stop. The CLI from earlier drafts of this plan still exists for quick local runs, but the API + UI is what makes a multi-iteration cyclic agent loop something you can actually *watch happen* instead of reading a final report.

---

## 2. Architecture Overview

```
   ┌───────────────────┐        SSE / HTTP        ┌───────────────────────┐
   │  React Frontend    │ ◀──────────────────────▶ │   FastAPI Backend      │
   │  (Live Run View,   │                          │  (Section 6 — thin     │
   │   §7)               │                          │   wrapper, no logic)   │
   └───────────────────┘                          └───────────┬───────────┘
                                                                 │ calls
                                                                 ▼
                         ┌─────────────────────────────────────┐
                         │            Orchestrator              │
                         │  (custom graph executor, this is     │
                         │   the core artifact of the project)  │
                         └───────────────┬───────────────────────┘
                                          │
              ┌───────────────────────────┼───────────────────────────┐
              ▼                           ▼                           ▼
      ┌───────────────┐           ┌───────────────┐           ┌───────────────┐
      │  Coach Node    │──propose─▶│ Simulate Node │──result──▶│  Critic Node   │
      │  (LLM agent)   │           │ (deterministic │           │  (LLM agent)   │
      │                │◀─feedback─│  Monte Carlo  │           │                │
      └───────────────┘            │     tool)      │           └───────┬────────┘
              ▲                    └───────────────┘                    │
              │                                                          │
              └──────────────── loop edge (if not converged) ◀──────────┘
                                                                          │
                                                          converged ──────┘
                                                                          ▼
                                                                 ┌───────────────┐
                                                                 │  Report Node   │
                                                                 │  (LLM agent)   │
                                                                 └───────────────┘
```

Key design decision: **the Simulate node is not an LLM.** It's a deterministic statistical/Monte Carlo tool that samples from empirical outcome distributions (success rate, yards-gained distribution, turnover rate) conditioned on down/distance/formation/play-type, computed from real play-by-play data. This keeps the system grounded — the LLM agents reason about strategy, but outcomes come from data, not imagination. It also makes the system reproducible: same seed, same situation, same simulated outcome.

A second design decision worth noting up front: **the frontend and backend are a presentation layer, not where the project's complexity lives.** The FastAPI service in Section 6 doesn't contain orchestration logic — it calls the same `GraphExecutor` the CLI calls, and exposes its progress over HTTP/SSE. If you stripped the API and UI out entirely, the orchestrator, simulation engine, and agents would still fully function from the CLI. That separation is intentional and worth calling out — it's why adding a UI later didn't require restructuring the core engine.

---

## 3. Core Orchestration Engine (the part you're building from scratch)

This is the heart of the portfolio value. Don't reach for LangGraph — implement these primitives yourself.

### 3.1 Core abstractions

```python
# orchestrator/core.py
from dataclasses import dataclass, field
from typing import Callable, Any
from enum import Enum

class NodeStatus(Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"

@dataclass
class GraphState:
    """The single source of truth passed between nodes. Must be JSON-serializable
    for checkpointing."""
    run_id: str
    game_situation: dict
    iteration: int = 0
    max_iterations: int = 5
    proposals: list[dict] = field(default_factory=list)
    simulation_results: list[dict] = field(default_factory=list)
    critiques: list[dict] = field(default_factory=list)
    converged: bool = False
    final_report: str | None = None

@dataclass
class NodeResult:
    status: NodeStatus
    state_patch: dict          # fields to merge into GraphState
    next_node: str | None      # explicit routing decision
    error: Exception | None = None

class Node:
    name: str
    def run(self, state: GraphState) -> NodeResult:
        raise NotImplementedError
```

### 3.2 The graph executor (supports cycles, unlike a plain DAG runner)

```python
# orchestrator/executor.py
class GraphExecutor:
    def __init__(self, nodes: dict[str, Node], entry: str, state_store: "StateStore"):
        self.nodes = nodes
        self.entry = entry
        self.state_store = state_store

    def run(self, initial_state: GraphState) -> GraphState:
        state = initial_state
        current = self.entry
        self.state_store.checkpoint(state, node=current)

        while current is not None:
            node = self.nodes[current]
            result = self._run_node_with_retry(node, state)

            if result.status == NodeStatus.FAILED:
                self._handle_failure(node, state, result.error)
                break

            state = self._apply_patch(state, result.state_patch)
            self.state_store.checkpoint(state, node=current)  # persist after every step

            current = result.next_node  # this is what allows cycles —
                                          # a node can route back to an earlier node
        return state
```

The loop-termination logic (the genuinely hard part of a cyclic graph) lives in the Critic node's routing decision — not in the executor. The executor just follows whatever `next_node` it's told. Termination conditions to implement explicitly:

- **Convergence:** Critic approves the proposal.
- **Diminishing returns:** simulated win-probability improvement between iterations falls below an epsilon.
- **Hard cap:** `state.iteration >= state.max_iterations` — this is your safety valve against infinite loops, which is the single most important thing to get right in a cyclic graph. Test this path explicitly.

### 3.3 State persistence (checkpoint after every node, not just at the end)

```python
# orchestrator/state_store.py
import sqlite3, json

class StateStore:
    def __init__(self, db_path="runs.db"):
        self.conn = sqlite3.connect(db_path)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS checkpoints (
                run_id TEXT, step INTEGER, node TEXT,
                state_json TEXT, created_at TEXT,
                PRIMARY KEY (run_id, step)
            )""")

    def checkpoint(self, state: GraphState, node: str):
        self.conn.execute(
            "INSERT INTO checkpoints VALUES (?,?,?,?,datetime('now'))",
            (state.run_id, state.iteration, node, json.dumps(state.__dict__))
        )
        self.conn.commit()

    def resume(self, run_id: str) -> GraphState:
        """Load the latest checkpoint — lets you resume a crashed run instead
        of re-spending NVIDIA credits and rate-limit budget from scratch."""
        ...
```

This is the detail that separates a toy from something production-credible: **every step is checkpointed, not just final results.** If the process dies on iteration 3 of 5 (rate limit, crash, whatever), you resume from iteration 3, not zero.

---

## 4. Data Layer

Use the public `nflverse`/`nflfastR` play-by-play dataset (CSV, free, no auth) to build situational base rates:

- Group historical plays by `(down, distance_bucket, yardline_bucket, play_type, formation)`
- For each group, compute: success rate, mean/stddev yards gained, turnover rate, and the resulting win-probability delta (nflfastR already includes computed win probability columns, so you don't need to build your own WP model from scratch)
- Store this as a precomputed lookup table (Parquet or SQLite) — this is what the Simulate node samples from at runtime, so the simulation is instant and doesn't depend on any external API

```python
# data/build_situational_table.py
# One-time offline job: ingest raw play-by-play CSV, bucket situations,
# compute outcome distributions, write to situational_stats.db
```

If a given exact situation has too few historical samples, fall back to the nearest broader bucket (e.g., collapse distance into "short/medium/long") rather than returning noisy stats from 3 historical plays — note this fallback explicitly in your README, it's the kind of data-quality judgment call that's worth calling out in an interview.

---

## 5. Agent Design

### 5.1 NVIDIA NIM setup

NIM exposes an OpenAI-compatible endpoint, so you use the standard `openai` Python client pointed at NVIDIA's base URL:

```python
from openai import OpenAI
client = OpenAI(
    api_key=os.environ["NVIDIA_API_KEY"],   # starts with nvapi-
    base_url="https://integrate.api.nvidia.com/v1"
)
```

**Model choice matters for this project** because both the Coach and Critic need reliable structured/function-calling output (you're parsing their output into your `GraphState`, not displaying free text). Models on NIM confirmed to support OpenAI-format function calling include Llama 3.1 70B/405B Instruct, Nemotron-3-Super, GLM 4.7/5.1, Mixtral 8x22B, and Qwen 2.5 72B — check each model's card on build.nvidia.com before committing, since free-tier model availability does change.

Suggested split:
- **Coach** → `meta/llama-3.1-70b-instruct` (strong general reasoning, well-tested function calling)
- **Critic** → a different model (e.g. Nemotron-3-Super or Qwen 2.5 72B) — using a *different* model for the Critic than the Coach is a deliberate design choice worth calling out: it avoids the failure mode where the same model just rubber-stamps its own proposal, and it demonstrates you can handle heterogeneous agents in one graph, which is a real production pattern (different models for different cognitive jobs).
- **Report writer** → can reuse either model; this node only runs once per game situation, so cost/rate-limit pressure doesn't matter here.

### 5.2 Coach node — structured proposal schema

Force structured output via function calling (don't parse free text):

```python
COACH_TOOL_SCHEMA = {
    "name": "propose_play",
    "parameters": {
        "type": "object",
        "properties": {
            "play_type": {"type": "string", "enum": ["run", "short_pass", "deep_pass", "trick_play"]},
            "formation": {"type": "string"},
            "rationale": {"type": "string"},
            "confidence": {"type": "number"}
        },
        "required": ["play_type", "formation", "rationale", "confidence"]
    }
}
```

The Coach's prompt includes the current `game_situation`, plus the full history of prior proposals + simulation results + critiques from `state.proposals/simulation_results/critiques` — this is what makes it iterate intelligently instead of repeating itself. Feeding the loop history back in is the actual "intelligence" of the cyclic design.

### 5.3 Critic node — routing decision, not just commentary

The Critic's output must include a structured `decision` field (`approve` / `revise`) plus specific feedback text. This decision is what the Critic node uses to set `next_node` in the executor — either `"report"` or back to `"coach"`. This is where your graph's cycle is actually implemented.

---

## 6. Backend API Layer

The orchestrator and simulation engine from Sections 3–5 are framework-agnostic Python — they don't know or care whether they're invoked from a CLI or a web request. That's deliberate, and it's what makes adding a backend here mostly a thin wrapping exercise rather than a rewrite.

**Why expose this as an API at all, instead of just the CLI:** a CLI proves the engine works; an API proves it's a *service* — something a UI, another system, or a teammate could call. It's a small addition on top of work you've already done, and it's the difference between "a script I ran" and "a thing I built," which matters when presenting this in a portfolio.

### 6.1 Framework and shape

Use **FastAPI** (async, OpenAPI docs for free, plays well with the existing dataclass-based `GraphState` via Pydantic). The API is a thin layer over `GraphExecutor` — it does not reimplement orchestration logic.

```python
# api/main.py
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="Strategy Simulator API")
app.add_middleware(CORSMiddleware, allow_origins=["*"])  # tighten for real deployment

# Endpoints:
# POST   /runs                 -> start a new run for a game_situation, returns run_id
# GET    /runs/{run_id}         -> current GraphState (poll for status while running)
# GET    /runs/{run_id}/events  -> Server-Sent Events stream of node-by-node progress
# GET    /runs                  -> list past runs (id, situation summary, converged, created_at)
# GET    /runs/{run_id}/replay  -> full checkpoint history for the replay view (Section 7.2)
```

### 6.2 Why streaming matters here specifically

A single run takes several LLM calls across multiple iterations — this is not a sub-second request/response. Two reasonable options:

- **Background task + polling:** `POST /runs` kicks off the graph in a background task (FastAPI's `BackgroundTasks`, or a simple `asyncio.create_task` for this scale of project) and returns `run_id` immediately. The frontend polls `GET /runs/{run_id}` every second or two.
- **Server-Sent Events (recommended):** `GET /runs/{run_id}/events` streams a small JSON event after every node completes (`{node, status, iteration, summary}`), reusing the exact same structured log records from Section 9's observability work. This gives the frontend a live "Coach proposed → Simulating → Critic reviewing..." feed instead of a generic spinner, and it's a natural fit since the executor already checkpoints after every node — you're just also pushing that checkpoint to an event stream.

SSE is the better choice here: it's simpler than WebSockets for a one-directional progress feed, and it maps directly onto the executor's existing "checkpoint after every node" structure — no separate event design needed.

```python
# api/runs.py (sketch)
@app.post("/runs")
async def start_run(situation: GameSituationIn) -> dict:
    run_id = str(uuid4())
    initial_state = GraphState(run_id=run_id, game_situation=situation.dict())
    asyncio.create_task(execute_and_record(executor, initial_state))
    return {"run_id": run_id}

@app.get("/runs/{run_id}/events")
async def stream_events(run_id: str):
    async def event_gen():
        async for record in subscribe_to_run(run_id):   # tails the structured log
            yield f"data: {json.dumps(record)}\n\n"
    return StreamingResponse(event_gen(), media_type="text/event-stream")
```

### 6.3 Reusing what already exists

Nothing in Sections 3–5 changes. Specifically:
- `StateStore` (3.3) already persists every checkpoint — `GET /runs/{run_id}/replay` is just a read query against `runs.db`, not new state-management logic.
- The structured logs (Section 9) are the same records the SSE stream tails — one log format serves both the observability story and the live UI.
- The rate limiter and retry logic (Section 8, *Error Handling*) sit underneath the API exactly as they sit underneath the CLI — a web request doesn't bypass NIM's rate limit, so this layer matters even more once a UI can trigger runs casually.

### 6.4 Validation and errors at the API boundary

- Validate `game_situation` input with a Pydantic model (down, distance, yardline, time remaining, score differential) before it ever reaches the graph — fail fast with a 422 rather than letting a malformed situation propagate into a Coach prompt.
- Map internal node failures (Section 8's `NodeStatus.FAILED`) to a clear API error shape (`{run_id, failed_node, error_message}`) rather than a raw 500 — the frontend needs to distinguish "still running" from "failed, here's why."

---

## 7. Frontend

The frontend's job is to make the thing this project is actually about — a cyclic, multi-iteration agent loop — visible. A generic "submit form, wait, see result" UI would hide the most interesting part of the system. The iteration trail (Coach proposes → simulated outcome → Critic's verdict → loop or stop) should be the centerpiece of the screen, not a debug log you have to dig for.

### 7.1 Stack

A small **React + TypeScript** single-page app (Vite for the dev server/build) is enough — this doesn't need a meta-framework, server-side rendering, or a router beyond one or two views. Keep it proportional to the project: the orchestration engine is the substance; the frontend's job is to present it clearly, not to be a second project in its own right.

Suggested pages:
- **New Run** — a form for the game situation (down, distance, yardline, time, score differential), submits to `POST /runs`, then redirects into the live view.
- **Live Run View** — the centerpiece screen, described below.
- **Run History** — list of past runs from `GET /runs`, each linking back into the same Live Run View in its completed/replay state.

### 7.2 The Live Run View (this is the screen that matters)

Render the iteration trail as a vertical timeline, one block per loop iteration, each block showing three sub-steps side by side:

```
Iteration 1
┌─────────────────┐   ┌──────────────────┐   ┌──────────────────┐
│ Coach proposes    │  │ Simulated result  │  │ Critic verdict    │
│ play_type: ...    │→│ win_prob: 0.41     │→│ decision: revise  │
│ rationale: ...     │  │ success_rate: ... │  │ feedback: "..."   │
└─────────────────┘   └──────────────────┘   └──────────────────┘
         ↓ (loop back, shown as a visible connecting arrow)
Iteration 2
┌─────────────────┐   ┌──────────────────┐   ┌──────────────────┐
│ ...                │  │ ...                 │  │ decision: approve  │
└─────────────────┘   └──────────────────┘   └──────────────────┘
         ↓
Final Report
```

Concretely:
- Subscribe to `GET /runs/{run_id}/events` (`EventSource` in the browser — native SSE support, no library needed) and append a new block as each node completes, rather than waiting for the whole run to finish.
- Color-code by `NodeStatus` (running / succeeded / failed) so a stalled or failed node is visually obvious, not just a hung spinner.
- Show the hard iteration cap explicitly — e.g. "Iteration 3 of 5 max" — so when the adversarial non-converging case happens, the UI honestly reflects "stopped at the cap, did not converge" rather than implying success.
- The completed/replay state of this same view (fed from `GET /runs/{run_id}/replay` instead of the live event stream) is what doubles as your portfolio demo recording — build the view once, get both the live experience and the replay artifact from the "polish for portfolio" step in Section 12.

### 7.3 Why this is worth building (and why it's still a small piece of the project)

This UI is presentation, not architecture — the cyclic graph executor, the deterministic simulation, the rate limiter, and the termination logic are still the substance of the project and the part to go deepest on. But a live, step-by-step view of a cyclic agent loop actually converging (or hitting its cap and honestly saying so) is a far more convincing portfolio demo than a terminal log, and it's a thin layer on top of infrastructure you're already building for Section 9's observability anyway — the SSE stream and the structured log are the same data serving two purposes.

Keep scope tight: no auth, no multi-user concerns, no design system beyond clean defaults (plain CSS or a minimal utility framework is plenty). The interesting engineering already happened in Sections 3–6; the frontend's only job is to not bury it.

---

## 8. Error Handling & Resilience

This is where "production-level" gets tested for real, especially against a free-tier API.

- **NVIDIA NIM rate limit (~40 requests/min, account-wide):** implement a token-bucket limiter wrapping every NIM call, not just naive retry-after-failure. With Coach + Critic both calling the API across up to `max_iterations` cycles, you can burn through the limit fast — build the limiter before you build the agents, not after you hit 429s.
- **Retry with backoff** on transient errors (429, 500, timeout) — exponential backoff, max 3 attempts, then fail the node explicitly rather than hanging.
- **Schema validation failures** (LLM returns malformed function-call args): retry once with an explicit "your last response didn't match the schema" correction prompt; if it fails twice, fail the node and surface the raw output in the error log rather than crashing silently.
- **Model deprecation:** NIM's free-tier model catalog changes over time. Keep model names in a config file, not hardcoded in node logic, so a model swap is a one-line change.
- **Hard iteration cap:** as above — this is non-negotiable. Test it with a deliberately disagreeable mock Critic that never approves, to confirm the graph terminates instead of looping forever and burning your credit budget.

---

## 9. Observability

Log every node execution as a structured record (JSON lines, or SQLite alongside checkpoints):

```
{run_id, iteration, node, status, latency_ms, model_used, tokens_in, tokens_out, timestamp}
```

This gives you two things worth having for a portfolio demo: (1) a replay view — "show me exactly what happened in run X, step by step," and (2) a cost/credit dashboard — since NIM credits are finite, tracking consumption per run is a real production concern, not busywork.

---

## 10. Testing Strategy

- **Unit tests on the executor** with mock nodes (no real LLM calls) — verify cycle routing, checkpoint-after-every-step, and the hard iteration cap terminate correctly.
- **Unit tests on the Simulation Engine** — deterministic given a fixed random seed; verify it returns sane outcome distributions for known situations.
- **Integration tests with recorded LLM responses** (cassette/fixture pattern) — don't burn real API calls or rate-limit budget in CI; record a handful of real Coach/Critic responses once, replay them in tests.
- **Golden-path test:** a known 4th-down situation where the "obviously correct" play is well documented (e.g., conventional 4th-and-short analytics) — assert the system converges on something reasonable within N iterations.
- **Adversarial test:** a Critic mock that never approves — assert the hard cap fires and the system still produces a (flagged "did not converge") report rather than crashing.
- **API tests:** hit `POST /runs` and `GET /runs/{run_id}` against a test client (FastAPI's `TestClient`) using the same mock-node and fixture patterns above — verify a 422 on malformed `game_situation`, and that a failed node surfaces as a structured error, not a raw 500.
- **Frontend smoke test:** one test (e.g. with Vitest + React Testing Library, or just manual verification for a project this size) confirming the Live Run View renders an iteration block per SSE event and correctly displays the "stopped at cap, did not converge" state — this is the same adversarial case as above, now verified at the UI layer too.

---

## 11. Project Structure

```
strategy-simulator/
├── orchestrator/
│   ├── core.py            # GraphState, Node, NodeResult
│   ├── executor.py         # GraphExecutor — cycle support
│   ├── state_store.py      # SQLite checkpointing
│   └── rate_limiter.py     # token-bucket limiter for NIM's 40 rpm cap
├── agents/
│   ├── coach.py
│   ├── critic.py
│   └── report_writer.py
├── simulation/
│   ├── build_situational_table.py   # offline data prep
│   └── engine.py                     # Monte Carlo sampler
├── nim_client.py            # OpenAI-compatible client wrapper + retry/backoff
├── api/
│   ├── main.py              # FastAPI app, CORS, router registration
│   ├── runs.py               # POST/GET /runs, SSE event stream, replay endpoint
│   └── schemas.py            # Pydantic request/response models
├── frontend/
│   ├── src/
│   │   ├── pages/
│   │   │   ├── NewRun.tsx
│   │   │   ├── LiveRunView.tsx     # the iteration-timeline centerpiece (7.2)
│   │   │   └── RunHistory.tsx
│   │   ├── components/
│   │   │   └── IterationBlock.tsx   # Coach / Simulate / Critic three-up card
│   │   └── api/client.ts            # fetch + EventSource wrapper around the backend
│   ├── index.html
│   └── vite.config.ts
├── data/
│   └── situational_stats.db
├── tests/
│   ├── test_executor.py
│   ├── test_simulation_engine.py
│   ├── test_api.py          # FastAPI TestClient tests
│   └── fixtures/            # recorded LLM responses for integration tests
├── logs/
├── cli.py                   # entry point: run a single situation end-to-end (still useful for quick local testing without the UI)
└── README.md
```

---

## 12. Build Order (phased, so you always have something demoable)

1. **Data + Simulation Engine** — build the situational stats table and the deterministic Monte Carlo sampler. Test it standalone before any LLM is involved.
2. **Single-pass agent loop, no cycle** — Coach proposes once, Simulate runs once, Report writes up the result. Get the NIM integration and structured output working end-to-end.
3. **Add the Critic and the cycle** — implement the loop-back routing and the hard iteration cap. This is the centerpiece; don't rush it.
4. **Checkpointing + resume** — add the StateStore, verify you can kill the process mid-run and resume cleanly.
5. **Resilience layer** — rate limiter, retries, schema-validation recovery.
6. **Observability** — structured logging, a simple CLI command to replay/inspect a past run.
7. **Tests** — unit + integration + the two adversarial cases above. At this point the engine is fully validated and demoable from the CLI alone — everything from here on is making it presentable, not proving it works.
8. **Backend API** — wrap the existing executor in FastAPI: `POST /runs`, `GET /runs/{run_id}`, the SSE event stream, and the replay endpoint. This should be close to a pure wrapping exercise since the engine underneath doesn't change.
9. **Frontend** — the New Run form, then the Live Run View (the iteration timeline is the part worth spending real time on), then Run History. Build against the real backend from day one rather than mocking it — the SSE stream is simple enough that mocking it would cost more than it saves.
10. **Polish for portfolio** — README with the architecture diagram, a short recorded demo (the Live Run View itself, walking through a converging run and the adversarial non-converging one), and a written explanation of the design decisions (especially: why deterministic simulation instead of an LLM "simulator," why two different models, why the hard cap matters, and why the orchestration engine — not the UI — is the part to talk about first in an interview).

---

## 13. What to Emphasize When Presenting This

When you talk about this project in an interview or on a portfolio page, the things worth highlighting explicitly are:
- You built the graph executor yourself, including cycle support — most candidates only know "I used LangGraph."
- The simulation is grounded in real data via a deterministic tool, not an LLM hallucinating outcomes — a deliberate architecture choice to control reliability.
- You handled a real-world constraint (NIM's 40 req/min cap) with an actual rate limiter, not just hoping it doesn't 429.
- Every step is checkpointed — the system can crash and resume without re-doing work or re-spending budget.
- You tested the failure mode that matters most in a cyclic graph: does it actually terminate.
- The API and UI are thin, deliberate layers on top of that engine, not the point of the project — say this explicitly, so the orchestration work doesn't get mistaken for "just a web app." The fact that adding them was easy is itself evidence the core abstractions (Section 3) were designed well.

---

## 14. Reasonable Future Extensions (mention, don't build yet)

- Swap the NFL domain for a second sport to prove the engine generalizes (same executor, different data layer + agents).
- Add a "library of past converged strategies" the Coach can retrieve from for similar situations (a simple retrieval step before proposing) — this would be a natural place to add a memory layer if you want to extend the project later.
- Add lightweight auth and per-user run history if you ever want multiple people using the deployed frontend rather than just yourself.
- WebSocket-based live collaboration (multiple viewers watching the same run) — not worth it for a solo portfolio project, but a natural extension of the SSE infrastructure if it ever comes up.
