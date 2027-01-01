"""Scheduled M7 retention and deletion worker.

Run with M7_WORKER_DATABASE_URL and, for account deletion, SUPABASE_SERVICE_ROLE_KEY.
The worker is intentionally separate from the web process and uses a least-privilege
app_worker database role. No scheduler or credentials are configured by this module.
"""
from __future__ import annotations

import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def _required(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"{name} must be configured")
    return value


def _delete_auth_user(base_url: str, service_key: str, user_id: str) -> None:
    request = Request(
        f"{base_url.rstrip('/')}/auth/v1/admin/users/{user_id}",
        headers={
            "apikey": service_key,
            "Authorization": f"Bearer {service_key}",
            "Accept": "application/json",
        },
        method="DELETE",
    )
    try:
        with urlopen(request, timeout=10) as response:
            if response.status not in (200, 204):
                raise RuntimeError("auth_delete_unexpected_status")
    except HTTPError as error:
        if error.code == 404:
            return
        raise RuntimeError(f"auth_delete_http_{error.code}") from error
    except (URLError, TimeoutError, OSError) as error:
        raise RuntimeError("auth_delete_unavailable") from error


def run_worker() -> dict[str, int]:
    import psycopg
    from psycopg.rows import dict_row

    database_url = _required("M7_WORKER_DATABASE_URL")
    base_url = _required("SUPABASE_URL")
    service_key = _required("SUPABASE_SERVICE_ROLE_KEY")
    result = {"conversations_deleted": 0, "audit_events_deleted": 0,
              "organizations_deleted": 0, "accounts_deleted": 0, "accounts_failed": 0}

    with psycopg.connect(database_url, row_factory=dict_row) as conn:
        purged = conn.execute(
            "SELECT * FROM app_worker.purge_expired_data()"
        ).fetchone()
        result["conversations_deleted"] = purged["conversations_deleted"]
        result["audit_events_deleted"] = purged["audit_events_deleted"]
        result["organizations_deleted"] = conn.execute(
            "SELECT app_worker.delete_due_organizations() AS count"
        ).fetchone()["count"]

    with psycopg.connect(database_url, row_factory=dict_row) as conn:
        due = conn.execute(
            """SELECT id, target_user_id
               FROM public.data_lifecycle_requests
               WHERE kind = 'account_delete'
                 AND status IN ('pending', 'failed')
                 AND scheduled_for <= now()
               ORDER BY scheduled_for, id
               LIMIT 50
               FOR UPDATE SKIP LOCKED"""
        ).fetchall()
        for row in due:
            owner = conn.execute(
                """SELECT 1 FROM public.memberships
                   WHERE user_id = %s AND role = 'owner' AND status = 'active'
                   LIMIT 1""",
                (row["target_user_id"],),
            ).fetchone()
            if owner:
                conn.execute(
                    """UPDATE public.data_lifecycle_requests
                       SET status = 'failed', last_error_code = 'owner_transfer_required',
                           updated_at = now()
                       WHERE id = %s""",
                    (row["id"],),
                )
                result["accounts_failed"] += 1
                continue
            conn.execute(
                """UPDATE public.data_lifecycle_requests
                   SET status = 'processing', last_error_code = NULL, updated_at = now()
                   WHERE id = %s""",
                (row["id"],),
            )
            try:
                _delete_auth_user(base_url, service_key, str(row["target_user_id"]))
            except RuntimeError as error:
                conn.execute(
                    """UPDATE public.data_lifecycle_requests
                       SET status = 'failed', last_error_code = %s, updated_at = now()
                       WHERE id = %s""",
                    (str(error)[:80], row["id"]),
                )
                result["accounts_failed"] += 1
            else:
                conn.execute(
                    """UPDATE public.data_lifecycle_requests
                       SET status = 'completed', completed_at = now(),
                           last_error_code = NULL, updated_at = now()
                       WHERE id = %s""",
                    (row["id"],),
                )
                result["accounts_deleted"] += 1
    return result


if __name__ == "__main__":
    print(json.dumps(run_worker(), sort_keys=True))
