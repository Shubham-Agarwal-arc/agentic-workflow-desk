"""MCP server exposing user-scoped ticket operations backed by SQLite."""
import os

from mcp.server.fastmcp import FastMCP
from src import db

mcp = FastMCP("agentic-workflow-desk")


def _authenticated_user() -> str:
    """Read the identity supplied by the trusted single-user process launcher."""
    try:
        return db._validated_text(
            os.getenv("HELPDESK_USER", ""), "HELPDESK_USER", db.MAX_USER_LENGTH
        )
    except ValueError as error:
        raise ValueError(
            "Ticket tools are disabled: configure HELPDESK_USER from a trusted "
            "identity source."
        ) from error


@mcp.tool()
def create_ticket(issue: str, priority: str = "medium") -> dict:
    """Create a ticket for the authenticated user."""
    try:
        return db.create_ticket(_authenticated_user(), issue, priority)
    except ValueError as error:
        return {"error": str(error)}


@mcp.tool()
def get_ticket_status(ticket_id: int) -> dict:
    """Get an owned ticket by ID; inaccessible and missing IDs look identical."""
    try:
        ticket = db.get_ticket_for_user(ticket_id, _authenticated_user())
        return ticket or {"error": "Ticket not found or not accessible."}
    except ValueError as error:
        return {"error": str(error)}


@mcp.tool()
def list_user_tickets() -> dict:
    """List tickets belonging to the authenticated user."""
    try:
        return {"tickets": db.list_tickets(_authenticated_user())}
    except ValueError as error:
        return {"error": str(error)}


if __name__ == "__main__":
    mcp.run(transport="stdio")
