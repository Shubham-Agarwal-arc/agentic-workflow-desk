# Agentic Workflow Desk

An educational IT-helpdesk prototype combining **LangGraph**, **MCP**, **RAG with ChromaDB**, a local **Ollama** model, and deterministic tests.

> Status: working prototype. The model-free tests verify graph routing, source-context delivery, ticket persistence, and a tool-action gate. Real-model quality and production security are not established.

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
- Ticket creation, lookup, and per-user listing use MCP tools backed by SQLite.
- The graph records the user's original request and blocks ticket tool calls unless that request explicitly asks for the action.
- Ticket inputs are bounded and validated; ticket operations append local SQLite audit events.
- Model-free end-to-end tests cover source context, ticket creation and retrieval, and blocking a tool call prompted only by retrieved text.
- An embedding-backed 20-query retrieval smoke benchmark reports Recall@k and MRR@k.

## Prototype limits

- The action gate checks explicit intent in text. It does not authenticate users or authorize access to other users' tickets.
- Retrieved content and model output still require review; the gate does not prove full prompt-injection resistance.
- SQLite audit events use the username or ticket ID supplied to the tool, not a verified identity.
- The benchmark is a small synthetic set derived from the same eight KB articles. It does not establish answer correctness or production retrieval quality.
- The optional Ollama evaluation remains model-dependent and needs a reviewed baseline.
- This project has no production identity, approvals, retention controls, monitoring, or service-level guarantees.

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

Copy `.env.example` to `.env` and adjust values if needed.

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

The source-labeled retrieval benchmark needs the index:

```bash
python -m scripts.evaluate_retrieval --k 3
```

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
scripts/                 Retrieval evaluation command
src/                     SQLite persistence, ingestion, retrieval, MCP server, and graph
tests/                   Unit, model-free workflow, retrieval, and optional LLM tests
docs/                    Evaluation methods and limitations
.github/workflows/       Fast tests and retrieval evaluation
```

## Safety and scope

This is a learning/demo project, not a production helpdesk. Do not put real employee data, credentials, secrets, or confidential company policies into the repository. The tool-action gate is not a replacement for authentication or authorization. Add verified identity, per-user access controls, approval gates, audit retention, and operational monitoring before real deployment.

## License

MIT. See [LICENSE](LICENSE).
