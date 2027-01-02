"""Create a disposable local M5 evaluation tenant for CI.

This helper only accepts the workflow's loopback PostgreSQL database. It creates
one temporary owner identity and writes an app_api connection URL plus the
identity UUIDs to GITHUB_ENV for the following M5 seeding/evaluation steps.
"""
from __future__ import annotations

import os
import secrets
import uuid
from urllib.parse import quote, urlsplit, urlunsplit

import psycopg
from psycopg import sql


def main() -> None:
    admin_url = os.getenv("AWD_TEST_DATABASE_URL", "").strip()
    github_env = os.getenv("GITHUB_ENV", "").strip()
    if not admin_url or not github_env:
        raise SystemExit("AWD_TEST_DATABASE_URL and GITHUB_ENV are required.")

    parsed = urlsplit(admin_url)
    if parsed.scheme not in {"postgres", "postgresql"} or parsed.hostname not in {
        "localhost", "127.0.0.1", "::1"
    }:
        raise SystemExit("M5 evaluation refuses non-loopback PostgreSQL databases.")

    actor_id = uuid.uuid4()
    org_id = uuid.uuid4()
    suffix = uuid.uuid4().hex[:12]
    password = secrets.token_urlsafe(32)

    with psycopg.connect(admin_url) as admin:
        role = admin.execute(
            "SELECT 1 FROM pg_roles WHERE rolname = 'app_api'"
        ).fetchone()
        if role is None:
            raise SystemExit("The migrated local database is missing the app_api role.")

        admin.execute(
            sql.SQL("ALTER ROLE app_api PASSWORD {}").format(sql.Literal(password))
        )
        admin.execute(
            """INSERT INTO auth.users
               (id, aud, role, email, email_confirmed_at, created_at, updated_at)
               VALUES (%s, 'authenticated', 'authenticated', %s, now(), now(), now())""",
            (actor_id, f"m5-ci-owner-{suffix}@example.test"),
        )
        admin.execute(
            """INSERT INTO public.organizations(id, name, slug)
               VALUES (%s, 'M5 CI evaluation', %s)""",
            (org_id, f"m5-ci-eval-{suffix}"),
        )
        admin.execute(
            """INSERT INTO public.memberships(org_id, user_id, role, status)
               VALUES (%s, %s, 'owner', 'active')""",
            (org_id, actor_id),
        )

    host = parsed.hostname or "127.0.0.1"
    rendered_host = f"[{host}]" if ":" in host else host
    if parsed.port:
        rendered_host = f"{rendered_host}:{parsed.port}"
    app_url = urlunsplit((
        parsed.scheme,
        f"app_api:{quote(password, safe='')}@{rendered_host}",
        parsed.path,
        parsed.query,
        parsed.fragment,
    ))

    with open(github_env, "a", encoding="utf-8") as env_file:
        env_file.write(f"DATABASE_URL={app_url}\n")
        env_file.write(f"AWD_SAMPLE_USER_ID={actor_id}\n")
        env_file.write(f"AWD_SAMPLE_ORG_ID={org_id}\n")

    print("Created disposable loopback M5 evaluation tenant; credentials remain in runner environment.")


if __name__ == "__main__":
    main()
