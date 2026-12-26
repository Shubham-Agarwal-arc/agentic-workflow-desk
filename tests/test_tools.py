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


@pytest.mark.parametrize("priority", ["urgent", "HIGH", "", "critical"])
def test_invalid_priority_is_rejected(priority):
    with pytest.raises(ValueError):
        db.create_ticket("amit", "Laptop issue", priority)


@pytest.mark.parametrize("user,issue", [("", "VPN issue"), ("amit", ""), (" ", "VPN issue")])
def test_empty_required_fields_are_rejected(user, issue):
    with pytest.raises(ValueError):
        db.create_ticket(user, issue)
