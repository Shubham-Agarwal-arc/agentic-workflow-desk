# M3 Performance Baseline

**Date:** 1 January 2027  
**Branch:** `product/v1`  
**Latest workflow:** [M3 performance baseline + five-minute soak](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/actions/runs/53113572483)  
**Earlier pool comparison:** [M3 performance baseline](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/actions/runs/53112877820)  
**Latest test commit:** `7313ceb2a61a809da96c8adb88ea6d3dd731b02a`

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

## Five-minute sustained-load soak

A separate run used the same disposable local M0–M3 schema, 25 concurrent workers, and a 25-connection pool. It first ran the 475-request baseline above, then sustained read-only ticket-list, ticket-detail, and membership-read traffic for 300.1 seconds.

| Soak measure | Result |
|---|---:|
| Read-only requests completed | 95,400 |
| Average throughput | 317.92 requests/second |
| Soak latency p50 | 30.47 ms |
| Soak latency p95 | **272.81 ms** |
| Soak latency p99 | 337.17 ms |
| Soak max latency | 429.68 ms |
| HTTP failures | 0 |
| RSS at start | 76.85 MB |
| RSS at end | 78.70 MB |
| RSS increase | **1.85 MB** |
| Maximum RSS increase | 1.85 MB |
| Linear RSS trend | 0.424 MB/minute |

RSS grew gradually during the first part of the soak and levelled at 78.70 MB in the final samples. The latency summary used a bounded sample of up to 20,000 observations per route type; request counts and throughput use all requests.

## Interpretation and follow-up

The comparison strongly suggests that connection-pool queueing was a major contributor to the pool-10 latency miss. Ticket-list calls were the dominant slow path; create, detail, and membership-read paths were below the 500 ms target in both runs.

The application default remains `DB_POOL_MAX_SIZE=10`; the successful pool-25 run explicitly set the environment variable to 25. Do not raise the production setting until the Supabase pooler/database connection budget is checked against the number of application instances. Validate the setting in staging before production use.

This is strong short-duration local evidence, but it is not a production SLO guarantee. The soak was five minutes, not the one-hour memory target in the product specification. Remote Auth/JWKS latency, deployed-region network latency, and model-inference latency were also not measured. The one-hour soak and deployed-region measurements remain open before full production performance acceptance.
