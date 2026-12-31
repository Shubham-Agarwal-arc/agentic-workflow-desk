"""M1 migration verifier for a disposable loopback Supabase/PostgreSQL database."""
from __future__ import annotations

import argparse
import os
from urllib.parse import urlparse

import psycopg


def connect():
    url = os.getenv("AWD_TEST_DATABASE_URL", "").strip()
    if not url:
        raise SystemExit("AWD_TEST_DATABASE_URL is required")
    host = urlparse(url).hostname
    if host not in {"localhost", "127.0.0.1", "::1"}:
        raise SystemExit("Refusing to connect to a non-loopback database")
    return psycopg.connect(url, sslmode="disable")


def reproduce_legacy_fk() -> None:
    # Seed one valid ticket and its historical audit event before testing the
    # missing-resource case. This record must survive the forward migration.
    with connect() as connection:
        ticket_id = connection.execute(
            """INSERT INTO public.tickets("user", issue)
               VALUES ('m1-history-preservation', 'pre-migration ticket')
               RETURNING id"""
        ).fetchone()[0]
        connection.execute(
            """INSERT INTO public.ticket_audit_events(action, subject, ticket_id)
               VALUES ('created', 'm1-history-preservation', %s)""",
            (ticket_id,),
        )

    try:
        with connect() as connection:
            connection.execute(
                """INSERT INTO public.ticket_audit_events(action, subject, ticket_id)
                   VALUES ('read_requested', 'm1-legacy-reproduction', %s)""",
                (9223372036854775807,),
            )
    except psycopg.errors.ForeignKeyViolation:
        print("PASS: reproduced the legacy audit foreign-key rejection")
    else:
        raise AssertionError("Legacy audit FK unexpectedly accepted a missing ticket ID")


def assert_migrated_schema() -> None:
    with connect() as connection:
        columns = connection.execute(
            """SELECT column_name, data_type
               FROM information_schema.columns
               WHERE table_schema = 'public'
                 AND table_name = 'ticket_audit_events'"""
        ).fetchall()
        column_types = {name: data_type for name, data_type in columns}
        if column_types.get("target_id") != "text":
            raise AssertionError(f"Expected target_id text, got {column_types.get('target_id')!r}")
        if "ticket_id" in column_types:
            raise AssertionError("Legacy ticket_id FK column still exists")

        foreign_keys = connection.execute(
            """SELECT count(*)
               FROM pg_constraint
               WHERE conrelid = 'public.ticket_audit_events'::regclass
                 AND contype = 'f'"""
        ).fetchone()[0]
        if foreign_keys != 0:
            raise AssertionError(f"Expected no audit resource FKs, found {foreign_keys}")

        target_index = connection.execute(
            """SELECT 1 FROM pg_indexes
               WHERE schemaname = 'public'
                 AND indexname = 'ticket_audit_events_target_id_idx'"""
        ).fetchone()
        if target_index is None:
            raise AssertionError("ticket_audit_events_target_id_idx is missing")

        rls = connection.execute(
            """SELECT relrowsecurity FROM pg_class
               WHERE oid = 'public.ticket_audit_events'::regclass"""
        ).fetchone()
        if rls is None or not rls[0]:
            raise AssertionError("RLS is not enabled on ticket_audit_events")

        migration_count = connection.execute(
            """SELECT count(*) FROM supabase_migrations.schema_migrations
               WHERE version IN ('20261226144207', '20261226144223', '20270101000100')"""
        ).fetchone()[0]
        if migration_count != 3:
            raise AssertionError(f"Expected 3 tracked migrations, found {migration_count}")

        history = connection.execute(
            """SELECT target_id FROM public.ticket_audit_events
               WHERE action = 'created' AND subject = 'm1-history-preservation'"""
        ).fetchone()
        ticket_id = connection.execute(
            """SELECT id::text FROM public.tickets
               WHERE "user" = 'm1-history-preservation'"""
        ).fetchone()
        if history is None or ticket_id is None or history[0] != ticket_id[0]:
            raise AssertionError("Pre-migration audit history was not backfilled to target_id")

    print("PASS: target_id type, FK removal, index, RLS, migration ledger, and audit backfill")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("reproduce-legacy", "assert-migrated"))
    args = parser.parse_args()
    if args.mode == "reproduce-legacy":
        reproduce_legacy_fk()
    else:
        assert_migrated_schema()


if __name__ == "__main__":
    main()
