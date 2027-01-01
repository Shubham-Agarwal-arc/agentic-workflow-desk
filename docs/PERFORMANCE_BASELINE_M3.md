# M3 Performance Baseline

**Date:** 1 January 2027  
**Branch:** `product/v1`  
**Workflow:** [M3 performance baseline](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/actions/runs/53112877820)  
**Benchmark commit:** `2754af935289886b68b4666116829b9e85b888e6`

## Workload and environment

The benchmark exercised the real Starlette M3 HTTP handlers, Pydantic request validation, RS256 JWT signature/claim verification, the `app_api` PostgreSQL role, RLS policies, tenant connection pool, and M3 service transactions.

Each run used a freshly reset disposable local Supabase/PostgreSQL database, 500 seeded tickets, 25 concurrent clients, and 475 measured requests:
- 250 ticket-list requests;
- 100 ticket-detail requests;
- 100 membership reads;
- 25 concurrent ticket creations, one per distinct user.

No customer or hosted database was used. Model inference and external Supabase Auth/JWKS network calls were excluded. JWT cryptographic verification and claim validation ran with a generated test key; only remote JWKS key retrieval was stubbed locally.

## Results

| Metric | Pool max 10 | Pool max 25 |
|---|---:|---:|
| Combined p50 | 344.57 ms | 107.62 ms |
| Combined p95 | 545.88 ms | **309.79 ms** |
| Combined p99 | 594.96 ms | 411.80 ms |
| Ticket-list p95 | 565.38 ms | 351.89 ms |
| Ticket-detail p95 | 83.60 ms | 52.28 ms |
| Ticket-create p95 | 164.84 ms | 142.99 ms |
| Membership-read p95 | 54.20 ms | 34.24 ms |
| HTTP failures | 0 | 0 |
| Pool requests queued | 444 | 64 |
| Cumulative pool wait | 71,175 ms | 5,002 ms |

The pool-25 run met the product's API overhead target of p95 below 500 ms, with a combined p95 of 309.79 ms. Relative to the pool-10 run, combined p95 fell by about 43%, while cumulative pool wait fell by about 93%.

## Interpretation and follow-up

The comparison strongly suggests that connection-pool queueing was a major contributor to the pool-10 latency miss. Ticket-list calls were the dominant slow path; create, detail, and membership-read paths were below the 500 ms target in both runs.

The application default remains `DB_POOL_MAX_SIZE=10`; the successful pool-25 run explicitly set the environment variable to 25. Do not raise the production setting until the Supabase pooler/database connection budget is checked against the number of application instances. Validate the setting in staging before production use.

This is a local-database concurrency smoke test, not a production SLO guarantee. The one-hour memory soak, remote Auth/JWKS latency, hosted-region network latency, and model-inference latency were not measured. Repeat the benchmark in the deployed region and run a one-hour soak before claiming full production performance acceptance.
