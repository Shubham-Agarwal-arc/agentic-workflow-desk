# Agentic Workflow Desk

An educational IT-helpdesk prototype combining **LangGraph**, **MCP**, **RAG with ChromaDB**, a local **Ollama** model, and deterministic tests.

> Status: OIDC-protected service prototype. Authentication tests use mocked JWKS keys and no real identity provider or deployment has been validated. Do not expose this as a shared production service.

## Architecture

```mermaid
flowchart TD
    U[User / CLI] --> R[LangGraph retrieve node]
    R --> V[(ChromaDB knowledge base)]
    R --> A[Ollama tool-calling agent]
    A -->|answer| E[Response]
    A -->|explicit ticket action| G[User-intent gate]
    G --> T[LangGraph ToolNode]
    T --> C[MCP client over stdio]
    C --> M[MCP FastMCP server]
    M --> D[(SQLite tickets and audit events)]
    T --> A
```

## Implemented

- Policy and troubleshooting answers use retrieved Markdown knowledge-base passages.
- The HTTP route verifies an OIDC bearer JWT and an allowed group before binding the verified subject to ticket operations.
- The graph blocks unrequested ticket operations and overwrites model-supplied ticket owners with the authenticated subject. HTTP graphs disable in-memory conversation checkpointing and use a bounded per-subject graph cache.
- Ticket inputs are bounded and validated; SQLite remains the local default, with an optional Firestore ticket/audit backend for a Cloud Run pilot.
- Model-free end-to-end tests cover source context, ticket creation and retrieval, and blocking a tool call prompted only by retrieved text.
- CI runs the real-ticket retrieval evaluation; it does not grade generated answers or prove tool-selection reliability.

## Prototype limits

- The action gate is defense in depth, not authentication. Ticket tools fail closed without `HELPDESK_USER`; this value must come from a trusted single-user launcher.
- Retrieved content and model output still require review; the gate does not prove full prompt-injection resistance.
- SQLite is suitable only for a local single-user process here. Audit rows are not tamper-evident and have no retention or monitoring controls.
- Mock-key tests do not prove integration with a real identity provider.
- The HTTP service includes bounded request bodies/concurrency, HTTPS-only production OIDC configuration, request timeouts, and dependency readiness probes. These controls do not replace a managed gateway, durable database, tamper-evident audit sink, backups, monitoring, or staging validation.
- Production launch remains blocked on deployment-specific controls and evidence listed in [production readiness](docs/production-readiness.md).

## Hosting decision: Vercel + managed OIDC

The selected direction is **Vercel for the web frontend** and a **managed OIDC provider** for user authentication. This repository currently contains a Python ASGI service, MCP stdio subprocesses, ChromaDB, Ollama connectivity, and SQLite. It is not a stateless frontend and should not be moved wholesale into Vercel Functions: local files, long-lived MCP process/session assumptions, model inference, and SQLite persistence do not fit a serverless request lifecycle.

See [Vercel deployment architecture](docs/vercel-deployment.md) for the split deployment, token contract, data services, and rollout gates. No Vercel project is currently connected or deployed, and no identity provider tenant has been selected or validated.

## Zero-cost deployment direction

The selected budget-first direction is Vercel for a future frontend, Firebase Authentication with Google sign-in for managed identity, and Cloud Run for a small serverless API pilot. This is not yet deployable: the current service uses local SQLite, local ChromaDB, and Ollama. Read the [zero-cost deployment plan](docs/zero-cost-deployment.md) before enabling billing or deploying anything.

## HTTP service prototype

See [deployment instructions](docs/deployment.md). The Dockerfile is provider-neutral scaffolding. Configure OIDC, allowed groups/hosts, Ollama connectivity, and persistent `/app/data`. Run one worker and configure gateway-level rate limiting. No target deployment has been validated.

## Requirements

- Python 3.11 or newer
- [Ollama](https://ollama.com/) running locally
- A tool-calling model, e.g. `llama3.1:8b`

## Quick start

### 1. Create an environment

Windows PowerShell:

```powershell
py -3.11 -m venv .venv
.venv\\Scripts\\Activate.ps1
python -m pip install --require-hashes -r requirements.txt
```

macOS / Linux:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --require-hashes -r requirements.txt
```

### 2. Configure Ollama

```bash
ollama pull llama3.1:8b
ollama serve
```

Copy `.env.example` to `.env`. Set `HELPDESK_USER` only from a trusted single-user launcher; this setting is not an authentication mechanism for a shared service.

### 3. Build the knowledge index and run the CLI

```bash
python -m src.main

# Optional: force a rebuild of the local Chroma index
python -m src.ingest
```

Type `exit` to stop.

## Tests and evaluation

The default suite runs without Ollama or an embedding-model download:

```bash
pytest -q
```

The integration retrieval check needs a built Chroma index:

```bash
pytest -m integration -q
```

Run the local-only synthetic KB smoke benchmark with:

```bash
python -m scripts.evaluate_retrieval --k 3
```

Run the real historical ticket evaluation with:

```bash
python -m scripts.evaluate_real_helpdesk --k 3 --output build/real-data-evaluation.json
```

The real-data evaluation uses a pinned, attributed mirror of Mendeley Help Desk Tickets v3 under CC BY 4.0. It measures historical-case retrieval and metadata proxies, not generated-answer correctness or tool-selection reliability. See [evaluation methodology](docs/evaluation.md) and [recorded results](docs/real-data-results-2026-12-26.md).

## Lock updates

`requirements.txt` and `requirements-eval.txt` are hash-checked Python 3.11 locks generated from their corresponding `.in` files. Update them with:

```bash
uv pip compile --generate-hashes --python-version 3.11 --universal --output-file requirements.txt requirements.in
uv pip compile --generate-hashes --python-version 3.11 --universal --torch-backend cpu --emit-index-url --output-file requirements-eval.txt requirements-eval.in
```

## Repository layout

```text
benchmarks/              Source-labeled retrieval benchmark queries
kb/                      Synthetic helpdesk policy and troubleshooting articles
scripts/                 Synthetic and real-data retrieval evaluation commands
src/                     SQLite/Firestore persistence, ingestion, retrieval, model provider, MCP server, and graph
tests/                   Unit, model-free workflow, retrieval, and optional LLM tests
docs/                    Evaluation, deployment, and production-readiness documentation
.github/workflows/       Fast tests and real-data retrieval evaluation
```

## Safety and scope

This is not production-ready. See [production-readiness gaps](docs/production-readiness.md). Do not expose it as a shared service until the remaining controls are implemented and validated.

## License

MIT. See [LICENSE](LICENSE).
