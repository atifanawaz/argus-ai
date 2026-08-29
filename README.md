# Argus — Autonomous Multi-Agent Incident Response System

Argus is an autonomous multi-agent AI system for production incident investigation and root-cause analysis. It takes an incident from raw telemetry through evidence gathering, adversarial verification, and final synthesis to produce a cited, confidence-scored root-cause report.

Unlike a single-agent chatbot, Argus uses specialized agents, explicit orchestration, guardrails, persistent investigation state, fault injection, and a measurable evaluation harness.

## Why Argus?

Most agentic AI demos are a single LLM call wrapped in a chat interface. Argus focuses on the engineering required to make an agentic system reliable and auditable:

* **Multi-agent specialization** for logs, metrics, and traces
* **Finite-state orchestration** that controls investigation flow
* **Adversarial verification** through a dedicated skeptic agent
* **Guardrails** against runaway loops and excessive tool usage
* **Persistent investigation state** for an auditable trail
* **Fault-injectable sandbox** for reproducible incident scenarios
* **Evaluation harness** with ground-truthed incidents and measurable results
* **Live WebSocket streaming** for investigation progress

## Architecture

```mermaid
flowchart TB
    UI["React Operations Console<br/>TypeScript + Tailwind + WebSocket"]

    API["FastAPI Backend<br/>REST API + WebSocket"]

    ORCH["Orchestrator<br/>Finite-State Investigation Workflow"]

    LOG["Log Agent<br/>Log Analysis"]
    METRICS["Metrics Agent<br/>Metrics Analysis"]
    TRACE["Trace Agent<br/>Trace Analysis"]

    SKEPTIC["Skeptic Agent<br/>Adversarial Verification"]

    SYNTH["Synthesizer<br/>Root Cause Report"]

    LLM["Groq LLM<br/>openai/gpt-oss-20b"]

    DB[("PostgreSQL<br/>Investigation State")]
    REDIS[("Redis<br/>Runtime Support")]

    SANDBOX["Sandbox Application<br/>Fault Injection + Synthetic Telemetry"]

    UI <-->|REST + WebSocket| API

    API --> ORCH
    API <--> DB
    API <--> REDIS

    SANDBOX -->|Logs / Metrics / Traces| API

    ORCH --> LOG
    ORCH --> METRICS
    ORCH --> TRACE

    LOG --> SKEPTIC
    METRICS --> SKEPTIC
    TRACE --> SKEPTIC

    SKEPTIC --> SYNTH

    LOG --> LLM
    METRICS --> LLM
    TRACE --> LLM
    SKEPTIC --> LLM
    SYNTH --> LLM

    SYNTH -->|Cited + Confidence-Scored Report| API
```

**Investigation pipeline:** `Plan` → `Gather Evidence` → `Adversarial Verification` → `Synthesis` → `Grounded Root-Cause Report`.

The investigation is controlled by a finite-state machine with step budgets, per-agent tool-call limits, and loop detection. The skeptic verification stage must complete before the final report is produced.

## Tech Stack

**Backend:** FastAPI, PostgreSQL, SQLAlchemy, Alembic, Redis, WebSockets, Groq

**Frontend:** React, TypeScript, Tailwind CSS, Vite, Vitest

**Infrastructure:** Docker Compose, pytest, Vitest

## Project Structure

```text
argus/
├── backend/
│   ├── app/
│   │   ├── agents/          # Log, metrics, trace, skeptic, and synthesis agents
│   │   ├── eval/            # Evaluation harness and golden dataset
│   │   └── core/            # Core services and LLM client
│   └── tests/               # Unit, integration, and evaluation tests
│
├── sandbox-app/             # Fault-injectable telemetry application
├── frontend/                # React/TypeScript operations console
├── infra/                   # Infrastructure and observability configuration
├── docker-compose.yml
├── docker-compose.prod.yml
└── Makefile
```

## Running Locally

### Requirements

* Docker Desktop
* A Groq API key

Create your local environment file:

```bash
git clone https://github.com/atifanawaz/argus-ai.git
cd argus-ai
cp .env.example .env
```

Edit `.env` and set:

```text
GROQ_API_KEY=your_groq_api_key_here
```

Then start the system:

```bash
docker compose up --build -d
```

### Services

Once the containers are running:

* **Operations Dashboard:** http://localhost:5173
* **API Documentation:** http://localhost:8000/docs
* **Sandbox Fault Control:** http://localhost:8090/scenarios

## Trigger a Real Investigation

Argus includes a fault-injectable sandbox for reproducible incident testing.

Inject a database connection-pool exhaustion scenario:

```bash
curl -X POST http://localhost:8090/faults/db_connection_pool_exhaustion/inject \
  -H "Content-Type: application/json" \
  -d '{"duration_seconds":180}'
```

Then submit a matching incident through the operations dashboard and observe the investigation progress through the live WebSocket stream.

## Testing

Run the backend and sandbox test suite:

```bash
make test
```

Run the frontend tests:

```bash
cd frontend
npm test
```

The repository contains automated unit, integration, frontend, and evaluation tests.

## Evaluation

Argus includes a dedicated evaluation harness rather than relying only on manually demonstrated examples.

Run deterministic evaluation:

```bash
make eval
```

Run evaluation with LLM-as-judge semantic grading:

```bash
make eval-judged
```

The evaluation harness runs investigations against a golden dataset of ground-truthed incidents and measures investigation performance using fixed evidence fixtures.

## Design Decisions

### Skeptic Agent

Specialist agents can converge on plausible but incorrect conclusions when they share an initial hypothesis.

Argus therefore introduces an independent skeptic stage that re-examines the available evidence and actively attempts to falsify the working hypothesis before the final report is trusted.

### Guardrails

Agentic systems can fail through runaway loops, excessive tool usage, or repeated reasoning patterns.

Argus applies:

* Step budgets
* Per-agent tool-call limits
* Loop detection
* Explicit investigation states
* Controlled transitions between investigation stages

### Provider-Agnostic LLM Layer

The agent layer communicates through an internal message interface while the LLM client handles provider-specific communication.

This keeps agent logic decoupled from the underlying model provider and makes future provider changes easier.

## Engineering Focus

Argus is designed around several production-oriented principles:

**Reliability** — constrained agent execution instead of unrestricted autonomous loops.

**Observability** — logs, metrics, traces, investigation events, and persistent state.

**Reproducibility** — deterministic fault injection and fixed evaluation evidence.

**Auditability** — evidence-backed reasoning and persisted investigation history.

**Evaluation** — measurable performance rather than relying solely on a successful demo.

## License

MIT
