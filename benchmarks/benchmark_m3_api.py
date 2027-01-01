#!/usr/bin/env python3
"""Repeatable M3 API load smoke test against disposable local Supabase.

Measures the real Starlette routes, JWT signature verification, app_api database
pool, RLS, service transactions, audit and outbox writes. It never targets a
hosted database: AWD_TEST_DATABASE_URL must resolve to loopback.

External Supabase Auth/JWKS discovery and model inference are excluded. A local
test JWKS key is injected so signature/claim verification remains in the path.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import secrets
import statistics
import sys
import time
import uuid
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
from urllib.parse import urlparse

import httpx
import jwt
import psycopg
from cryptography.hazmat.primitives.asymmetric import rsa
from psycopg import sql
from psycopg.conninfo import make_conninfo


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--concurrency", type=int, default=25)
    parser.add_argument("--pool-size", type=int, default=10)
    parser.add_argument("--list-requests", type=int, default=250)
    parser.add_argument("--seed-tickets", type=int, default=500)
    parser.add_argument("--max-p95-ms", type=float, default=500.0)
    parser.add_argument("--output", type=Path, default=Path("benchmark-results.json"))
    return parser.parse_args()


def percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    if not ordered:
        return 0.0
    return ordered[max(0, math.ceil(fraction * len(ordered)) - 1)]


def summary(values: list[float]) -> dict[str, float | int]:
    return {
        "count": len(values),
        "p50_ms": round(percentile(values, 0.50), 2),
        "p95_ms": round(percentile(values, 0.95), 2),
        "p99_ms": round(percentile(values, 0.99), 2),
        "mean_ms": round(statistics.fmean(values), 2) if values else 0.0,
        "max_ms": round(max(values), 2) if values else 0.0,
    }


def admin_database_url() -> str:
    value = os.getenv("AWD_TEST_DATABASE_URL", "").strip()
    if not value:
        raise RuntimeError("AWD_TEST_DATABASE_URL is required")
    if urlparse(value).hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise RuntimeError("Refusing to benchmark a non-loopback database")
    return value


def seed_database(admin_url: str, seed_tickets: int) -> tuple[str, uuid.UUID, list[uuid.UUID]]:
    password = secrets.token_urlsafe(32)
    user_ids = [uuid.uuid4() for _ in range(25)]
    owner_id = uuid.uuid4()
    org_id = uuid.uuid4()
    slug = f"perf-{uuid.uuid4().hex[:16]}"

    with psycopg.connect(admin_url, autocommit=True) as admin:
        admin.execute(
            sql.SQL("ALTER ROLE app_api PASSWORD {}").format(sql.Literal(password))
        )

    with psycopg.connect(admin_url) as admin:
        for index, user_id in enumerate(user_ids):
            admin.execute(
                """INSERT INTO auth.users
                   (id, aud, role, email, email_confirmed_at, created_at, updated_at)
                   VALUES (%s, 'authenticated', 'authenticated', %s, now(), now(), now())""",
                (user_id, f"perf-{index}-{user_id.hex[:8]}@example.test"),
            )
            admin.execute(
                "INSERT INTO public.profiles(user_id, display_name) VALUES (%s, %s)",
                (user_id, f"Performance Agent {index}"),
            )

        admin.execute(
            """INSERT INTO auth.users
               (id, aud, role, email, email_confirmed_at, created_at, updated_at)
               VALUES (%s, 'authenticated', 'authenticated', %s, now(), now(), now())""",
            (owner_id, f"perf-owner-{owner_id.hex[:8]}@example.test"),
        )
        admin.execute(
            "INSERT INTO public.profiles(user_id, display_name) VALUES (%s, %s)",
            (owner_id, "Performance Owner"),
        )
        admin.execute(
            "INSERT INTO public.organizations(id, name, slug) VALUES (%s, %s, %s)",
            (org_id, "M3 Performance Benchmark", slug),
        )
        admin.execute(
            """INSERT INTO public.memberships(org_id, user_id, role, status)
               VALUES (%s, %s, 'owner', 'active')""",
            (org_id, owner_id),
        )
        admin.cursor().executemany(
            """INSERT INTO public.memberships(org_id, user_id, role, status)
               VALUES (%s, %s, 'agent', 'active')""",
            [(org_id, user_id) for user_id in user_ids],
        )

        if seed_tickets:
            admin.execute(
                """INSERT INTO public.tickets
                   (org_id, number, requester_id, title, description, priority, status)
                   SELECT %s, n, %s, 'Seeded performance ticket ' || n,
                          'Synthetic benchmark ticket description', 'medium', 'open'
                   FROM generate_series(1, %s) AS n""",
                (org_id, user_ids[0], seed_tickets),
            )
        admin.execute(
            "UPDATE public.organizations SET next_ticket_number = %s WHERE id = %s",
            (seed_tickets + 1, org_id),
        )

    app_url = make_conninfo(admin_url, user="app_api", password=password)
    return app_url, org_id, user_ids


def make_tokens(user_ids: list[uuid.UUID]) -> tuple[dict[uuid.UUID, str], object]:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    now = int(time.time())
    tokens: dict[uuid.UUID, str] = {}
    for index, user_id in enumerate(user_ids):
        claims = {
            "sub": str(user_id),
            "iss": "https://performance.supabase.invalid/auth/v1",
            "aud": "authenticated",
            "iat": now,
            "exp": now + 3600,
            "email": f"perf-{index}@example.test",
        }
        tokens[user_id] = jwt.encode(
            claims, private_key, algorithm="RS256", headers={"kid": "performance-test-key"}
        )
    return tokens, private_key.public_key()


async def run_benchmark(args: argparse.Namespace) -> dict:
    admin_url = admin_database_url()
    app_url, org_id, users = seed_database(admin_url, args.seed_tickets)

    os.environ.update({
        "DATABASE_URL": app_url,
        "DB_SSLMODE": "disable",
        "DB_POOL_MIN_SIZE": "1",
        "DB_POOL_MAX_SIZE": str(args.pool_size),
        "DB_POOL_TIMEOUT_SECONDS": "10",
        "SUPABASE_URL": "https://performance.supabase.invalid",
        "SUPABASE_JWT_MODE": "jwks",
        "SUPABASE_JWKS_URL": "https://performance.supabase.invalid/auth/v1/.well-known/jwks.json",
    })

    from src import m3_api
    from src.web_app import app

    # Keep actual PyJWT signature, issuer, audience and expiry verification;
    # replace only the external JWKS fetch with the locally generated test key.
    tokens, public_key = make_tokens(users)

    class LocalTestJWKS:
        def get_signing_key_from_jwt(self, token: str):
            return SimpleNamespace(key=public_key)

    m3_api.close_pool()
    m3_api._jwks_client = lru_cache(maxsize=4)(lambda _url: LocalTestJWKS())

    org_path = f"/v1/orgs/{org_id}"
    latencies: dict[str, list[float]] = {"list": [], "detail": [], "create": [], "me": []}
    failures: list[dict[str, object]] = []
    limits = httpx.Limits(max_connections=args.concurrency + 5, max_keepalive_connections=args.concurrency)
    transport = httpx.ASGITransport(app=app)

    async with httpx.AsyncClient(
        transport=transport, base_url="http://localhost", timeout=30.0, limits=limits
    ) as client:
        async def issue(kind: str, user_id: uuid.UUID, method: str, path: str, **kwargs):
            headers = {
                "Authorization": f"Bearer {tokens[user_id]}",
                "X-Request-ID": f"perf-{uuid.uuid4()}",
            }
            headers.update(kwargs.pop("headers", {}))
            started = time.perf_counter()
            response = await client.request(method, path, headers=headers, **kwargs)
            elapsed = (time.perf_counter() - started) * 1000
            latencies[kind].append(elapsed)
            expected = {"list": 200, "detail": 200, "create": 201, "me": 200}[kind]
            if response.status_code != expected:
                failures.append({
                    "kind": kind,
                    "status": response.status_code,
                    "body": response.text[:300],
                })
            return response

        # Warm the app, thread pool and database pool; exclude warm-up requests.
        for _ in range(10):
            response = await issue("list", users[0], "GET", f"{org_path}/tickets?limit=50")
            latencies["list"].pop()
            if response.status_code != 200:
                raise RuntimeError(f"Warm-up failed: {response.status_code} {response.text[:300]}")

        async def run_wave(kind: str, operations: list[tuple[uuid.UUID, str, str, dict]]):
            semaphore = asyncio.Semaphore(args.concurrency)

            async def bounded(operation):
                user_id, method, path, options = operation
                async with semaphore:
                    return await issue(kind, user_id, method, path, **options)

            await asyncio.gather(*(bounded(operation) for operation in operations))

        list_ops = [
            (users[index % len(users)], "GET", f"{org_path}/tickets?limit=50", {})
            for index in range(args.list_requests)
        ]
        await run_wave("list", list_ops)

        detail_count = min(100, args.list_requests)
        detail_ops = [
            (users[index % len(users)], "GET", f"{org_path}/tickets/{(index % max(args.seed_tickets, 1)) + 1}", {})
            for index in range(detail_count)
        ]
        if args.seed_tickets:
            await run_wave("detail", detail_ops)

        me_ops = [
            (users[index % len(users)], "GET", "/v1/me", {})
            for index in range(min(100, args.list_requests))
        ]
        await run_wave("me", me_ops)

        # One write per distinct user avoids exhausting any per-user daily quota.
        create_ops = []
        for index, user_id in enumerate(users):
            payload = {
                "title": f"Concurrent performance ticket {index}",
                "description": "Synthetic write-path benchmark; no real customer data.",
                "priority": "medium",
            }
            create_ops.append((
                user_id, "POST", f"{org_path}/tickets",
                {
                    "json": payload,
                    "headers": {"Idempotency-Key": f"perf-create-{uuid.uuid4()}"},
                },
            ))
        await run_wave("create", create_ops)

    result = {
        "benchmark": "M3 HTTP API + PostgreSQL app_api/RLS local performance smoke",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "database": "disposable local Supabase/PostgreSQL (loopback only)",
        "concurrency": args.concurrency,
        "pool_max_size": args.pool_size,
        "seeded_tickets": args.seed_tickets,
        "jwt": "RS256 signature and claims verified; JWKS key lookup stubbed locally",
        "excluded": ["external Supabase Auth/JWKS network latency", "model inference", "hosted-region network latency"],
        "results": {name: summary(values) for name, values in latencies.items() if values},
        "request_count": sum(len(values) for values in latencies.values()),
        "failures": failures,
        "target": {"p95_ms": args.max_p95_ms, "description": "p95 API overhead excluding model inference"},
    }
    combined = [sample for values in latencies.values() for sample in values]
    result["combined"] = summary(combined)
    result["passed"] = not failures and result["combined"]["p95_ms"] < args.max_p95_ms
    try:
        pool_stats = m3_api._pool()._pool.get_stats()
        result["pool_stats"] = pool_stats
    except Exception:
        result["pool_stats"] = "not exposed by installed psycopg_pool version"

    m3_api.close_pool()
    return result


def main() -> int:
    args = parse_args()
    if args.concurrency < 1 or args.concurrency > 100:
        raise SystemExit("--concurrency must be between 1 and 100")
    if args.pool_size < 1 or args.pool_size > 50:
        raise SystemExit("--pool-size must be between 1 and 50")
    if args.list_requests < args.concurrency:
        raise SystemExit("--list-requests must be at least --concurrency")
    if args.seed_tickets < 1:
        raise SystemExit("--seed-tickets must be positive")

    result = asyncio.run(run_benchmark(args))
    serialized = json.dumps(result, indent=2, sort_keys=True)
    print(serialized)
    args.output.write_text(serialized + "\n", encoding="utf-8")
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
