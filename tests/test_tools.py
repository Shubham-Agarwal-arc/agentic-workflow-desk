import pytest
import sqlite3
from src import db, mcp_server


@pytest.fixture(autouse=True)
def isolated_database(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "tickets.sqlite3")


def test_create_and_get_ticket():
    ticket = db.create_ticket("amit", "VPN not connecting", "high")
    stored = db.get_ticket(ticket["id"])
    assert stored["priority"] == "high"
    assert stored["status"] == "open"
    assert stored["issue"] == "VPN not connecting"


def test_missing_ticket_returns_none():
    assert db.get_ticket(999) is None


def test_ticket_lookup_is_scoped_to_owner():
    ticket = db.create_ticket("amit", "VPN issue")
    assert db.get_ticket_for_user(ticket["id"], "amit") == ticket
    assert db.get_ticket_for_user(ticket["id"], "riya") is None


def test_list_tickets_is_scoped_to_user():
    db.create_ticket("amit", "VPN issue")
    db.create_ticket("riya", "Email issue")
    assert len(db.list_tickets("amit")) == 1


def test_ticket_mutations_and_reads_are_audited():
    ticket = db.create_ticket("amit", "VPN issue")
    db.get_ticket(ticket["id"])
    db.list_tickets("amit")

    assert [event["action"] for event in db.list_audit_events()] == [
        "created",
        "read_requested",
        "listed",
    ]


@pytest.mark.parametrize("priority", ["urgent", "HIGH", "", "critical", None])
def test_invalid_priority_is_rejected(priority):
    with pytest.raises(ValueError):
        db.create_ticket("amit", "Laptop issue", priority)


@pytest.mark.parametrize(
    "user,issue",
    [("", "VPN issue"), ("amit", ""), (" ", "VPN issue"), (None, "VPN issue")],
)
def test_empty_required_fields_are_rejected(user, issue):
    with pytest.raises(ValueError):
        db.create_ticket(user, issue)


def test_oversized_ticket_inputs_are_rejected():
    with pytest.raises(ValueError, match="user must be at most"):
        db.create_ticket("u" * (db.MAX_USER_LENGTH + 1), "VPN issue")
    with pytest.raises(ValueError, match="issue must be at most"):
        db.create_ticket("amit", "x" * (db.MAX_ISSUE_LENGTH + 1))


@pytest.mark.parametrize("ticket_id", [0, -1, True, "1"])
def test_invalid_ticket_id_is_rejected(ticket_id):
    with pytest.raises(ValueError, match="positive integer"):
        db.get_ticket(ticket_id)


def test_mcp_tools_require_explicit_caller_identity():
    assert "error" in mcp_server.create_ticket("", "VPN issue")
    assert "error" in mcp_server.get_ticket_status("", 1)
    assert "error" in mcp_server.list_user_tickets("")


def test_mcp_tools_scope_to_explicit_caller_identity():
    ticket = mcp_server.create_ticket("amit", "VPN issue", "high")
    assert ticket["user"] == "amit"
    assert mcp_server.get_ticket_status("amit", ticket["id"])["id"] == ticket["id"]
    other = db.create_ticket("riya", "Private issue")
    assert "error" in mcp_server.get_ticket_status("amit", other["id"])
    tickets = mcp_server.list_user_tickets("amit")["tickets"]
    assert len(tickets) == 1
    assert {item["user"] for item in tickets} == {"amit"}


def test_empty_username_is_rejected_when_listing():
    with pytest.raises(ValueError, match="user must not be empty"):
        db.list_tickets(" ")



def test_missing_ticket_lookup_is_audited_without_a_ticket_foreign_key():
    assert db.get_ticket_for_user(999_991, "missing-user") is None

    events = db.list_audit_events()
    assert events[-1]["action"] == "read_requested"
    assert events[-1]["subject"] == "missing-user"
    assert events[-1]["target_id"] == "999991"
    assert "ticket_id" not in events[-1]


def test_legacy_sqlite_foreign_key_failure_is_reproduced_and_migrated():
    # Recreate the previous SQLite schema with FK enforcement enabled. The old
    # audit insert cannot record an ID that does not exist in tickets.
    with sqlite3.connect(db.DB_PATH) as legacy:
        legacy.execute("PRAGMA foreign_keys = ON")
        legacy.executescript(
            """
            CREATE TABLE tickets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user TEXT NOT NULL,
                issue TEXT NOT NULL,
                priority TEXT NOT NULL DEFAULT 'medium',
                status TEXT NOT NULL DEFAULT 'open',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE ticket_audit_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                action TEXT NOT NULL,
                subject TEXT NOT NULL,
                ticket_id INTEGER REFERENCES tickets(id) ON DELETE SET NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            INSERT INTO tickets(user, issue) VALUES ('legacy-user', 'legacy issue');
            INSERT INTO ticket_audit_events(action, subject, ticket_id)
                VALUES ('created', 'legacy-user', 1);
            """
        )
        with pytest.raises(sqlite3.IntegrityError):
            legacy.execute(
                """INSERT INTO ticket_audit_events(action, subject, ticket_id)
                   VALUES ('read_requested', 'missing-user', 999991)"""
            )
        legacy.commit()

    # Opening through the repository migrates the legacy table and the missing
    # lookup now returns a safe not-found result while preserving the audit.
    assert db.get_ticket_for_user(999_991, "missing-user") is None
    with db.conn() as connection:
        columns = {
            row["name"] for row in connection.execute(
                "PRAGMA table_info(ticket_audit_events)"
            ).fetchall()
        }
        assert "target_id" in columns
        assert "ticket_id" not in columns
        assert connection.execute(
            "PRAGMA foreign_key_list(ticket_audit_events)"
        ).fetchall() == []
        events = connection.execute(
            """SELECT action, subject, target_id
               FROM ticket_audit_events ORDER BY id"""
        ).fetchall()

    assert [(row["action"], row["subject"], row["target_id"]) for row in events] == [
        ("created", "legacy-user", "1"),
        ("read_requested", "missing-user", "999991"),
    ]



def test_sqlite_ticket_insert_rolls_back_when_audit_write_fails():
    with db.conn() as connection:
        connection.execute(
            """CREATE TRIGGER reject_created_audit
               BEFORE INSERT ON ticket_audit_events
               WHEN NEW.action = 'created'
               BEGIN
                 SELECT RAISE(ABORT, 'simulated audit write failure');
               END"""
        )

    try:
        with pytest.raises(sqlite3.IntegrityError, match="simulated audit write failure"):
            db.create_ticket("rollback-user", "must not be committed")

        with db.conn() as connection:
            count = connection.execute(
                "SELECT count(*) FROM tickets WHERE user = ?",
                ("rollback-user",),
            ).fetchone()[0]
            assert count == 0
            connection.execute("DROP TRIGGER reject_created_audit")
    finally:
        with db.conn() as connection:
            connection.execute("DROP TRIGGER IF EXISTS reject_created_audit")



def test_legacy_sqlite_migration_rolls_back_schema_changes_on_copy_failure():
    with sqlite3.connect(db.DB_PATH) as legacy:
        legacy.execute("PRAGMA foreign_keys = ON")
        legacy.executescript(
            """
            CREATE TABLE tickets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user TEXT NOT NULL,
                issue TEXT NOT NULL,
                priority TEXT NOT NULL DEFAULT 'medium',
                status TEXT NOT NULL DEFAULT 'open',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            -- Deliberately malformed legacy audit schema: the migration's copy
            -- will fail after the replacement table has been created.
            CREATE TABLE ticket_audit_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                action TEXT NOT NULL,
                subject TEXT NOT NULL,
                ticket_id INTEGER REFERENCES tickets(id) ON DELETE SET NULL
            );
            INSERT INTO tickets(user, issue) VALUES ('legacy-user', 'legacy issue');
            INSERT INTO ticket_audit_events(action, subject, ticket_id)
                VALUES ('created', 'legacy-user', 1);
            """
        )

    with pytest.raises(sqlite3.OperationalError, match="created_at"):
        db.get_ticket_for_user(1, "legacy-user")

    with sqlite3.connect(db.DB_PATH) as legacy:
        columns = {
            row[1] for row in legacy.execute(
                "PRAGMA table_info(ticket_audit_events)"
            ).fetchall()
        }
        replacement_exists = legacy.execute(
            """SELECT 1 FROM sqlite_master
               WHERE type = 'table' AND name = 'ticket_audit_events_new'"""
        ).fetchone()

    assert "ticket_id" in columns
    assert "target_id" not in columns
    assert replacement_exists is None
