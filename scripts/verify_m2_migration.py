"""Preflight and schema assertions for the M2 local Supabase migration."""

from __future__ import annotations

import argparse
import os
from urllib.parse import urlparse

import psycopg
from psycopg.rows import dict_row


BASE_TABLES = (
    "organizations", "profiles", "memberships", "invitations", "conversations", "messages",
    "pending_actions", "tickets", "ticket_comments", "kb_documents", "kb_chunks",
    "idempotency_keys", "audit_events", "usage_daily", "email_outbox",
)
M3_TABLES = ("quota_counters", "user_idempotency_keys", "platform_daily_usage", "platform_token_reservations")
M5_TABLES = ("kb_document_versions",)
M7_TABLES = ("data_lifecycle_requests",)


def connect():
    url = os.getenv("AWD_TEST_DATABASE_URL", "").strip()
    if not url:
        raise SystemExit("AWD_TEST_DATABASE_URL is required")
    if urlparse(url).hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise SystemExit("Refusing to connect to a non-loopback database")
    return psycopg.connect(url, row_factory=dict_row, sslmode="disable")


def preflight_legacy_empty() -> None:
    with connect() as conn:
        for table in ("tickets", "ticket_audit_events"):
            exists = conn.execute(
                "SELECT to_regclass(%s) AS relation", (f"public.{table}",)
            ).fetchone()["relation"]
            if exists is None:
                raise AssertionError(f"Expected legacy table public.{table} before M2")
            count = conn.execute(
                f'SELECT count(*) AS n FROM public."{table}"'
            ).fetchone()["n"]
            if count:
                raise AssertionError(
                    f"Refusing M2 replacement: public.{table} contains {count} rows"
                )
    print("PASS: legacy tickets and audit tables exist and are empty; safe to replace")


def assert_m2_schema() -> None:
    with connect() as conn:
        migrations = conn.execute(
            """SELECT count(*) AS n FROM supabase_migrations.schema_migrations
               WHERE version IN (
                 '20261226144207', '20261226144223',
                 '20270101000100', '20270101000200', '20270101000300',
                 '20270101000400', '20270101000500', '20270101000600', '20270101000700', '20270101000800', '20270101000900', '20270101001000', '20270101001100', '20270101001200'
               )"""
        ).fetchone()["n"]
        if migrations not in (4, 10, 11, 12, 13, 14):
            raise AssertionError(f"Expected the M2-M7 migration chain, found {migrations} migrations")
        tables = BASE_TABLES + (M3_TABLES if migrations >= 10 else ()) + (M5_TABLES if migrations >= 12 else ()) + (M7_TABLES if migrations >= 14 else ())
        relations = conn.execute(
            """SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity,
                      pg_catalog.pg_get_userbyid(c.relowner) AS owner
               FROM pg_catalog.pg_class c
               WHERE c.relnamespace = 'public'::regnamespace
                 AND c.relname = ANY(%s)""",
            (list(tables),),
        ).fetchall()
        by_name = {row["relname"]: row for row in relations}
        if set(by_name) != set(tables):
            raise AssertionError(
                f"Tenant tables missing: {sorted(set(tables) - set(by_name))}"
            )
        for name, row in by_name.items():
            if not row["relrowsecurity"] or not row["relforcerowsecurity"]:
                raise AssertionError(f"RLS/FORCE RLS is not enabled on {name}")
            if row["owner"] == "app_api":
                raise AssertionError(f"app_api must not own table {name}")

        role = conn.execute(
            """SELECT rolsuper, rolbypassrls, rolcanlogin, rolinherit
               FROM pg_catalog.pg_roles WHERE rolname = 'app_api'"""
        ).fetchone()
        if role != {
            "rolsuper": False,
            "rolbypassrls": False,
            "rolcanlogin": True,
            "rolinherit": False,
        }:
            raise AssertionError(f"Unexpected app_api role flags: {role!r}")

        legacy_columns = conn.execute(
            """SELECT column_name FROM information_schema.columns
               WHERE table_schema='public' AND table_name='tickets'"""
        ).fetchall()
        columns = {row["column_name"] for row in legacy_columns}
        if not {"org_id", "requester_id", "number", "version"} <= columns:
            raise AssertionError("tickets is missing required tenant/version columns")
        if "user" in columns or "issue" in columns:
            raise AssertionError("Legacy single-user ticket columns remain")
        audit_target = conn.execute(
            """SELECT data_type FROM information_schema.columns
               WHERE table_schema='public' AND table_name='audit_events'
                 AND column_name='target_id'"""
        ).fetchone()
        if audit_target is None or audit_target["data_type"] != "text":
            raise AssertionError("audit_events.target_id must be plain text")

        for role_name in ("anon", "authenticated"):
            for table in tables:
                allowed = conn.execute(
                    "SELECT has_table_privilege(%s, %s, 'SELECT') AS allowed",
                    (role_name, f"public.{table}"),
                ).fetchone()["allowed"]
                if allowed:
                    raise AssertionError(f"{role_name} has SELECT on {table}")

        if migrations >= 12:
            version_table = conn.execute(
                """SELECT c.relrowsecurity, c.relforcerowsecurity,
                          pg_catalog.pg_get_userbyid(c.relowner) AS owner
                   FROM pg_catalog.pg_class c
                   WHERE c.oid = 'public.kb_document_versions'::regclass"""
            ).fetchone()
            if version_table is None or not version_table["relrowsecurity"] or not version_table["relforcerowsecurity"]:
                raise AssertionError("kb_document_versions must have RLS and FORCE RLS")
            if version_table["owner"] == "app_api":
                raise AssertionError("app_api must not own kb_document_versions")
            for role_name in ("anon", "authenticated"):
                if conn.execute(
                    "SELECT has_table_privilege(%s, 'public.kb_document_versions', 'SELECT') AS allowed",
                    (role_name,),
                ).fetchone()["allowed"]:
                    raise AssertionError(f"{role_name} has SELECT on kb_document_versions")
            for privilege in ("SELECT", "INSERT", "UPDATE"):
                if not conn.execute(
                    "SELECT has_table_privilege('app_api', 'public.kb_document_versions', %s) AS allowed",
                    (privilege,),
                ).fetchone()["allowed"]:
                    raise AssertionError(f"app_api lacks {privilege} on kb_document_versions")
            if conn.execute(
                "SELECT has_table_privilege('app_api', 'public.kb_document_versions', 'DELETE') AS allowed"
            ).fetchone()["allowed"]:
                raise AssertionError("app_api must not DELETE immutable KB version metadata")
            chunk_policy = conn.execute(
                """SELECT pg_catalog.pg_get_expr(polqual, polrelid) AS expression
                   FROM pg_catalog.pg_policy
                   WHERE polrelid = 'public.kb_chunks'::regclass
                     AND polname = 'kb_chunks_read'"""
            ).fetchone()
            expression = (chunk_policy or {}).get("expression", "")
            if "current_version" not in expression or "published" not in expression:
                raise AssertionError("Requester KB chunk policy must restrict to the current published version")
            version_policy = conn.execute(
                """SELECT pg_catalog.pg_get_expr(polqual, polrelid) AS expression
                   FROM pg_catalog.pg_policy
                   WHERE polrelid = 'public.kb_document_versions'::regclass
                     AND polname = 'kb_document_versions_read'"""
            ).fetchone()
            version_expression = (version_policy or {}).get("expression", "")
            if "current_version" not in version_expression or "published" not in version_expression:
                raise AssertionError("Requester KB version metadata policy must restrict to the current published version")
            trigger = conn.execute(
                """SELECT t.tgenabled FROM pg_catalog.pg_trigger t
                   WHERE t.tgrelid = 'public.kb_document_versions'::regclass
                     AND t.tgname = 'kb_document_versions_immutable'
                     AND NOT t.tgisinternal"""
            ).fetchone()
            if trigger is None or trigger["tgenabled"] not in {"O", "A"}:
                raise AssertionError("Immutable KB version transition trigger is missing or disabled")

            indexes = conn.execute(
                """SELECT indexname FROM pg_catalog.pg_indexes
                   WHERE schemaname = 'public'
                     AND indexname IN ('kb_chunks_embedding_hnsw_idx', 'kb_chunks_tsv_gin_idx')"""
            ).fetchall()
            if {row["indexname"] for row in indexes} != {
                "kb_chunks_embedding_hnsw_idx", "kb_chunks_tsv_gin_idx"
            }:
                raise AssertionError("M5 hybrid retrieval indexes are missing")

        if migrations >= 13:
            for privilege in ("INSERT", "UPDATE", "DELETE"):
                if conn.execute(
                    "SELECT has_table_privilege('app_api', 'public.pending_actions', %s) AS allowed",
                    (privilege,),
                ).fetchone()["allowed"]:
                    raise AssertionError(f"app_api unexpectedly has {privilege} on pending_actions")
            for function_name in (
                "app.create_pending_ticket(uuid,jsonb)",
                "app.list_open_pending_ticket_actions(uuid)",
                "app.confirm_pending_ticket(uuid)",
            ):
                if not conn.execute(
                    "SELECT has_function_privilege('app_api', %s, 'EXECUTE') AS allowed",
                    (function_name,),
                ).fetchone()["allowed"]:
                    raise AssertionError(f"app_api cannot execute required M4 function {function_name}")
                function_security = conn.execute(
                    """SELECT p.prosecdef, p.proconfig,
                              pg_catalog.pg_get_userbyid(p.proowner) AS owner
                       FROM pg_catalog.pg_proc p
                       WHERE p.oid = %s::regprocedure""",
                    (function_name,),
                ).fetchone()
                if function_security is None or not function_security["prosecdef"]:
                    raise AssertionError(f"M4 function is not SECURITY DEFINER: {function_name}")
                if function_security["owner"] == "app_api":
                    raise AssertionError(f"app_api must not own M4 function {function_name}")
                if not any(
                    setting in (function_security["proconfig"] or [])
                    for setting in ("search_path=", "search_path=\"\"")
                ):
                    raise AssertionError(f"M4 function must pin an empty search_path: {function_name}")
                for role_name in ("anon", "authenticated"):
                    if conn.execute(
                        "SELECT has_function_privilege(%s, %s, 'EXECUTE') AS allowed",
                        (role_name, function_name),
                    ).fetchone()["allowed"]:
                        raise AssertionError(f"{role_name} can execute privileged M4 function {function_name}")


        if migrations >= 14:
            worker_role = conn.execute(
                """SELECT rolsuper, rolbypassrls, rolcanlogin, rolinherit
                   FROM pg_catalog.pg_roles WHERE rolname = 'app_worker'"""
            ).fetchone()
            if worker_role != {"rolsuper": False, "rolbypassrls": False,
                               "rolcanlogin": True, "rolinherit": False}:
                raise AssertionError(f"Unexpected app_worker role flags: {worker_role!r}")
            for table, privileges in (
                ("data_lifecycle_requests", ("SELECT", "UPDATE")),
                ("email_outbox", ("SELECT", "UPDATE", "DELETE")),
            ):
                for privilege in privileges:
                    if not conn.execute(
                        "SELECT has_table_privilege('app_worker', %s, %s) AS allowed",
                        (f"public.{table}", privilege),
                    ).fetchone()["allowed"]:
                        raise AssertionError(f"app_worker lacks {privilege} on {table}")
            for privilege in ("SELECT", "INSERT", "UPDATE"):
                if not conn.execute(
                    "SELECT has_table_privilege('app_api', 'public.data_lifecycle_requests', %s) AS allowed",
                    (privilege,),
                ).fetchone()["allowed"]:
                    raise AssertionError(f"app_api lacks {privilege} on data_lifecycle_requests")
            if conn.execute(
                "SELECT has_table_privilege('app_api', 'public.data_lifecycle_requests', 'DELETE') AS allowed"
            ).fetchone()["allowed"]:
                raise AssertionError("app_api must not hard-delete lifecycle request records")
            requester_nullable = conn.execute(
                """SELECT is_nullable FROM information_schema.columns
                   WHERE table_schema='public' AND table_name='tickets' AND column_name='requester_id'"""
            ).fetchone()
            if requester_nullable is None or requester_nullable["is_nullable"] != "YES":
                raise AssertionError("tickets.requester_id must be nullable for account-deletion anonymization")
            requester_fk = conn.execute(
                """SELECT pg_catalog.pg_get_constraintdef(oid) AS definition, confdeltype
                   FROM pg_catalog.pg_constraint
                   WHERE conrelid='public.tickets'::regclass
                     AND conname='tickets_org_id_requester_id_fkey'"""
            ).fetchone()
            if requester_fk is None or requester_fk["confdeltype"] != "n" or "requester_id" not in requester_fk["definition"]:
                raise AssertionError("ticket requester FK must SET NULL on membership deletion")
            for function_name in ("app_worker.purge_expired_data()", "app_worker.delete_due_organizations()"):
                security = conn.execute(
                    """SELECT p.prosecdef, p.proconfig,
                              pg_catalog.pg_get_userbyid(p.proowner) AS owner
                       FROM pg_catalog.pg_proc p WHERE p.oid=%s::regprocedure""",
                    (function_name,),
                ).fetchone()
                if security is None or not security["prosecdef"] or security["owner"] == "app_api":
                    raise AssertionError(f"M7 worker function must be SECURITY DEFINER and not owned by app_api: {function_name}")
                if not any(setting in (security["proconfig"] or [])
                           for setting in ("search_path=", 'search_path=""')):
                    raise AssertionError(f"M7 worker function must pin an empty search_path: {function_name}")
                if not conn.execute(
                    "SELECT has_function_privilege('app_worker', %s, 'EXECUTE') AS allowed",
                    (function_name,),
                ).fetchone()["allowed"]:
                    raise AssertionError(f"app_worker cannot execute {function_name}")
                for role_name in ("anon", "authenticated", "app_api"):
                    if conn.execute(
                        "SELECT has_function_privilege(%s, %s, 'EXECUTE') AS allowed",
                        (role_name, function_name),
                    ).fetchone()["allowed"]:
                        raise AssertionError(f"{role_name} can execute privileged M7 function {function_name}")
            for table, policies in (
                ("data_lifecycle_requests", ("data_lifecycle_worker_read", "data_lifecycle_worker_update")),
                ("email_outbox", ("email_outbox_worker_read", "email_outbox_worker_update", "email_outbox_worker_delete")),
            ):
                for policy in policies:
                    exists = conn.execute(
                        """SELECT 1 FROM pg_catalog.pg_policy
                           WHERE polrelid=%s::regclass AND polname=%s""",
                        (f"public.{table}", policy),
                    ).fetchone()
                    if exists is None:
                        raise AssertionError(f"Missing M7 worker policy {policy}")

        if migrations >= 10:
            for table in ("quota_counters", "platform_daily_usage", "platform_token_reservations"):
                for privilege in ("SELECT", "INSERT", "UPDATE", "DELETE"):
                    allowed = conn.execute(
                        "SELECT has_table_privilege('app_api', %s, %s) AS allowed",
                        (f"public.{table}", privilege),
                    ).fetchone()["allowed"]
                    if allowed:
                        raise AssertionError(f"app_api unexpectedly has {privilege} on {table}")
            for privilege in ("SELECT", "INSERT", "UPDATE", "DELETE"):
                if not conn.execute(
                    "SELECT has_table_privilege('app_api', 'public.user_idempotency_keys', %s) AS allowed",
                    (privilege,),
                ).fetchone()["allowed"]:
                    raise AssertionError(f"app_api lacks {privilege} on user_idempotency_keys")
            for function_name in (
                "app.next_ticket_number()", "app.email_for_user(uuid)",
                "app.list_my_memberships()", "app.consume_quota(text,uuid,integer,integer)",
                "app.create_organization(text,text)", "app.accept_invitation(text)",
                "app.reserve_global_token_budget(bigint,bigint)",
                "app.settle_global_token_budget(uuid,bigint)",
                "app.revoke_invitation(uuid)",
            ):
                if not conn.execute(
                    "SELECT has_function_privilege('app_api', %s, 'EXECUTE') AS allowed",
                    (function_name,),
                ).fetchone()["allowed"]:
                    raise AssertionError(f"app_api cannot execute required M3 function {function_name}")

        for privilege in ("UPDATE", "DELETE"):
            allowed = conn.execute(
                "SELECT has_table_privilege('app_api', 'public.audit_events', %s) AS allowed",
                (privilege,),
            ).fetchone()["allowed"]
            if allowed:
                raise AssertionError(f"app_api unexpectedly has {privilege} on audit_events")
        if not conn.execute(
            "SELECT has_table_privilege('app_api', 'public.audit_events', 'INSERT') AS allowed"
        ).fetchone()["allowed"]:
            raise AssertionError("app_api must be allowed to insert audit_events")

        resource_fks = conn.execute(
            """SELECT count(*) AS n FROM pg_catalog.pg_constraint
               WHERE conrelid = 'public.audit_events'::regclass
                 AND contype = 'f'
                 AND (confrelid = 'public.tickets'::regclass
                      OR pg_catalog.pg_get_constraintdef(oid) ILIKE '%target_id%')"""
        ).fetchone()["n"]
        if resource_fks:
            raise AssertionError(
                "audit_events.target_id must remain plain text without a resource foreign key"
            )

        counts = {}
        for table in tables:
            counts[table] = conn.execute(
                f'SELECT count(*) AS n FROM public."{table}"'
            ).fetchone()["n"]
        if any(counts.values()):
            raise AssertionError(f"M2 acceptance DB should be empty before role tests: {counts}")

    print(
        f"PASS: {len(tables)} application tables, RLS + FORCE RLS, app_api role/grants, "
        f"migration chain ({migrations} migrations), audit target, KB version RLS/indexes and clean baseline"
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("preflight-empty", "assert-schema"))
    mode = parser.parse_args().mode
    if mode == "preflight-empty":
        preflight_legacy_empty()
    else:
        assert_m2_schema()


if __name__ == "__main__":
    main()
