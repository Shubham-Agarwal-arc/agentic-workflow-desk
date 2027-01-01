# M5 — Knowledge management and hybrid retrieval

**Status:** in progress; first backend slice implemented, acceptance pending.  
**Branch:** `product/v1`

## Implemented slice

- Forward-only migration `20270101001000_m5_kb_versions_hybrid.sql`.
- Version metadata in `public.kb_document_versions`; immutable source metadata and a database trigger permitting only draft-to-published transitions.
- Forced RLS on version metadata. Requesters can read only the current published version and its chunks; admins/owners can inspect drafts and history.
- HNSW cosine index on 384-dimensional embeddings and GIN index on full-text vectors.
- `src/m5_knowledge.py`: document validation, Markdown chunking, ONNX vector validation, tenant-bound lifecycle operations and RRF hybrid search.
- `src/m5_api.py` and mounted routes in `src/web_app.py`.
- `get_onnx_embeddings()` uses the existing MiniLM model and ONNX backend; legacy Chroma embedding behavior is unchanged for now.
- The ONNX runtime compatibility adapter is pinned in `requirements.m5-onnx.txt`; install it after the hash-locked base `requirements.txt` so the application and CI load the same ONNX backend.
- `scripts/seed_sample_kb.py` explicitly seeds the repository sample Markdown files into one selected organization. It never runs automatically.
- `scripts/evaluate_m5_retrieval.py` evaluates hybrid retrieval against the same 20-query benchmark and can compare it to a saved baseline from `scripts/evaluate_retrieval.py`.

## API routes

All routes require a verified bearer token and the active organization path parameter. Document writes require admin or owner membership; identity and tenant IDs are never accepted from request bodies. Create, edit and rollback operations require an `Idempotency-Key`; list uses a UUID keyset cursor.

| Method | Route | Purpose |
|---|---|---|
| POST | `/v1/orgs/{org_id}/kb/documents` | Create a draft document |
| GET | `/v1/orgs/{org_id}/kb/documents` | List visible documents with keyset pagination |
| GET | `/v1/orgs/{org_id}/kb/documents/{document_id}` | Read document/version metadata |\n| GET | `/v1/orgs/{org_id}/kb/citations/{chunk_id}` | Read one exact passage from the current published version |
| PUT | `/v1/orgs/{org_id}/kb/documents/{document_id}` | Create a new draft version |
| GET | `/v1/orgs/{org_id}/kb/documents/{document_id}/versions/{version}/preview` | Admin preview of a version |
| POST | `/v1/orgs/{org_id}/kb/documents/{document_id}/publish` | Publish a draft version |
| POST | `/v1/orgs/{org_id}/kb/documents/{document_id}/rollback` | Create and publish a new version copied from a published version |
| DELETE | `/v1/orgs/{org_id}/kb/documents/{document_id}` | Archive a document |

## Explicit sample-KB seeding

Set `DATABASE_URL`, `AWD_SAMPLE_USER_ID`, and `AWD_SAMPLE_ORG_ID` in a trusted local shell. The selected user must be an active admin/owner in the organization. Then run:

```bash
python -m scripts.seed_sample_kb
```

The script uses the tenant-scoped service and RLS path. It does not connect to a hosted project unless a hosted DATABASE_URL is deliberately supplied. Never commit that URL or its password.

## Retrieval baseline and comparison

Capture the existing Chroma baseline before removing the old path:

```bash
python -m src.ingest
python -m scripts.evaluate_retrieval --k 3 --output build/chroma-baseline.json
```

After seeding the same sample corpus into a disposable/local organization:

```bash
python -m scripts.evaluate_m5_retrieval --k 3 --baseline build/chroma-baseline.json --output build/m5-hybrid.json
```

The evaluator reports Recall@k, MRR@k and full-source hits. A source-level 20-query benchmark is a smoke baseline, not a substitute for a larger human-labeled passage relevance set.

## Validation status

The dedicated workflow `.github/workflows/m5-knowledge.yml` runs M5 unit tests, an ONNX model smoke test and a clean local Supabase migration/schema/RLS/grant/index check. The M0 baseline also replays the full migration chain and runs the broader non-live-model suite.

At the time of this document, the first migration run exposed malformed dollar quoting in the new trigger function. The migration was corrected to use a tagged PostgreSQL dollar quote. Replacement CI is pending. No M5 acceptance claim is made until the corrected migration, ONNX runtime, unit tests, M0–M4 regressions and retrieval-quality comparison pass.

## Remaining acceptance work

- PostgreSQL lifecycle tests for requester/admin access, cross-organization denial, create/edit/publish/archive/rollback and concurrent version writes.
- Atomicity tests proving failed indexing leaves no partial version or chunks.
- Real model embedding and hybrid retrieval test on the disposable sample organization.
- Frozen Chroma vs hybrid baseline comparison with the exact same sample corpus and 20 labeled queries.
- Citation response validation and frontend citation/passage UI in M6.
- Remove legacy Chroma only after all required consumers have been migrated and regression-tested.

## 2027-01-02 latest-head acceptance rerun

The dedicated milestone workflow is being re-executed against the current `product/v1` head. This note does not assert acceptance until the workflow completes successfully.
