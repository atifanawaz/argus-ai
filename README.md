# Argus — Autonomous Multi-Agent Incident Response System

Argus is an autonomous multi-agent AI system that investigates production
incidents end-to-end — from raw telemetry to a cited, confidence-scored
root cause report — without human intervention. Five coordinated LLM
agents (log, metrics, and trace analysis, an adversarial skeptic that
actively tries to falsify the working hypothesis, and a synthesizer) run
through a guardrail-enforced orchestration pipeline built around a strict
finite-state machine.

Built as five cumulative modules: agent orchestration core, a FastAPI +
PostgreSQL backend with live WebSocket streaming, a fault-injectable
sandbox environment for reproducible testing, a React/TypeScript
operations console, and a genuine evaluation harness with a golden
dataset and measurable accuracy.

## Why this exists

Most agentic AI demos are a single LLM call wrapped in a chat UI. Argus is
a demonstration of what production AI engineering actually requires:
guardrails against runaway agent loops, adversarial self-verification
before trusting a conclusion, a persisted and auditable investigation
trail, and an eval harness that produces a real accuracy number instead
of a demo that just happened to work once.

## Architecture

┌─────────────┐ ┌──────────────┐ ┌─────────────────────────┐
│ Frontend │────▶│ Backend │────▶│ Groq (LLM provider) │
│ React + WS │◀────│ FastAPI + │ │ openai/gpt-oss-20b │
└─────────────┘ WS │ PostgreSQL │ └─────────────────────────┘
└──────┬───────┘
│
┌──────▼───────┐
│ Sandbox App │ ← fault injection,
│ (telemetry) │ synthetic incidents
└───────────────┘


**Investigation pipeline**: `Orchestrator (plan)` → `Log / Metrics / Trace
agents (gather evidence)` → `Skeptic agent (adversarial verification)` →
`Synthesizer (final report)`, enforced by a state machine that cannot skip
the verification stage, with step budgets, per-agent tool-call limits, and
loop detection at every stage.

## Tech stack

**Backend**: FastAPI, PostgreSQL, SQLAlchemy, Alembic, Redis, WebSockets, Groq (OpenAI-compatible API)
**Frontend**: React, TypeScript, Tailwind CSS, Vite, Vitest
**Infra**: Docker Compose, pytest, Vitest

## Project structure

argus/
├── backend/ FastAPI app: agents, orchestration, API, eval harness
├── sandbox-app/ Fault-injectable microservice for reproducible testing
├── frontend/ React operations console
├── infra/ Reference observability configs
├── docker-compose.yml
└── Makefile


## Running locally

Requires Docker Desktop and a free Groq API key (no card required —
[console.groq.com/keys](https://console.groq.com/keys)).

```bash
git clone https://github.com/atifanawaz/argus.git
cd argus
cp .env.example .env
# edit .env and set GROQ_API_KEY

docker compose up --build -d
```

Then open:
- **Dashboard**: http://localhost:5173
- **API docs**: http://localhost:8000/docs
- **Sandbox fault control**: http://localhost:8090/scenarios

### Trigger a real investigation

```bash
# Inject a fault into the sandbox app
curl -X POST http://localhost:8090/faults/db_connection_pool_exhaustion/inject \
  -H "Content-Type: application/json" -d '{"duration_seconds": 180}'
```

Then report a matching incident at http://localhost:5173 and watch Argus
investigate live.

## Testing

```bash
make test           # full backend + sandbox-app test suite
cd frontend && npm test   # frontend test suite
```

**89 automated tests** across unit, integration, and evaluation suites.

## Evaluation

```bash
make eval            # deterministic keyword-graded accuracy
make eval-judged      # adds LLM-as-judge semantic grading
```

Runs the real orchestrator against a golden dataset of ground-truthed
incidents with fixed evidence fixtures, producing accuracy, cost, and
duration metrics — not a demo, an actual measured result.

## Design notes

- **Why a skeptic agent**: early testing showed specialist agents
  converging on plausible-but-wrong conclusions because they share the
  orchestrator's initial hypothesis. The skeptic independently re-verifies
  evidence with the same tools before any report is trusted.
- **Why guardrails are non-optional**: step budgets, per-agent tool-call
  limits, and signature-based loop detection prevent the most common
  agentic AI failure mode — a runaway reasoning loop that never converges.
- **Provider-agnostic LLM client**: the agent layer speaks a fixed
  internal message format; the LLM client translates to whatever provider
  is configured. Currently running on Groq's free tier; swapping providers
  requires no changes to agent logic.

## License

MIT