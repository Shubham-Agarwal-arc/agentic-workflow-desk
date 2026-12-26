import pytest
from src import db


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


def test_empty_username_is_rejected_when_listing():
    with pytest.raises(ValueError, match="user must not be empty"):
        db.list_tickets(" ")
