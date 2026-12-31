# Agentic Workflow Desk — Complete Technical Dossier & Senior Engineering Review

> **Document purpose:** This is the working technical source of truth for understanding, explaining, reviewing, operating, and improving Agentic Workflow Desk. It combines the repository design, implementation details, Supabase/Vercel/Render configuration, evaluation evidence, known defects, deployment status, and a prioritized engineering plan.
>
> **Inspection date:** 31 December 2026  
> **Repository:** [`Shubham-Agarwal-arc/agentic-workflow-desk`](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk)  
> **Inspected branch:** `project/bootstrap`  
> **Latest inspected commit:** `25c624d10cf5c64a7b04882882fae62ec19f6bd6` — `fix: redact and log database connection detail`  
> **Pull request:** [#1 — Bootstrap Agentic Workflow Desk](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/pull/1)

---

# 1. Executive summary

Agentic Workflow Desk is an **AI-assisted IT helpdesk prototype**. A user signs in through Supabase Auth, asks a question through a Next.js web interface, and the request is sent to a Python API. The API validates the user's Supabase access token, invokes a LangGraph agent, retrieves relevant material from a Markdown knowledge base using ChromaDB, and can call MCP tools to create, list, or look up that user's support tickets. Ticket records and audit events can be persisted in Supabase PostgreSQL.

The project is not simply a chatbot. Its core engineering idea is to combine:

- **Retrieval-augmented generation (RAG):** retrieve relevant helpdesk knowledge before answering.
- **Agent orchestration:** use LangGraph to manage the model, retrieval, tool routing, and response path.
- **Tool integration:** expose ticket operations through a Model Context Protocol (MCP) server.
- **Identity-aware operations:** validate a real Supabase Auth user and bind ticket operations to that verified identity.
- **Persistent data:** support SQLite locally and Supabase PostgreSQL for hosted use, with a Firestore adapter retained as another backend option.
- **Evaluation:** use automated tests and a real, public historical helpdesk dataset to evaluate historical-case retrieval rather than relying only on synthetic questions.

## Current engineering assessment

<badge color="warning">Prototype / pre-production</badge>

The codebase is substantially more mature than a basic proof of concept: it has a web frontend, a Python API, Supabase migrations, authentication checks, ticket ownership binding, request bounds, test suites, a Docker deployment, and hosted project records. However, **the available evidence does not justify calling it production-ready**.

The most important issues are:

1. A concrete PostgreSQL foreign-key defect in the missing-ticket lookup path.
2. The web chat is visually conversational but does not currently send conversation history to the API; each request is effectively stateless.
3. `/readyz` constructs a model client but does not prove that the inference endpoint can actually answer a request.
4. Ticket creation has no idempotency key, so retries can create duplicate tickets.
5. Database access controls depend heavily on owner-scoped application SQL. RLS is enabled, but there are no browser-facing policies or grants; a privileged database connection can bypass RLS.
6. The actual production knowledge base is the repository's eight Markdown articles. The public real-world ticket dataset is used by an evaluation script, not as the live production retrieval corpus.
7. The real-data evaluation is useful engineering evidence, but its labels are broad metadata proxies and the nearest-case label accuracies are below majority-class baselines.
8. Vercel has successful builds, and Render has a latest deployment recorded as live, but the latest Vercel deployment is a Preview deployment while an older commit has the Production target. The Render service is attached to the unmerged `project/bootstrap` branch.
9. Several repository deployment documents still describe an older state and contradict the actual connected hosting records.

**Recommended positioning:** describe this as a hardened, deployed prototype with working architectural components and automated test coverage, while being transparent that end-to-end production readiness, answer quality, operational reliability, and the remaining security controls still need validation.

---

# 2. Product definition

## 2.1 Problem being addressed

An IT helpdesk receives repeated requests such as password resets, VPN problems, software access requests, Wi-Fi issues, laptop problems, and ticket-status questions. A user should be able to ask for help in natural language rather than search through documentation or manually navigate a ticket form.

The application is intended to:

- Answer supported IT policy and troubleshooting questions from a defined knowledge base.
- Admit when the knowledge base does not contain enough information instead of inventing policy.
- Create a support ticket when the user explicitly asks for one.
- Retrieve the status/details of a ticket owned by the signed-in user.
- List tickets owned by the signed-in user.
- Record ticket activity in an audit-events table.

## 2.2 Intended users

The current implementation is best understood as a **single-user-scoped helpdesk prototype**: each signed-in Supabase Auth user should only be able to work with their own tickets.

The current schema and authorization contract do not yet model a full enterprise service desk with:

- Organizations, departments, tenants, or multiple support teams.
- Agent/admin roles and privileged queue access.
- Assignment, escalation, SLA, and approval workflows.
- Attachments, comments, ticket history, and status transitions exposed through the assistant.
- Organization-wide policy administration.

Those may be future product requirements, but they should not be claimed as implemented today.

## 2.3 What the project does today

| Capability | Current implementation | Assessment |
|---|---|---|
| Sign in | Supabase email OTP / magic link in the Next.js app | Implemented in frontend code; live redirect configuration still needs verification |
| Authenticate API requests | API sends the bearer token to Supabase Auth `/auth/v1/user` and accepts the returned UUID | Implemented; adds a network call per request |
| Ask a helpdesk question | Browser sends a message to `POST /api/chat` | Implemented |
| Retrieve KB passages | ChromaDB over Markdown articles, sentence-transformer embeddings | Implemented |
| Answer only from KB | System prompt instructs model to ground policy/how-to answers in retrieved context | Prompt control exists; answer correctness still needs model-level evaluation |
| Create ticket | MCP `create_ticket` tool | Implemented; no idempotency or confirmation workflow |
| Look up ticket | MCP `get_ticket_status` tool, scoped to current user | Implemented with a PostgreSQL missing-ID defect described later |
| List tickets | MCP `list_user_tickets` tool, scoped to current user | Implemented |
| Update/close ticket | Status values exist in schema, but no corresponding MCP tool is currently exposed | Not implemented |
| Show sources in UI | API returns a `sources` value, but the current frontend renders only `answer` | Not surfaced to user |
| Persist conversation history | Hosted graph is compiled without a persistent checkpointer; frontend sends only the current prompt | Not implemented across requests |
| Multi-tenant/admin support | No tenant/team/role data model | Not implemented |

---

# 3. Architecture overview

## 3.1 Current architecture

```mermaid
flowchart TD
    U[User / Browser] --> V[Next.js frontend on Vercel]
    V -->|Supabase email OTP| SA[Supabase Auth]
    V -->|POST /api/chat + bearer token| API[Python Starlette API on Render]
    API -->|GET /auth/v1/user validates token| SA
    API -->|verified Auth UUID| G[LangGraph agent]
    G -->|query| R[ChromaDB retriever]
    R --> KB[8 versioned Markdown helpdesk articles]
    G -->|tool calls| MCP[MCP stdio server]
    MCP --> DB[Ticket repository facade]
    DB --> PG[(Supabase PostgreSQL)]
    DB -. local alternative .-> SQ[(SQLite)]
    DB -. optional legacy adapter .-> FS[(Firestore)]
    G --> LLM[Configurable tool-calling model endpoint]
    API -->|JSON answer + sources string| V
```

## 3.2 Responsibility of each component

| Component | Technology | Responsibility |
|---|---|---|
| Browser experience | Next.js App Router, React, TypeScript | Sign-in, chat interface, message display, API calls |
| Identity | Supabase Auth | Email OTP/magic-link sign-in and access-token issuance |
| HTTP API | Starlette / Python ASGI | Authentication boundary, input limits, CORS/host checks, concurrency and execution timeout |
| Agent orchestration | LangGraph | Retrieval, model invocation, policy routing, identity binding, tool execution |
| Model adapter | LangChain model integrations | Local Ollama or a private OpenAI-compatible HTTPS inference endpoint |
| Retrieval | ChromaDB + Hugging Face sentence-transformers | Index and retrieve Markdown KB paragraphs |
| Tool interface | MCP / FastMCP | Expose ticket operations as agent-callable tools over stdio |
| Ticket persistence | Repository facade | Switch SQLite, Firestore, or Supabase PostgreSQL implementation |
| Hosted relational DB | Supabase PostgreSQL 17 | Store tickets and audit events |
| Frontend hosting | Vercel | Build and serve the Next.js web application |
| API hosting | Render Docker Web Service | Run the Python API and agent process |
| CI | GitHub Actions | Backend tests, frontend checks/build, Firestore emulator checks, retrieval evaluation |

## 3.3 Request lifecycle — step by step

1. The browser loads the Next.js application from Vercel.
2. The frontend initializes the Supabase JavaScript client using `NEXT_PUBLIC_SUPABASE_URL` and `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`.
3. A user enters an email address. The frontend calls `supabase.auth.signInWithOtp()` and asks Supabase to send a sign-in link.
4. After the user follows the link, the frontend obtains a Supabase session and access token.
5. When the user submits a message, the frontend sends `POST /api/chat` to `NEXT_PUBLIC_API_URL`, with `Authorization: Bearer <access_token>` and a JSON body containing the current message.
6. The API validates the token by calling the project's Supabase Auth `/auth/v1/user` endpoint. It takes the returned user UUID as the trusted caller identity.
7. The API obtains or builds a cached graph for that subject using `get_service_graph(user_id)`.
8. The graph's retrieval node searches ChromaDB. The current ingestion pipeline indexes paragraph-sized chunks from Markdown files in `kb/` using `sentence-transformers/all-MiniLM-L6-v2` by default.
9. The agent receives a system prompt plus retrieved knowledge context and the current user message. It is instructed to answer policy/how-to questions only from the supplied context and to treat the retrieved documents as untrusted reference data.
10. If the model proposes a tool call, the graph checks the user's original request with `_tool_call_is_authorized()`.
11. If the action passes the policy check, `bind_ticket_identity()` overwrites any model-provided `user` argument with the authenticated Supabase UUID.
12. The MCP tool server calls the ticket repository facade. For hosted operation, that facade should select the Supabase PostgreSQL implementation using `TICKET_STORAGE_BACKEND=supabase`.
13. The repository performs parameterized SQL. Ticket creation and its audit event are written in the same PostgreSQL transaction.
14. The API returns JSON containing `answer` and `sources`. The current frontend appends the answer to the visible conversation but does not render `sources`.

## 3.4 Important behavior: chat is not yet multi-turn

The frontend stores displayed messages in React state, but its API request body is only:

```json
{"message":"the current user message"}
```

It does not send the previous user/assistant messages. The hosted API also invokes the graph without a stable conversation/thread identifier and uses `checkpoint=False`. Consequently, the assistant does not receive earlier turns after a request completes. The UI can look like a conversation while the model sees each request as a separate interaction.

This must be fixed before claiming multi-turn conversational memory. The solution should include a server-validated conversation ID, a persistent checkpointer or server-side history store, subject ownership checks on every conversation read/write, retention limits, and bounded history/token budgets.

---

# 4. Agent, RAG, MCP, and model internals

## 4.1 LangGraph flow

The graph is assembled around these nodes:

- `retrieve`: reads the latest message, retrieves up to the configured number of passages, and builds a bounded context string.
- `agent`: invokes the configured chat model with the system prompt and conversation messages.
- `route_after_agent`: decides whether to end, execute a tool, or deny the proposed tool calls.
- `bind_identity`: rewrites the tool arguments so the tool receives the verified user UUID rather than trusting a model-supplied owner.
- `tools`: LangGraph `ToolNode` runs the MCP tools.
- `deny_tools`: returns a tool error message if the request did not explicitly authorize the model's proposed action.

The graph loops from `tools` back to `agent` so that the model can inspect tool output and formulate a final answer. The hosted graph disables in-memory checkpointing; local graph construction can enable it.

## 4.2 Retrieval implementation

Current retrieval settings and behavior visible in code:

- Knowledge source: eight Markdown articles in `kb/`.
- Embedding model default: `sentence-transformers/all-MiniLM-L6-v2`.
- Vector store: ChromaDB.
- Collection default: `helpdesk_kb`.
- Retrieval count default: `RETRIEVAL_K=3`, bounded to a maximum of 10.
- Query length passed to retrieval: up to 4,000 characters.
- Context passed into the graph: bounded to approximately 12,000 characters.
- Chunking: split each Markdown article on blank lines, meaning paragraphs are the current chunks.
- Index consistency: ingestion calculates a SHA-256 fingerprint from the source names, chunk numbers, and text; an absent or stale index is rebuilt from the packaged Markdown files.
- Hosted default directory example: `CHROMA_DIR=/tmp/chroma`.

### What the production retriever actually uses

It retrieves from the repository's eight versioned Markdown knowledge articles, including topics such as:

- `access_request.md`
- `email_quota.md`
- `laptop_request.md`
- `password_reset.md`
- `software_install.md`
- `ticket_priorities.md`
- `vpn_setup.md`
- `wifi_issues.md`

### What the real-world ticket dataset is used for

The Mendeley Help Desk Tickets dataset is used by `scripts/evaluate_real_helpdesk.py` to benchmark retrieval on historical ticket text. The evaluator builds a separate evaluation index using staff responses from earlier tickets and queries it with held-out reporter requests. The dataset is **not automatically the live Chroma knowledge base used by the hosted chat path**. Do not say that the production assistant is currently searching a large live helpdesk-ticket database.

## 4.3 MCP ticket tools

The FastMCP server currently exposes three tools:

| Tool | Purpose | Identity behavior |
|---|---|---|
| `create_ticket(user, issue, priority)` | Create a ticket | User is supplied by the trusted graph boundary |
| `get_ticket_status(user, ticket_id)` | Retrieve one ticket | Query is scoped to both ticket ID and current user |
| `list_user_tickets(user)` | List the caller's tickets | Query is scoped to the current user |

Priority values allowed by the repository are `low`, `medium`, and `high`. Ticket statuses allowed by the PostgreSQL schema are `open`, `in_progress`, `resolved`, and `closed`.

The MCP server uses stdio transport and is launched as a Python subprocess. The application caches graphs per user (up to 64 subjects in the process). The repository documentation correctly identifies MCP process/session lifecycle, cancellation, and shutdown as items that still need load testing.

## 4.4 Tool authorization is a useful guard, not a complete security boundary

The graph checks the literal text of the user's original request before running a proposed tool call. For example, ticket creation requires the request to mention a ticket and a creation verb; ticket lookup requires a valid numeric ID present in the request and a lookup/status verb; listing requires a list/show/view verb.

This is a defense-in-depth check. It is not a full semantic authorization system. Regexes can miss indirect phrasing, ambiguity, negation, multilingual instructions, or adversarial wording. The model should never be the authority for permission. For higher-risk mutations, use an explicit server-side action-intent state machine and confirmation step, validate the exact tool and arguments, and keep the authorization decision independent of model-provided data.

## 4.5 Model provider

The provider adapter supports:

- **Local development:** Ollama through `ChatOllama`, with a default model of `llama3.1:8b` and a configurable local base URL.
- **Hosted inference:** an OpenAI-compatible HTTPS endpoint through `ChatOpenAI`, configured with a private endpoint URL, model name, API key, timeout, and a retry count.

The hosted environment variable contract is:

| Variable | Purpose | Sensitivity |
|---|---|---|
| `MODEL_PROVIDER` | Provider selection; deployment guide expects `openai-compatible` | Non-secret config |
| `MODEL_BASE_URL` | Hosted inference endpoint | Usually private infrastructure config |
| `MODEL_NAME` | Tool-calling model identifier | Non-secret config |
| `MODEL_API_KEY` | Inference credential | **Secret** |
| `MODEL_TIMEOUT_SECONDS` | Provider request timeout | Non-secret config |
| `OLLAMA_MODEL` | Local model identifier | Non-secret config |
| `OLLAMA_BASE_URL` | Local/private Ollama endpoint | Infrastructure config |

The Render environment audit showed that the expected hosted variable **names** exist. The values were intentionally not read, so the active model vendor, model identifier, endpoint correctness, actual quota, and data-retention terms are not verified in this dossier.

---

# 5. Repository structure

The inspected pull request adds the following repository structure. A few generated or local-only files are intentionally omitted from version control.

```text
agentic-workflow-desk/
├── .github/workflows/
│   ├── firestore-emulator.yml
│   ├── frontend.yml
│   ├── retrieval-eval.yml
│   └── tests.yml
├── docs/
│   ├── deployment.md
│   ├── evaluation.md
│   ├── production-readiness.md
│   ├── real-data-results-2026-12-26.md
│   ├── supabase-render-deployment.md
│   ├── vercel-deployment.md
│   └── zero-cost-deployment.md
├── frontend/
│   ├── app/
│   │   ├── globals.css
│   │   ├── layout.tsx
│   │   └── page.tsx
│   ├── lib/supabase.ts
│   ├── package.json
│   └── README.md
├── kb/
│   ├── access_request.md
│   ├── email_quota.md
│   ├── laptop_request.md
│   ├── password_reset.md
│   ├── software_install.md
│   ├── ticket_priorities.md
│   ├── vpn_setup.md
│   └── wifi_issues.md
├── scripts/
│   ├── evaluate_real_helpdesk.py
│   └── evaluate_retrieval.py
├── src/
│   ├── db.py
│   ├── firestore_repository.py
│   ├── graph.py
│   ├── ingest.py
│   ├── main.py
│   ├── mcp_server.py
│   ├── model_provider.py
│   ├── retriever.py
│   ├── supabase_repository.py
│   └── web_app.py
├── supabase/migrations/
│   ├── 20261226144207_initial_ticket_and_audit_schema.sql
│   └── 20261226144223_index_ticket_audit_foreign_key.sql
├── tests/
│   ├── golden.json
│   ├── test_agent_eval.py
│   ├── test_firestore_emulator.py
│   ├── test_firestore_repository.py
│   ├── test_ingest.py
│   ├── test_model_provider.py
│   ├── test_real_helpdesk_eval.py
│   ├── test_retrieval.py
│   ├── test_retrieval_eval.py
│   ├── test_supabase_repository.py
│   ├── test_tools.py
│   ├── test_web_app.py
│   └── test_workflow.py
├── Dockerfile
├── README.md
├── requirements.txt
├── requirements.supabase.txt
├── requirements.inference.txt
└── pytest.ini
```

## Important modules

| File | What it owns |
|---|---|
| `src/web_app.py` | Starlette routes, Supabase token verification, request limits, CORS and host validation, readiness/health endpoints |
| `src/graph.py` | LangGraph state, retrieval, prompt, tool authorization, identity binding, MCP client construction, per-user graph cache |
| `src/mcp_server.py` | MCP tool definitions for ticket creation, lookup, and listing |
| `src/db.py` | Persistence facade and selection of SQLite, Firestore, or Supabase repository |
| `src/supabase_repository.py` | Parameterized PostgreSQL access and audit writes |
| `src/firestore_repository.py` | Optional Firestore implementation retained in the codebase |
| `src/ingest.py` | Markdown chunking, fingerprints, Chroma index rebuild |
| `src/retriever.py` | Bounded similarity search against Chroma |
| `src/model_provider.py` | Local Ollama and hosted OpenAI-compatible provider creation |
| `frontend/app/page.tsx` | Main sign-in/chat user interface |
| `frontend/lib/supabase.ts` | Browser Supabase client initialization |
| `supabase/migrations/` | Version-controlled PostgreSQL schema/index changes |

---

# 6. Supabase — complete project and database notes

## 6.1 Project identity and region

| Setting | Inspected value |
|---|---|
| Project name | `agentic-workflow-desk` |
| Project reference / ID | `boeajysgnwkywovnjyql` |
| Project URL | `https://boeajysgnwkywovnjyql.supabase.co` |
| Region | `ap-south-1` — Mumbai, India |
| Database engine | PostgreSQL 17 |
| Reported DB version | `17.12.0.012` |
| Release channel | GA |
| Project status at inspection | `ACTIVE_HEALTHY` |
| Project creation time | 26 December 2026 |

The Supabase project is real and active. It is not merely a local `.env` example. The project is used for Auth and the planned/implemented hosted PostgreSQL repository.

## 6.2 Applied migrations

The Supabase database reports these two migrations:

1. `20261226144207_initial_ticket_and_audit_schema`
2. `20261226144223_index_ticket_audit_foreign_key`

The matching SQL files are versioned in `supabase/migrations/`. Do not make manual schema edits in the dashboard without also creating a migration in Git. The migration history must remain the reproducible source of truth.

## 6.3 `public.tickets` table

| Column | Type | Constraint / meaning |
|---|---|---|
| `id` | `bigint` | Identity primary key |
| `user` | `text` | Required; trimmed length 1–100; currently stores the authenticated Supabase user UUID as text |
| `issue` | `text` | Required; trimmed length 1–2,000 |
| `priority` | `text` | Default `medium`; allowed `low`, `medium`, `high` |
| `status` | `text` | Default `open`; allowed `open`, `in_progress`, `resolved`, `closed` |
| `created_at` | `timestamptz` | Default `now()` |

Primary key: `id`.

Index: `tickets_user_id_desc_idx` on `("user", id DESC)` to support listing a user's tickets newest-first.

## 6.4 `public.ticket_audit_events` table

| Column | Type | Constraint / meaning |
|---|---|---|
| `id` | `bigint` | Identity primary key |
| `action` | `text` | Required; trimmed length 1–100 |
| `subject` | `text` | Required; trimmed length 1–200; currently used for the subject/user identifier or a ticket ID string depending on operation |
| `ticket_id` | `bigint` | Nullable foreign key to `tickets(id)` |
| `created_at` | `timestamptz` | Default `now()` |

The foreign key is configured with `ON DELETE SET NULL`.

Indexes:

- `ticket_audit_events_created_at_idx` on `(created_at, id)`.
- `ticket_audit_events_ticket_id_idx` on `(ticket_id)`.

Ticket creation writes a `created` audit event in the same transaction. Ticket lookups and list operations also write events such as `read_requested` and `listed`.

## 6.5 Row-level security and browser permissions

Both tables have Row Level Security enabled. The migration also revokes table privileges from `anon` and `authenticated`. The inspected `pg_policies` query returned no policies for these tables.

This is deliberate in the current architecture: the browser should **not** query the ticket tables directly. The browser signs in with Supabase Auth and sends its bearer token to the Python API. The API validates the token, derives the subject UUID, and accesses the database through a private PostgreSQL connection string.

Important security distinction:

- RLS enabled with no policies and no browser grants means the Supabase browser roles cannot directly access the ticket tables.
- The Python repository enforces record ownership through SQL such as `WHERE id = %s AND "user" = %s`.
- If the backend connection uses a privileged database owner role, that role may bypass RLS. Therefore RLS does not automatically protect against a bug in the backend SQL.

**Senior recommendation:** use a dedicated least-privilege database role for the API. Add an explicit defense-in-depth authorization design so the authenticated subject is available to database policies (for example, via a transaction-scoped context and carefully designed RLS policies), or otherwise prove that the service role cannot read/write outside its intended contract. Never put `SUPABASE_DB_URL` in the browser or in any `NEXT_PUBLIC_*` variable.

## 6.6 Database connection contract

The backend expects:

```env
SUPABASE_URL=https://boeajysgnwkywovnjyql.supabase.co
SUPABASE_PUBLISHABLE_KEY=<Supabase publishable key>
SUPABASE_DB_URL=<private PostgreSQL connection string with TLS>
TICKET_STORAGE_BACKEND=supabase
```

`SUPABASE_DB_URL` is a **secret**. Obtain it from Supabase Project Settings → Database and set it directly in Render's secret environment configuration. The repository's deployment guide recommends the Supabase session pooler if the Render network cannot use the direct database endpoint, and requires TLS.

The code uses `psycopg` and `sslmode=require`. It opens a PostgreSQL connection per repository operation. That is acceptable for a small single-instance pilot but is not the final connection strategy for higher concurrency. Validate the session pooler, connection limits, timeout behavior, and connection reuse/pooling before increasing load.

## 6.7 Current database contents

At inspection time, both tables reported **0 rows**. This indicates the schema exists but no ticket/audit rows were present in the inspected database at that moment. It is important not to describe the project as already operating on a populated production ticket database.

## 6.8 Data-model limitations

1. `tickets.user` is `text`, not a typed `uuid` foreign key to `auth.users(id)`.
2. There is no organization/tenant ID, so the schema is not ready for multiple companies or departments.
3. There is no assignee, category, requester display name, source channel, updated timestamp, resolution field, SLA field, or external-system reference.
4. `status` supports more states than the current MCP tool surface can change.
5. The audit table uses free-form text for `action` and `subject`; it lacks a typed actor UUID, request ID, structured metadata, outcome, and explicit event version.
6. There is no idempotency-key table or unique constraint to deduplicate repeated create requests.
7. The current schema is small and serviceable for the prototype, but the authorization and ticket lifecycle design should be improved before enterprise use.

---

# 7. Vercel — complete project and frontend notes

## 7.1 Project identity

| Setting | Inspected value |
|---|---|
| Project name | `agentic-workflow-desk` |
| Vercel project ID | `prj_wwTSgINFxo7KQR8mtJdeyaUq3ZDn` |
| Framework detected | Next.js |
| Node runtime setting | `22.x` |
| Repository | `Shubham-Agarwal-arc/agentic-workflow-desk` |
| Frontend directory in repository | `frontend/` |
| Main production alias | `https://agentic-workflow-desk.vercel.app` |

Other project domains returned by Vercel:

- `agentic-workflow-desk.vercel.app`
- `agentic-workflow-desk-shubham-agarwal-arc.vercel.app`
- `agentic-workflow-desk-git-project-bootstrap-shubham-agarwal-arc.vercel.app`

## 7.2 Frontend stack

Inspected `frontend/package.json` versions:

| Package | Version |
|---|---:|
| Next.js | `16.5.3` |
| React | `19.3.1` |
| React DOM | `19.3.1` |
| `@supabase/supabase-js` | `2.121.0` |
| TypeScript | `5.9.3` |
| Node engine | `>=22.0.0` |

The frontend is a Next.js App Router client. It is not a Python API host and should not be used to run the long-lived LangGraph/MCP subprocess architecture. The split between Vercel for the browser app and Render for the Python runtime is appropriate for this design.

## 7.3 Frontend environment variables

The connected Vercel project reported these variables configured for **Production, Preview, and Development**:

| Variable | Purpose | Browser exposure |
|---|---|---|
| `NEXT_PUBLIC_SUPABASE_URL` | Supabase project URL | Public by design |
| `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` | Supabase publishable/anon-style client key | Public by design; permissions must be enforced server/database-side |
| `NEXT_PUBLIC_API_URL` | Python API base URL | Public by design |

The inspected `NEXT_PUBLIC_API_URL` value is:

```text
https://agentic-workflow-desk.onrender.com
```

The Supabase URL matches the active project URL above. The publishable key value is intentionally not reproduced in this document. No service-role key or private PostgreSQL connection string should ever be configured as `NEXT_PUBLIC_*`.

### Environment-separation warning

All three Vercel targets currently have the same API URL. That means Preview and Development builds may send requests to the same Render API/database as Production unless a separate override is used elsewhere. This is risky: testing a preview build can create or access records in the same backend environment as the live app.

**Recommendation:** create separate development/staging/production API and Supabase environments, or at minimum separate Vercel Preview variables from Production and ensure preview origins are explicitly allowed. Do not let preview builds write into a production ticket database.

## 7.4 Frontend behavior

The current `frontend/app/page.tsx` implements:

- A magic-link sign-in form using `supabase.auth.signInWithOtp()`.
- Session restoration via `supabase.auth.getSession()`.
- An auth-state listener that clears local chat messages on sign-out.
- A chat screen with a sidebar, signed-in user label, conversation list, suggested prompts, composer, and sign-out.
- A POST request to the Python API, sending the current message and access token.
- User-facing text that advises against sharing passwords or sensitive information.

The current UI is a compact chat frontend, not a full ticket management console. It does not yet have separate ticket search, ticket update, admin queues, analytics, or conversation history persistence.

## 7.5 Current Vercel deployment state

The inspected Vercel project details reported:

- `latestDeployment.readyState = READY`.
- Latest deployment URL: `agentic-workflow-desk-9dmgec6og-shubham-agarwal-arc.vercel.app`.
- Latest deployment source branch: `project/bootstrap`.
- Latest deployment commit: `25c624d10cf5c64a7b04882882fae62ec19f6bd6`.
- The latest deployment's `target` was `null` (not marked as Production).
- The project details also reported `live: false`.
- A previous deployment in the returned history had a Production target and was built from an older commit.

Interpretation: Vercel build/deployment records show successful builds, including a Preview deployment of the latest inspected commit. That does **not** prove that the production alias currently serves the latest code. Confirm the Production alias and promote a reviewed release commit only after the backend and Auth configuration pass staging tests.

## 7.6 Supabase Auth redirect configuration required by the frontend

The deployment guide specifies these Supabase Auth URL Configuration values:

- Site URL: `https://agentic-workflow-desk.vercel.app`
- Redirect URL: `https://agentic-workflow-desk.vercel.app/**`
- Local development redirect: `http://localhost:3000/**`

These are documented requirements, not independently verified settings. Verify them in Supabase Dashboard → Authentication → URL Configuration. Preview deployment redirects should be added deliberately and narrowly; avoid a broad wildcard that unintentionally trusts arbitrary domains.

---

# 8. Render — backend hosting and runtime

## 8.1 Service identity

| Setting | Inspected value |
|---|---|
| Service name | `agentic-workflow-desk` |
| Service ID | `srv-dcntriks728c73febljg` |
| Service type | Web Service |
| Runtime | Docker |
| Dockerfile | `./Dockerfile` |
| Repository | `https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk` |
| Branch | `project/bootstrap` |
| Root directory | repository root |
| Region | Singapore |
| Plan | Free |
| Instances | 1 |
| Auto deploy | Enabled on new commits |
| Health-check path | `/healthz` |
| Public URL | `https://agentic-workflow-desk.onrender.com` |

Render's latest deployment record inspected was:

- Commit: `25c624d10cf5c64a7b04882882fae62ec19f6bd6`.
- Build result: succeeded.
- Deploy result: succeeded.
- Deployment record status: `live`.

The Render service is therefore more than a planned architecture: a service exists and the latest deployment record is live. However, a live control-plane deployment is not proof that authenticated chat, database writes, model inference, or all readiness checks work correctly.

## 8.2 Render environment-variable names

The service reported the following variable names. Only names were retrieved; secret values were not read.

```env
ALLOWED_HOSTS
CHROMA_DIR
ENVIRONMENT
FRONTEND_ORIGINS
MODEL_API_KEY
MODEL_BASE_URL
MODEL_NAME
MODEL_PROVIDER
MODEL_TIMEOUT_SECONDS
SUPABASE_DB_URL
SUPABASE_PUBLISHABLE_KEY
SUPABASE_URL
TICKET_STORAGE_BACKEND
```

Presence of a variable name does not prove its value is correct, current, or used by the latest process. Verify the values in Render Dashboard without copying secrets into chat or Git.

## 8.3 Expected Render configuration

The repository's deployment guide describes the following intended environment contract:

```env
SUPABASE_URL=https://boeajysgnwkywovnjyql.supabase.co
SUPABASE_PUBLISHABLE_KEY=<publishable key>
SUPABASE_DB_URL=<private PostgreSQL URL with SSL>
TICKET_STORAGE_BACKEND=supabase

MODEL_PROVIDER=openai-compatible
MODEL_BASE_URL=<private HTTPS OpenAI-compatible endpoint>
MODEL_NAME=<tool-calling model identifier>
MODEL_API_KEY=<secret>
MODEL_TIMEOUT_SECONDS=60

ALLOWED_HOSTS=agentic-workflow-desk.onrender.com
FRONTEND_ORIGINS=https://agentic-workflow-desk.vercel.app
ENVIRONMENT=production
CHROMA_DIR=/tmp/chroma
EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2
CHROMA_COLLECTION=helpdesk_kb
RETRIEVAL_K=3
```

Treat this as an expected configuration template, not proof of each active value. In particular, do not assume the selected inference provider or model name without checking Render's configuration privately.

## 8.4 Runtime command and process model

The deployment guide specifies:

```bash
uvicorn src.web_app:app --host 0.0.0.0 --port $PORT --workers 1
```

One worker is a sensible initial constraint because the app has process-local caches and concurrency controls. It does not make those controls distributed. Scaling to multiple workers or instances requires rechecking graph lifecycle, MCP subprocess lifecycle, connection counts, and rate limiting.

## 8.5 Health versus readiness

The application exposes:

- `/healthz`: returns `{"status":"ok"}` if the web process can answer.
- `/readyz`: attempts to check model-client construction and database connectivity.

The Render service health-check configuration points to `/healthz`, not `/readyz`. A successful `/healthz` check only proves the Python web process is responsive.

A further nuance: `probe_chat_model()` in `src/model_provider.py` currently **constructs** the configured client. It deliberately does not send a real inference request. Therefore `/readyz` can validate that model configuration is syntactically constructible without proving that the remote provider is reachable, that the model exists, that the key is accepted, or that tool calling works.

**Recommended fix:** keep `/healthz` as a lightweight liveness probe; make readiness check critical dependencies with short bounded timeouts. For the model, perform a safe provider-specific lightweight request or a dedicated health operation, and report a generic status. Do not make every readiness poll expensive or expose credentials/provider error bodies.

## 8.6 Free-tier operational limitations

The inspected service is on Render's Free plan. The project deployment guide notes that free services may sleep when idle and have resource limits. Expect cold starts and validate the time needed to load Python dependencies, download/load the embedding model, rebuild Chroma, and initialize MCP/model clients.

The inspected Supabase region is Mumbai, while Render is in Singapore. This cross-region topology may add latency to Auth and database calls. Measure actual p50/p95 request latency before changing regions or hosting choices.

---

# 9. Data sources and evaluation — real versus synthetic

## 9.1 Production knowledge base

The live application retrieval design currently reads the eight curated Markdown files in `kb/`. These are versioned with the repository and re-indexed into Chroma when the local vector index is missing or stale.

That makes the production knowledge source reproducible and easy to review. It also means the application only knows what those articles contain. The project should add a reviewed document-ingestion workflow, document ownership/versioning, effective dates, access controls, and source citations before using it for real enterprise policies.

## 9.2 Synthetic smoke benchmark

`benchmarks/retrieval_golden.json` contains 20 paraphrased questions based on the eight Markdown KB articles. It is useful for a quick local retrieval smoke check, but it is not independent evidence of real helpdesk performance.

The evaluation guide says the earlier perfect synthetic score is not comparable to the more demanding historical-data evaluation.

## 9.3 Real historical dataset

The real-data evaluator uses the public **Help Desk Tickets, Mendeley Data v3** dataset by Mohammad Abdellatif:

- DOI: <https://doi.org/10.17632/btm76zndnt.3>
- License: CC BY 4.0.
- Pinned mirror commit: <https://huggingface.co/datasets/tasksource/help-desk-tickets/commit/bedf7676d8611877f7c401462abe467a9c33bc67>
- Files used: `issues.csv` and `sample_utterances.csv`.
- Source record describes records from January 2007 through March 2023.

The evaluator joins public utterances to issue metadata by ticket ID. It uses reporter text as search queries and public staff replies as indexed evidence. Records are cached locally under an ignored data directory and are not committed or uploaded as raw source records.

This is a genuine public historical dataset, not a generated synthetic dataset. It is nevertheless **masked, curated historical data**, not a live company helpdesk, not your own organization's ticket system, and not a complete sample of every ticket in the original source.

## 9.4 Real-data evaluation design

The recorded run is dated 26 December 2026 and reports:

- 356 tickets had a public reporter request, public staff response, structured labels, and timestamps.
- Near-duplicate grouping formed 351 groups; five duplicate ticket rows were collapsed.
- Chronological cutoff: `2022-10-17 04:59:31 UTC`.
- Training index: 207 earlier tickets resolved by the cutoff.
- Held-out set: 72 later reporter queries, one per duplicate group.
- 72 earlier groups had no resolved example eligible for the training index.
- Held-out labels: 69 `Ticket` records and 3 `Deployment` records; 69 of 72 had resolution label `Done`.

The evaluator also groups near-duplicate reporter requests using a five-character-shingle Jaccard threshold, so near-duplicates do not leak across the time split.

## 9.5 Recorded metrics

| Metric | Recorded result |
|---|---:|
| Recall@3 over matching type + resolution cases | **1.81%** |
| Hit@3 — any matching case in top 3 | **93.06%** |
| MRR@3 | **0.887** |
| Mean matching training cases per query | **172.6** |
| Nearest-case issue type accuracy | 91.67% |
| Majority-baseline issue type accuracy | 95.83% |
| Nearest-case priority accuracy | 37.50% |
| Majority-baseline priority accuracy | 43.06% |
| Nearest-case resolution accuracy | 93.06% |
| Majority-baseline resolution accuracy | 95.83% |
| Warm retrieval latency p50 / p95 | 15.1 ms / 23.4 ms |

## 9.6 Correct interpretation of those metrics

The 93.06% Hit@3 and 0.887 MRR can look strong at first glance. However, a held-out request has an average of 172.6 training cases with the same broad `issue_type` and `issue_resolution` labels. A top-three result often matches those broad metadata labels without necessarily being a genuinely useful precedent for solving the request.

The 1.81% Recall@3 is low because the denominator includes the many matching historical cases; the top three retrieve only a small fraction of that broad set. Also, all three nearest-case label accuracies are below their corresponding majority-class baselines.

The evaluation guide explicitly warns that:

- `issue_type` is a ticket/work-item type in this source, not the seven-class issue taxonomy that may have been envisaged in the initial proposal.
- The source-label pair can match a large number of tickets.
- The sample utterances are curated and multilingual.
- These metrics do not measure answer correctness, grounding, citation quality, safe abstention, or ticket-tool reliability.
- Ticket tool tests use model-free/fake-model paths and SQLite; they are not proven by this historical retrieval benchmark.

**What the evaluation establishes:** the pinned data download, ticket join, chronological split, duplicate grouping, Chroma indexing, and the aggregate retrieval metrics can run reproducibly in CI.

**What it does not establish:** that a live LLM will answer helpdesk questions correctly, that its answers are grounded, that it chooses tools safely, or that a retrieved historical ticket is a useful fix.

## 9.7 Next evaluation work

1. Create a human-judged relevance set with issue-level labels such as same symptom, same root cause, useful resolution, and not useful.
2. Compare BM25, dense retrieval, and hybrid retrieval.
3. Measure Recall@k and nDCG@k against human judgments, not only broad source metadata.
4. Evaluate generated answers for factual correctness, citation support, refusal when evidence is missing, and harmful/insecure troubleshooting advice.
5. Add adversarial and prompt-injection test cases for retrieved content.
6. Evaluate the actual hosted model and provider with the same pinned model ID and configuration used by Render.
7. Maintain an approved, reviewed baseline per model/version; do not silently update a baseline after a regression.
8. Keep a clear distinction between a retrieval benchmark, a model-answer benchmark, and a tool-execution safety benchmark.

---

# 10. Testing and CI

## 10.1 Test coverage visible in the repository

The repository includes tests for:

- Basic ticket tool behavior.
- Workflow/graph routing.
- Retrieval and ingestion.
- Synthetic retrieval metrics.
- Real historical helpdesk evaluation.
- Supabase repository contract and mapping.
- Web API/auth boundary behavior.
- Model-provider configuration.
- Firestore repository and emulator behavior.
- Optional live-model/agent evaluation.

The fast `pytest -q` suite is designed not to require a live Supabase database, Ollama, or a fresh embedding-model download. The optional LLM evaluation is marked separately and needs a running local model and indexed KB.

## 10.2 Useful local commands

Backend setup (PowerShell):

```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --require-hashes -r requirements.txt
```

Optional hosted-backend/provider dependencies:

```powershell
python -m pip install -r requirements.supabase.txt -r requirements.inference.txt
```

Run the local model and backend:

```powershell
ollama pull llama3.1:8b
ollama serve
python -m src.main
```

Run tests:

```bash
pytest -q
pytest -m llm -q -rs
```

Run the synthetic KB retrieval smoke benchmark:

```bash
python -m src.ingest
python -m scripts.evaluate_retrieval --k 3
```

Run the real historical helpdesk evaluation:

```bash
python -m scripts.evaluate_real_helpdesk --k 3 --output build/real-data-evaluation.json
```

Frontend setup (run inside `frontend/`):

```bash
npm install
npm run dev
```

Required frontend `.env.local` keys:

```env
NEXT_PUBLIC_SUPABASE_URL=https://boeajysgnwkywovnjyql.supabase.co
NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=<publishable key>
NEXT_PUBLIC_API_URL=http://localhost:8000
```

The API can be started locally with the documented ASGI command. Use local SQLite by default unless intentionally testing Supabase with a private connection string. Never commit `.env`, `.env.local`, service-role keys, database URLs, model API keys, or Vercel/Render tokens.

## 10.3 CI evidence and current caution

The repository has GitHub Actions workflows for backend tests, frontend checks/build, Firestore emulator tests, and retrieval evaluation. The PR description records that the default suite passed after follow-up security fixes on commit `f8fa8e1` and that a prior first CI run caught a context-boundary failure (33 passed, 1 failed, 7 deselected).

The latest inspected commit's combined GitHub status exposed a successful Vercel status check. That is not by itself proof that every GitHub Actions workflow completed successfully on the exact latest commit. Before merging PR #1, inspect the Actions tab for the latest head SHA and require every intended check to pass.

The project does not claim a successful Ollama end-to-end answer-quality score. The optional LLM evaluation remains a separate validation requirement.

---

# 11. Senior developer review — concrete findings and flaws

This section separates definite implementation findings from risks that need deployment-level verification.

## 11.1 Critical: missing-ticket lookup can violate the PostgreSQL foreign key

**Files:** `src/supabase_repository.py`, `supabase/migrations/20261226144207_initial_ticket_and_audit_schema.sql`.

`get_ticket_for_user()` queries for a ticket owned by the caller. It then writes a `ticket_audit_events` row using the requested `ticket_id` regardless of whether the ticket query returned a row. But `ticket_audit_events.ticket_id` is a foreign key to `tickets.id`.

When the requested ticket ID does not exist, the audit insert references a nonexistent ticket and PostgreSQL rejects the transaction with a foreign-key violation. The caller does not receive the intended not-found result; the error can propagate to the API's generic 503 response. This is especially easy to miss because the SQLite test schema does not enable foreign-key enforcement by default.

**Fix options:**

- Write `ticket_id = NULL` when no ticket row exists, and preserve the requested ID in a separate non-FK field or in structured audit metadata.
- Or change the audit schema so requested-but-nonexistent IDs can be recorded without an FK constraint.
- Keep the transaction behavior intentional and test it against a real disposable PostgreSQL database, not only SQLite.

Add tests for: existing owned ID, existing ID owned by another user, nonexistent ID, malformed ID, and audit logging failure.

## 11.2 High: chat history is displayed but not passed back to the model

**Files:** `frontend/app/page.tsx`, `src/web_app.py`, `src/graph.py`.

The frontend keeps history in component state but sends only the current message. The hosted graph is built with `checkpoint=False` and is invoked without a persistent thread ID. Follow-up questions such as “What should I try next?” will not reliably have the earlier issue context.

**Fix:** introduce conversation IDs owned by the authenticated subject; persist bounded message history/checkpoints server-side; reject access to another user's conversation; cap message count and tokens; add expiration/deletion rules; and write tests for concurrent requests and cross-user conversation access.

## 11.3 High: readiness does not confirm model connectivity

**Files:** `src/web_app.py`, `src/model_provider.py`.

`/readyz` calls `probe_chat_model()`, but that function only constructs the configured model client. It does not send an inference request. Render's health check is configured to `/healthz`, which only returns `status: ok`.

A container can therefore pass its liveness check while the configured inference provider is unreachable, the model name is invalid, the API key is rejected, or tool calling is unsupported.

**Fix:** split liveness and readiness. Keep `/healthz` cheap. Make readiness perform a short, bounded, non-sensitive dependency check for PostgreSQL and a provider-supported model check. Add a separate synthetic staging smoke request that exercises one full tool call. Ensure probes cannot create actual tickets.

## 11.4 High: ticket creation is not idempotent

**Files:** `src/web_app.py`, `src/mcp_server.py`, `src/supabase_repository.py`, schema migrations.

If the model/provider takes too long or a user retries after a timeout, the same user request can be processed twice. There is no idempotency key or unique operation record to prevent duplicate tickets.

**Fix:** require a client-generated request/idempotency ID for mutations, bind it to the authenticated subject, persist it with a unique constraint, and return the original result for duplicates. Do not automatically retry a mutation unless the operation is idempotent.

## 11.5 High: RLS is enabled, but backend data isolation is primarily application-enforced

**Files:** Supabase migrations and `src/supabase_repository.py`.

Both ticket tables have RLS enabled, but there are no policies and browser roles have no table grants. This protects against direct browser queries. The API connects through a private PostgreSQL URL and enforces ownership with SQL filters. If that URL uses a privileged owner role, RLS may be bypassed for backend queries.

**Fix:** use a dedicated minimum-privilege backend DB role. Consider transaction-scoped identity context and RLS policies as defense in depth. Add real PostgreSQL tests proving one user cannot read, modify, or infer another user's records through every query path. Keep the Supabase database URL private and rotate it if it has ever been exposed.

## 11.6 High: authorization regexes are not a full intent/permission system

The current checks are a useful extra barrier against model-invented tool calls, but natural-language regex authorization is inherently incomplete. It can misread complicated negation, indirect language, multilingual instructions, or ambiguous phrasing.

**Fix:** separate model intent from authorization. Represent actions as typed server-side commands, validate each required field, and use a deterministic policy for the authenticated subject. Ask for confirmation before irreversible or high-impact operations. Keep retrieved documents untrusted and never let their contents authorize a tool call.

## 11.7 High: preview and production environment isolation is unclear

**Verified configuration:** Vercel's Production, Preview, and Development targets all had `NEXT_PUBLIC_API_URL` set to the same Render URL. Render is connected to `project/bootstrap`, and auto-deploy is enabled. The latest Vercel deployment of the inspected commit is Preview (`target: null`); an older commit had the Production target.

**Risk:** an experimental branch or preview can call the same API and database as the production app. That can contaminate real data or expose unfinished behavior.

**Fix:** create a dedicated staging Render service and staging Supabase project, configure Preview to use those, configure Production to use only the release backend, and protect the production branch. Promote a reviewed commit to Production rather than relying on a feature branch being auto-deployed.

## 11.8 High: hosted Chroma storage is ephemeral and cold-start dependent

The deployment example sets `CHROMA_DIR=/tmp/chroma`. The index is derived from versioned Markdown and can be rebuilt, so losing it does not necessarily lose source knowledge. However, it makes the service dependent on cold-start re-indexing and local embedding-model availability. It is not a shared durable vector store for horizontal scaling.

**Fix:** for a small pilot, document the rebuild cost and test cold starts. For scale, move to a durable shared vector store or PostgreSQL with pgvector, version embedding/index metadata, and define re-index/rollback procedures. Do not rely on an ephemeral local filesystem as shared state across instances.

## 11.9 High: real-data retrieval metrics are not evidence of useful answer quality

The recorded Hit@3 is 93.06%, but the label pair is broad and matches an average of 172.6 earlier cases per query. The 1.81% Recall@3 is low against that broad denominator. Nearest-case label accuracy is below majority baselines. This evaluation does not grade generated answers or whether the retrieved case truly solves the issue.

**Fix:** build human relevance judgments, compare baselines, add answer-grounding and abstention evaluations, and test the exact hosted model against a fixed evaluation set. Report the limits beside every benchmark score.

## 11.10 Medium: API validates tokens by calling Supabase Auth on every request

The API uses the Auth user endpoint with a five-second timeout for each chat call. This is conservative and avoids accepting a locally decoded but unverified token. It also adds network latency and creates an availability dependency on Supabase Auth.

**Future option:** verify JWT signatures and claims locally using Supabase's published signing keys/JWKS with a tested key-rotation cache. Validate issuer, audience, expiry, not-before, subject, and allowed algorithms. Do not make this change until the correct Supabase token contract is confirmed and tests cover key rotation and revocation expectations.

## 11.11 Medium: PostgreSQL connection-per-operation

The repository opens a new psycopg connection for each database call. This is simple and makes transactions easy to reason about, but can increase latency and connection churn. At higher concurrency it can exhaust database connection limits.

**Fix:** use the appropriate Supabase pooler and/or a carefully managed connection pool. Tune maximum pool size against Render instance count and Supabase limits. Add timeouts and test service restarts and connection failures.

## 11.12 Medium: audit table is not tamper-evident and its event model is weak

The audit table currently has free-form `action` and `subject`, a nullable ticket FK, and timestamp. It is useful for a prototype but is not a compliance-grade immutable audit log. The backend database role can potentially alter or delete rows. It also logs read requests, which can grow quickly.

**Fix:** introduce a typed actor UUID, event type, outcome, request/correlation ID, structured metadata, and schema version. Define retention and access policy. Export important events to an append-only or tamper-evident sink. Decide deliberately which read events to keep and how to prevent audit failure from causing unwanted service failure.

## 11.13 Medium: current ticket lifecycle is incomplete

The schema supports `open`, `in_progress`, `resolved`, and `closed`, but the MCP surface only creates, gets, and lists tickets. No tool changes ticket status, adds a comment, assigns an agent, or closes a ticket.

**Fix:** implement a controlled ticket state machine with allowed transitions, authorization by role, an audit event for every transition, optimistic concurrency/version checks, and idempotency. Until then, describe the product as supporting ticket creation and lookup/listing, not full ticket management.

## 11.14 Medium: sources are returned but not rendered

The API returns a `sources` field containing the retrieved context string. The frontend ignores it. This weakens user trust and makes it difficult to identify the actual article behind an answer.

**Fix:** return structured source objects containing article name, chunk ID, snippet, and any version/effective date. Render citations in the UI. Never expose internal metadata or full sensitive passages unnecessarily.

## 11.15 Medium: browser session storage and XSS posture should be reviewed

The frontend creates the Supabase JS client with default browser session persistence. The current code does not show a server-side cookie/BFF session architecture. Browser-side session persistence is convenient, but any XSS weakness can increase the impact of token theft.

**Fix:** use a deliberate Supabase SSR/cookie strategy where appropriate, configure a restrictive Content Security Policy, avoid unsafe HTML rendering, review dependencies, and test logout/session invalidation. Do not claim that the current browser token is held in an HttpOnly cookie unless that is implemented.

## 11.16 Medium: concurrency control is process-local, not rate limiting

The API has a process-local semaphore and rejects new work when all request slots are occupied. This bounds concurrent work per process but is not a per-user or per-IP rate limiter and does not coordinate across multiple instances.

**Fix:** add distributed request quotas and abuse controls at an API gateway or shared store, keyed by both subject and network source where appropriate. Add model-provider cost budgets, maximum daily interactions, and abuse monitoring.

## 11.17 Medium: deployment documentation is stale and contradictory

Several documents predate the actual hosted setup:

- `docs/vercel-deployment.md` says no Vercel project/frontend exists and describes a separate OIDC provider rather than the current Supabase Auth flow.
- `docs/production-readiness.md` says Vercel is future work and hosted API deployment is a blocker.
- `docs/supabase-render-deployment.md` still describes the API as not deployed, although a Render service now exists and its latest deployment record is live.

**Fix:** reconcile these documents against the actual current services. Maintain one current architecture/status document; label old plans as superseded or remove them. Make the exact branch, production target, staging target, and tested URL explicit.

---

# 12. Additional product and engineering gaps

These are not necessarily defects in the current prototype, but they should be considered before expanding it.

## 12.1 Knowledge governance

- Who owns each helpdesk article?
- Who approves policy changes?
- How do effective dates and expired policies work?
- Can different departments see different policy material?
- How are source URLs and document versions tracked?
- What happens when two documents conflict?
- How can an admin trigger re-indexing and roll back a bad KB release?

Add article metadata such as `document_id`, `title`, `owner`, `version`, `effective_from`, `effective_until`, `access_scope`, `source_url`, and `reviewed_at`.

## 12.2 Ticket lifecycle and operational workflows

A mature helpdesk generally needs ticket categories, severity, status transitions, assignees, comments, internal notes, escalation, SLA timestamps, requester notifications, duplicate detection, and close/reopen behavior. Decide which of these are actually in scope rather than adding all of them without a user need.

## 12.3 Privacy and model governance

The user prompt and retrieved KB material are sent to whichever model provider Render is configured to use. Before sending real employee or company data:
- Select a provider with acceptable data-retention, training, security, and region terms.
- Redact secrets and unnecessary personal data from prompts.
- Do not ask users to submit passwords or access tokens.
- Add a data classification policy for tickets and KB files.
- Define retention/deletion and access logging.
- Make it clear to users that AI-generated guidance can be wrong and when to escalate to a human.

## 12.4 Reliability and observability

Add:

- Structured redacted logs with request IDs.
- Latency metrics split by auth, retrieval, model, MCP, and database.
- Token/cost usage per request and per user.
- Error-rate and timeout dashboards.
- Alerts for model provider failures, database connection exhaustion, and repeated ticket creation failures.
- MCP subprocess start/stop/error counters.
- Backup and restore evidence.
- Incident response and rollback runbooks.

## 12.5 Accessibility and UI completeness

Review keyboard accessibility, focus handling, color contrast, small-screen layout, screen-reader labels, sign-in error handling, pending/loading state before session hydration, OTP resend flow, network retry messaging, and long-response rendering. The current code treats a missing session as a sign-in state immediately; a dedicated auth-loading state would avoid a possible sign-in-screen flash while session restoration is pending.

## 12.6 Backend API contract

Define and version request/response schemas. The current API expects a JSON object with `message` and returns `answer` plus `sources`. Add explicit Pydantic or equivalent typed validation, request IDs, structured error codes, and documented status codes. Consider SSE/websocket streaming later, but first solve conversation persistence and request idempotency.

---

# 13. Recommended target architecture

This is the recommended next-stage architecture, not a claim that every item exists today.

```mermaid
flowchart TD
    B[Browser] --> V[Vercel Next.js frontend]
    V --> SA[Supabase Auth]
    V -->|HTTPS access token + conversation ID| API[Render Python API]
    API --> AUTH[Validate token / derive subject]
    AUTH --> POLICY[Authorization + quotas + request ID]
    POLICY --> GRAPH[LangGraph runtime]
    GRAPH --> RET[Hybrid or dense retrieval]
    RET --> VDB[(Durable vector store / pgvector)]
    GRAPH --> MODEL[Approved model provider]
    GRAPH --> TOOLPOLICY[Typed action policy + confirmation]
    TOOLPOLICY --> MCP[MCP ticket tools]
    MCP --> REPO[Repository layer]
    REPO --> PG[(Supabase PostgreSQL)]
    GRAPH --> CHECK[(Persistent conversation/checkpoint store)]
    REPO --> AUDIT[(Append-only audit sink)]
    API --> OBS[Logs / metrics / traces / alerts]
```

Key design principles:

1. The browser handles presentation and sign-in, not privileged ticket data access.
2. The API derives the user identity from a verified token; the model never chooses the ticket owner.
3. Authorization is deterministic and separate from prompt instructions.
4. Mutations are idempotent and auditable.
5. Conversations and ticket data are persisted with explicit ownership and retention rules.
6. The vector index is durable or safely rebuildable from versioned source documents.
7. Preview/staging/production data and credentials are isolated.
8. Model quality and tool correctness are measured separately.
9. Health checks distinguish process liveness from dependency readiness.
10. Production releases are promoted from protected branches after repeatable staging checks.

---

# 14. Prioritized remediation roadmap

## Phase 0 — fix before relying on the hosted demo

| Priority | Task | Definition of done |
|---|---|---|
| P0 | Fix missing-ticket audit FK behavior | Real PostgreSQL tests pass for owned, unowned, and nonexistent ticket IDs |
| P0 | Validate actual hosted runtime | `/healthz` and `/readyz` tested; authenticated chat and DB read/write smoke tests pass without creating uncontrolled production data |
| P0 | Confirm model endpoint and credentials | Test one real model response and one approved tool-call response using the deployed provider |
| P0 | Verify Supabase redirects and API CORS | Email OTP round-trip works on the approved Vercel domain; preview origins are explicitly controlled |
| P0 | Reconcile deployment status | Confirm exactly which commit is Production on Vercel and which Render/Supabase environment it uses |

## Phase 1 — make the core workflow reliable

| Priority | Task | Definition of done |
|---|---|---|
| P1 | Add conversation persistence | Follow-up questions work across requests; cross-user access is denied |
| P1 | Add ticket idempotency | Repeated submission/retry returns one ticket, not duplicates |
| P1 | Strengthen DB least privilege | API DB role has minimum permissions; user isolation tests pass against PostgreSQL |
| P1 | Add structured source citations | The frontend shows which KB document supported each answer |
| P1 | Add staging environment | Vercel Preview points to staging API/Supabase, not production |
| P1 | Test MCP lifecycle | No orphan subprocesses, leaked pipes, or hung tools under cancellation/load |
| P1 | Improve real-data evaluation | Human-judged retrieval and answer-grounding scores are available |

## Phase 2 — improve product capability

| Priority | Task | Definition of done |
|---|---|---|
| P2 | Add ticket status update/close workflow | State transitions are authorized, audited, and idempotent |
| P2 | Add conversation/ticket UX | User can view ticket IDs, status, timestamps, and previous conversations |
| P2 | Add tenant/team model if required | Every query scopes by organization and subject/role |
| P2 | Add knowledge governance | Version, approval, source, and effective-date metadata are tracked |
| P2 | Add model quality suite | Fixed model-specific evaluations for answer correctness, citations, and abstention |
| P2 | Add distributed rate limiting and quotas | Per-user and per-IP abuse/cost limits work across instances |
| P2 | Add observability | Request-level traces and alerts cover auth, retrieval, model, MCP, DB |

## Phase 3 — production readiness

- Establish a tested backup/restore process for Supabase and any external data stores.
- Define database migrations and rollback/recovery procedures.
- Use managed vector persistence or prove deterministic index reconstruction under deployment constraints.
- Add dependency and container scanning, SBOM, secret scanning, and patch management.
- Confirm model provider data handling, data region, availability, quotas, and cost limits.
- Load-test API concurrency, DB pooling, Chroma cold starts, and MCP cancellation.
- Add security review for prompt injection, data exfiltration, cross-user isolation, and model tool misuse.
- Maintain an incident-response and rollback plan.
- Protect Production branch/release deployment and require successful staging validation before promotion.

---

# 15. Deployment and release checklist

## Supabase

- [ ] Project is `agentic-workflow-desk` (`boeajysgnwkywovnjyql`) in Mumbai.
- [ ] Migration history includes both initial schema and audit FK index migrations.
- [ ] Database URL is private, TLS-required, and stored only in Render secrets.
- [ ] Backend uses a least-privilege database role.
- [ ] RLS/grants/policies match the intended direct-browser and API access model.
- [ ] Auth Site URL and redirect allowlist match the exact frontend production and approved preview URLs.
- [ ] Backup retention and restore test are documented.

## Render

- [ ] Service branch is an approved release branch, not an unreviewed feature branch.
- [ ] `TICKET_STORAGE_BACKEND` is confirmed to be `supabase` for the hosted environment.
- [ ] `SUPABASE_URL`, publishable key, private database URL, and model provider settings are correct.
- [ ] No secret values are exposed in logs or error payloads.
- [ ] Exact `ALLOWED_HOSTS` and `FRONTEND_ORIGINS` are configured.
- [ ] Liveness and readiness checks have different responsibilities.
- [ ] Model inference and database readiness are actually tested.
- [ ] Cold-start and free-tier sleep behavior are acceptable for the demo's users.
- [ ] MCP subprocess lifecycle, timeouts, cancellation, and shutdown are tested.

## Vercel

- [ ] Project root/build settings point to `frontend/`.
- [ ] Node version is 22.x or compatible with the pinned frontend dependencies.
- [ ] Production uses the Production API URL and Production Supabase project.
- [ ] Preview uses a separate staging API/database.
- [ ] Only publishable Supabase values are exposed through `NEXT_PUBLIC_*`.
- [ ] Latest production alias points to the reviewed release commit.
- [ ] Preview and Production redirect URLs are correctly registered in Supabase Auth.
- [ ] TypeScript/build checks pass before promotion.

## GitHub

- [ ] PR #1 has a final review and is merged only after all required checks pass.
- [ ] Latest head SHA has green backend, frontend, Firestore, and retrieval workflows as intended.
- [ ] No secret, database URL, private key, or real ticket export is committed.
- [ ] Main/release branch is protected.
- [ ] Render and Vercel deploy sources are deliberate and documented.

## End-to-end staging test

- [ ] Create a staging account using Supabase email OTP.
- [ ] Reject missing, malformed, expired, and revoked access tokens.
- [ ] Ask a KB question with an answer in one article and confirm correct source citation.
- [ ] Ask a question absent from the KB and confirm safe abstention.
- [ ] Create one staging ticket and verify the owner is the authenticated UUID, not model text.
- [ ] Retry the same request and confirm idempotent behavior.
- [ ] Fetch an owned ticket and a ticket belonging to another account.
- [ ] Fetch a nonexistent ticket and confirm the API returns a controlled not-found result.
- [ ] List a user's tickets and verify no cross-user leakage.
- [ ] Test prompt injection inside a KB document and inside a user message.
- [ ] Test provider timeout, DB outage, MCP process failure, cancellation, and Render restart.
- [ ] Confirm frontend chat history survives reload only if persistence is implemented and expected.
- [ ] Verify logs contain request IDs but no tokens, passwords, or private DB URLs.

---

# 16. How to explain the project in an interview

## 16.1 30-second explanation

> “Agentic Workflow Desk is an AI-assisted IT helpdesk prototype. A user signs in through Supabase Auth and asks a question through a Next.js interface. A Python API validates the user's identity, then a LangGraph agent retrieves relevant IT documentation from ChromaDB and uses MCP tools to create, list, or look up tickets. Ticket data can be stored in Supabase PostgreSQL. I also added automated tests and a real historical helpdesk-ticket retrieval evaluation so that the project is tested beyond hand-written synthetic examples.”

## 16.2 90-second technical explanation

> “The frontend is built with Next.js and React and deployed on Vercel. Supabase handles email-based authentication and PostgreSQL ticket persistence. The browser sends its access token to a Python Starlette API hosted in a Docker service on Render. The API validates the token through Supabase Auth and uses the verified user UUID as the caller identity.
>
> The agent is orchestrated with LangGraph. It retrieves relevant passages from a Chroma index built from version-controlled Markdown helpdesk articles, then invokes a configurable tool-calling model. Ticket operations are exposed through a FastMCP server. Before running a tool call, the graph checks whether the user's original request explicitly authorized the action and overwrites the model-supplied ticket owner with the authenticated identity. The Supabase repository uses parameterized SQL and writes ticket creation and audit records transactionally.
>
> For evaluation, I kept a small synthetic KB smoke benchmark but added a chronological evaluation over a public, masked historical helpdesk-ticket dataset. That evaluation confirms the pipeline runs reproducibly, but its broad metadata labels are not enough to prove answer quality. The main next steps are persistent multi-turn conversations, idempotent mutations, stronger database defense in depth, human-judged answer evaluation, and validated production operations.”

## 16.3 Questions you should be ready to answer

**Why LangGraph instead of a simple chain?**  
The workflow contains conditional paths and a tool loop: retrieve, call the model, possibly execute a tool, inspect the result, and then formulate an answer. A graph makes those nodes, transitions, and boundaries explicit.

**What is MCP doing?**  
MCP provides a standard interface through which the agent can discover and invoke external tools. Here, the MCP server exposes ticket creation, ticket lookup, and user-ticket listing.

**What does RAG mean here?**  
The system retrieves relevant Markdown knowledge passages from ChromaDB and supplies them to the model as context. The model is instructed to answer policy/how-to questions only from that context and abstain when it is insufficient.

**Does the production system use real helpdesk tickets for RAG?**  
Not in the current chat path. Its runtime knowledge base is the eight version-controlled Markdown articles. A public historical helpdesk dataset is used separately for a reproducible retrieval evaluation.

**How is a ticket associated with the correct user?**  
The API validates the Supabase bearer token, obtains the verified Auth UUID, and the graph overwrites the tool's user argument with that UUID before the MCP tool runs. The SQL queries also scope ticket access by that owner value.

**Does RLS protect the tables?**  
RLS is enabled and browser roles have no table grants/policies. The backend uses a private database connection and owner-scoped SQL. Because a privileged connection can bypass RLS, the backend role and defense-in-depth design still need careful validation.

**What does the real-data benchmark prove?**  
It proves that a pinned public dataset can be downloaded, joined, split chronologically, indexed, and evaluated reproducibly. It does not prove generated-answer quality, safe tool use, or human-perceived solution relevance.

**What are the biggest limitations?**  
The current web chat is stateless across requests, there is no mutation idempotency, the missing-ticket Postgres lookup has an audit foreign-key edge case, readiness does not verify real inference, source citations are not displayed, and operational isolation/observability still need work.

## 16.4 Claims to avoid

Do not claim any of the following unless the implementation and test evidence have changed:

- “Production-ready enterprise helpdesk.”
- “Fully autonomous ticket management.”
- “Supports ticket assignment, escalation, resolution, and closure.”
- “Uses live company ticket history for every answer.”
- “Achieved 93% retrieval accuracy.”
- “The LLM is proven accurate and safe.”
- “RLS alone prevents all cross-user access.”
- “Multi-turn chat history is persisted.”
- “Every latest commit is deployed to Production on Vercel.”

---

# 17. Glossary

| Term | Meaning in this project |
|---|---|
| Agent | A model-driven workflow that can choose and invoke tools, not merely return text |
| LangGraph | Framework that defines the agent's state, nodes, transitions, and tool loop |
| RAG | Retrieval-augmented generation: retrieve relevant source material and provide it to the model |
| ChromaDB | Vector database used to store embeddings and retrieve similar KB passages |
| Embedding | Numeric representation of text used to compare semantic similarity |
| MCP | Model Context Protocol; standard interface for exposing tools/context to AI applications |
| FastMCP | Python helper used here to define and run the MCP tool server |
| Tool calling | Model output that requests a structured function/tool invocation |
| Supabase Auth | Identity service issuing user sessions/access tokens |
| PostgreSQL | Relational database storing tickets and audit events |
| RLS | Row Level Security; database policies that control which rows a DB role can access |
| Publishable key | Browser-safe Supabase client key; it does not replace authorization or protect privileged secrets |
| Private DB URL | Server-only PostgreSQL connection string; must never be sent to the browser or committed |
| Vercel Preview | Deployment for a branch/PR that should be isolated from production data |
| Idempotency key | Unique operation identifier used to make a repeated request return the same result instead of duplicating a mutation |
| Liveness | Whether a process is running and able to respond |
| Readiness | Whether the service's required dependencies are able to support real work |
| Recall@k | Fraction of all relevant results retrieved among the top `k` results |
| Hit@k | Fraction of queries with at least one relevant result among the top `k` |
| MRR@k | Mean reciprocal rank of the first relevant result within the top `k` |
| Majority baseline | Accuracy achieved by always predicting the most common class |

---

# 18. Source links and evidence

Primary repository and deployment references inspected for this dossier:

- Repository: <https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk>
- Active inspected branch: <https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/tree/project/bootstrap>
- Pull request #1: <https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/pull/1>
- Latest inspected commit: <https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/commit/25c624d10cf5c64a7b04882882fae62ec19f6bd6>
- README: <https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/blob/project/bootstrap/README.md>
- Supabase/Render deployment guide: <https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/blob/project/bootstrap/docs/supabase-render-deployment.md>
- Production readiness notes: <https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/blob/project/bootstrap/docs/production-readiness.md>
- Evaluation methodology: <https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/blob/project/bootstrap/docs/evaluation.md>
- Real-data results: <https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/blob/project/bootstrap/docs/real-data-results-2026-12-26.md>
- Vercel deployment notes: <https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/blob/project/bootstrap/docs/vercel-deployment.md>
- API source: <https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/blob/project/bootstrap/src/web_app.py>
- Agent graph: <https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/blob/project/bootstrap/src/graph.py>
- Supabase repository: <https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/blob/project/bootstrap/src/supabase_repository.py>
- MCP tools: <https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/blob/project/bootstrap/src/mcp_server.py>
- Frontend: <https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/blob/project/bootstrap/frontend/app/page.tsx>
- Supabase SQL migrations: <https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/tree/project/bootstrap/supabase/migrations>
- Mendeley source dataset: <https://doi.org/10.17632/btm76zndnt.3>
- Pinned dataset mirror: <https://huggingface.co/datasets/tasksource/help-desk-tickets/commit/bedf7676d8611877f7c401462abe467a9c33bc67>

## Inspection limitations

- Secret values were not retrieved or copied; environment-variable names and public endpoint settings were inspected only.
- The Render deployment control-plane reported the latest deploy as `live` and successful, but the public `/healthz` and `/readyz` endpoints could not be independently fetched from the inspection environment. A live authenticated end-to-end smoke test is still required.
- Supabase project status, migration history, table definitions, row counts, indexes, and RLS policy state were inspected. Auth redirect allowlists and the active database connection role were not independently verified.
- Vercel project/deployment metadata and environment-variable targets were inspected. A successful Preview deployment was visible for the latest inspected commit; the Production alias must be checked before treating that commit as the live user-facing release.
- This document describes the repository branch and connected services inspected on 31 December 2026. Re-check commit, environment, and deployment status before using it as an operational runbook.

---

# Final engineering verdict

Agentic Workflow Desk has a credible architecture for an AI-assisted IT helpdesk prototype and demonstrates useful engineering practices: explicit workflow orchestration, tool boundaries, real identity validation, owner binding, parameterized SQL, versioned migrations, bounded inputs, regression tests, and a public real-data retrieval evaluation.

The strongest next move is **not to add more agent features immediately**. First make the existing path correct and measurable: fix the PostgreSQL audit foreign-key issue, prove the hosted model and database are truly ready, implement conversation persistence and idempotency, strengthen database least privilege, isolate staging from production, and add answer-grounding evaluation. After those are complete, expand the ticket lifecycle and improve the product UX.

That sequence will turn the project from a promising AI demo into a defensible software engineering system.