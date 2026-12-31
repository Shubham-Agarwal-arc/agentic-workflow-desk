"""Bounded PostgreSQL pool with transaction-local tenant identity.

The pool is deliberately separate from the legacy single-user ticket adapter.
M3 services use transaction() so identity is set on every checkout and is
cleared by PostgreSQL at transaction end, even when a pooled connection is
reused for another request.
"""
from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator
from uuid import UUID


class TenantConnectionPool:
    """A bounded psycopg pool that binds verified user/org context per transaction."""

    def __init__(
        self,
        connection_string: str,
        *,
        min_size: int = 1,
        max_size: int = 10,
        timeout: float = 5.0,
        sslmode: str = "require",
    ) -> None:
        if not isinstance(connection_string, str) or not connection_string.strip():
            raise ValueError("A PostgreSQL connection string is required")
        if isinstance(min_size, bool) or not isinstance(min_size, int) or min_size < 1:
            raise ValueError("min_size must be a positive integer")
        if isinstance(max_size, bool) or not isinstance(max_size, int) or max_size < min_size:
            raise ValueError("max_size must be an integer greater than or equal to min_size")
        if max_size > 50:
            raise ValueError("max_size must not exceed the configured safety ceiling of 50")
        if not isinstance(timeout, (int, float)) or timeout <= 0 or timeout > 60:
            raise ValueError("timeout must be between 0 and 60 seconds")
        if sslmode not in {"require", "verify-ca", "verify-full", "disable"}:
            raise ValueError("Unsupported PostgreSQL SSL mode")

        try:
            from psycopg.rows import dict_row
            from psycopg.conninfo import conninfo_to_dict, make_conninfo
            from psycopg_pool import ConnectionPool
        except ImportError as error:
            raise RuntimeError(
                "Tenant PostgreSQL pooling requires psycopg and psycopg-pool; "
                "install requirements.supabase.txt"
            ) from error

        try:
            conninfo_options = conninfo_to_dict(connection_string)
        except Exception as error:
            raise ValueError(
                "A valid PostgreSQL URL or libpq connection string is required"
            ) from error

        if sslmode == "disable":
            host_value = conninfo_options.get("host") or conninfo_options.get("hostaddr") or ""
            hosts = [part.strip() for part in host_value.split(",") if part.strip()]
            if not hosts or any(host not in {"localhost", "127.0.0.1", "::1"} for host in hosts):
                raise ValueError(
                    "SSL may only be disabled for loopback PostgreSQL test databases"
                )

        self._pool = ConnectionPool(
            conninfo=make_conninfo(
                connection_string,
                sslmode=sslmode,
                connect_timeout=5,
            ),
            min_size=min_size,
            max_size=max_size,
            timeout=float(timeout),
            kwargs={"row_factory": dict_row},
            configure=self._configure_connection,
            open=True,
        )

    @staticmethod
    def _configure_connection(connection) -> None:
        # Required for Supabase transaction pooling: prepared statements are
        # not guaranteed to stay on the same server connection.
        connection.prepare_threshold = None

    @contextmanager
    def transaction(self, user_id: UUID | str, org_id: UUID | str | None) -> Iterator:
        """Yield a pooled connection with identity bound for this transaction."""
        try:
            actor = UUID(str(user_id))
            organization = "" if org_id is None else str(UUID(str(org_id)))
        except (TypeError, ValueError, AttributeError) as error:
            raise ValueError("user_id and org_id must be valid UUIDs") from error

        # ConnectionPool.connection() owns the transaction lifecycle: it commits
        # on success and rolls back on errors before returning the connection.
        with self._pool.connection() as connection:
            connection.execute(
                """SELECT set_config('app.user_id', %s, true),
                          set_config('app.org_id', %s, true)""",
                (str(actor), organization),
            )
            yield connection

    def check_connection(self) -> None:
        with self._pool.connection() as connection:
            connection.execute("SELECT 1").fetchone()

    def close(self) -> None:
        self._pool.close()

    def __enter__(self) -> "TenantConnectionPool":
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.close()
