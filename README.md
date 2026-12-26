# Agentic Workflow Desk

An agentic IT-helpdesk prototype combining **LangGraph**, **MCP**, **RAG with ChromaDB**, a local **Ollama** model, and a **pytest** evaluation suite.

> Status: bootstrap implementation. This repository is being built incrementally; validate dependencies and run the tests locally before treating it as production-ready.

## Architecture

```mermaid
flowchart TD
    U[User / CLI] --> R[LangGraph retrieve node]
    R --> V[(ChromaDB knowledge base)]
    R --> A[Ollama tool-calling agent]
    A -->|answer| E[Response]
    A -->|tool call| T[LangGraph ToolNode]
    T --> C[MCP client over stdio]
    C --> M[MCP FastMCP server]
    M --> D[(SQLite ticket database)]
    T --> A
```

## Features

- Policy and troubleshooting answers grounded in Markdown knowledge-base documents.
- Ticket creation, lookup, and per-user listing through MCP tools.
- SQLite persistence for tickets; generated database and vector index are local-only.
- Fast unit tests plus optional integration and LLM evaluation tests.
- A 20-query, source-labeled retrieval benchmark reporting Recall@k and MRR@k.
- GitHub Actions workflows for the fast suite and embedding-backed retrieval benchmark.

## Measured retrieval benchmark

On 26 December 2026, the ChromaDB retriever achieved **Recall@3 of 1.000 (20/20 queries)** and **MRR@3 of 1.000** on the repository's 20-query, source-labeled smoke benchmark. Every expected source appeared in the top three, and the first relevant source ranked first in all 20 cases. See the [GitHub Actions run](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/actions/runs/51919343422).

This is a small, synthetic benchmark curated from the project's own eight KB articles, not an independent production evaluation. See [docs/evaluation.md](docs/evaluation.md) for methodology and limitations.

## Requirements

- Python 3.11 or newer
- [Ollama](https://ollama.com/) running locally
- A tool-calling model, e.g. `llama3.1:8b` (or another model supported by your Ollama install)

## Quick start

### 1. Create an environment

Windows PowerShell:

```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

macOS / Linux:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 2. Configure Ollama

```bash
ollama pull llama3.1:8b
ollama serve
```

Copy `.env.example` to `.env` and adjust values if needed. Environment variables are optional; defaults are documented there.

### 3. Build the knowledge index

```bash
python -m src.ingest
```

The first run downloads the configured sentence-transformer model. The ChromaDB index is stored under `data/chroma/`.

### 4. Run the CLI

```bash
python -m src.main
```

Try:
- `How do I reset my password?`
- `Raise a high priority ticket for amit: VPN is not connecting`
- `What is the status of ticket 1?`

Type `exit` to stop.

## Tests and evaluation

Fast tests (no Ollama or embedding-model download required):

```bash
pytest -q
```

Optional integration tests (build the local Chroma index first):

```bash
pytest -m integration -q
```

Run the source-labeled retrieval benchmark after building the index:

```bash
python -m scripts.evaluate_retrieval --k 3
```

This reports Recall@3, MRR@3, and per-query source ranks over the 20-query benchmark in `benchmarks/retrieval_golden.json`.

Optional LLM evaluation tests (requires Ollama, the configured model, and an indexed KB):

```bash
pytest -m llm -q
```

The LLM tests are deliberately excluded from the default run because model output and tool selection can vary.

## Repository layout

```text
benchmarks/              Source-labeled retrieval benchmark queries
kb/                      Helpdesk policy and troubleshooting articles
scripts/                 Retrieval evaluation command
src/db.py                SQLite ticket persistence
src/ingest.py            Markdown chunking and ChromaDB indexing
src/retriever.py         Similarity search
src/mcp_server.py        MCP tools backed by SQLite
src/graph.py             LangGraph agent and MCP client
src/main.py              Interactive CLI
tests/                   Unit, retrieval, and optional agent evaluation tests
docs/                    Architecture and evaluation notes
.github/workflows/       CI and retrieval evaluation
```

## Safety and scope

This is a learning/demo project, not a production helpdesk. It uses synthetic policy examples and a local demo database. Do not put real employee data, credentials, secrets, or confidential company policies into the repository. Ticket mutations are demo actions; add authentication, authorization, audit logging, approval gates, and data-retention controls before any real deployment.

## License

MIT. See [LICENSE](LICENSE).
