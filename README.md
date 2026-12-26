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
- Ticket inputs are bounded and validated; ticket operations append local SQLite audit events.
- Model-free end-to-end tests cover source context, ticket creation and retrieval, and blocking a tool call prompted only by retrieved text.
- A local-only embedding-backed 20-query synthetic smoke benchmark remains available for quick checks; CI uses the real-ticket evaluation instead.
- A separate real-data evaluation downloads a pinned, attributed mirror of Mendeley Help Desk Tickets v3 and measures retrieval over a chronological holdout of historical cases.

## Prototype limits

- The action gate is defense in depth, not authentication. Ticket tools fail closed without `HELPDESK_USER`; the value must come from a trusted single-user launcher. Do not expose the stdio MCP server to multiple users without a real identity provider.
- Retrieved content and model output still require review; the gate does not prove full prompt-injection resistance.
- SQLite is suitable only for a local single-user process here. Audit rows are not tamper-evident and have no retention or monitoring controls.
- The benchmark is a small synthetic set derived from the same eight KB articles. It does not establish answer correctness or production retrieval quality.
- The real-data evaluation uses a curated subset of masked historical tickets and weak relevance labels from issue type and recorded resolution. It does not establish generated-answer correctness, groundedness, or broad production quality.
- The optional Ollama evaluation remains model-dependent and needs a reviewed baseline.
- The HTTP service includes bounded request bodies/concurrency, HTTPS-only production OIDC configuration, request timeouts, and dependency readiness probes. These controls do not replace a managed gateway, durable database, tamper-evident audit sink, backups, monitoring, or staging validation.
- Production launch remains blocked on deployment-specific controls and evidence listed in [production readiness](docs/production-readiness.md).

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
.venv\Scripts\Activate.ps1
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
python -m src.ingest
python -m src.main
```

Try:
- `How do I reset my password?`
- `Please raise a high priority ticket for amit: VPN is not connecting`
- `Check the status of ticket 1`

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

The local-only synthetic KB smoke benchmark needs the index:

```bash
python -m scripts.evaluate_retrieval --k 3
```

Run the real historical ticket evaluation with:

```bash
python -m scripts.evaluate_real_helpdesk --k 3 --output build/real-data-evaluation.json
```

This downloads two source CSVs on demand from a [pinned mirror commit](https://huggingface.co/datasets/tasksource/help-desk-tickets/commit/bedf7676d8611877f7c401462abe467a9c33bc67) of [Mohammad Abdellatif's Mendeley Help Desk Tickets v3](https://doi.org/10.17632/btm76zndnt.3), under CC BY 4.0. The real-data workflow keeps source files out of Git and uploads only aggregate metrics. It reports Recall@3 (fraction of matching historical cases returned), Hit@3 (whether any matching case appears), MRR@3, nearest-case priority/type/resolution accuracy, majority-label baselines, warm retrieval latency, and the rate of held-out cases with no matching historical outcome pair. These labels are retrieval proxies; they do not grade generated answers.

The [2026-12-26 recorded run](docs/real-data-results-2026-12-26.md) reports its exact split, scores, and limitations.

The optional real-model evaluation needs Ollama and the configured model:

```bash
pytest -m llm -q -rs
```

A first LLM run reports a candidate baseline in the skipped regression test. Review the model, environment, and results before creating `tests/baseline.json`; the test never writes a baseline automatically.

## Lock updates

`requirements.txt` and `requirements-eval.txt` are hash-checked Python 3.11 locks generated from `requirements.in` and `requirements-eval.in`. Update them with:

```bash
uv pip compile --generate-hashes --python-version 3.11 --universal --output-file requirements.txt requirements.in
uv pip compile --generate-hashes --python-version 3.11 --universal --torch-backend cpu --emit-index-url --output-file requirements-eval.txt requirements-eval.in
```

## Repository layout

```text
benchmarks/              Source-labeled retrieval benchmark queries
kb/                      Synthetic helpdesk policy and troubleshooting articles
scripts/                 Synthetic and real-data retrieval evaluation commands
src/                     SQLite persistence, ingestion, retrieval, MCP server, and graph
tests/                   Unit, model-free workflow, retrieval, and optional LLM tests
docs/                    Evaluation methods and limitations
.github/workflows/       Fast tests and real-data retrieval evaluation
```

## Safety and scope

This is an OIDC-protected service prototype, not production-ready. See [production-readiness gaps](docs/production-readiness.md). Mock-key tests do not prove provider integration. SQLite audit rows are not tamper-evident; graph caching is process-local; rate limiting is external. Do not expose it as a shared service until remaining controls are validated.

## License

MIT. See [LICENSE](LICENSE).

