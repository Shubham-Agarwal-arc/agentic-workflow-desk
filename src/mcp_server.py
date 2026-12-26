"""MCP ticket tools. Caller identity is supplied by the trusted graph boundary."""
from mcp.server.fastmcp import FastMCP
from src import db

mcp = FastMCP("agentic-workflow-desk")


def _user(value: str) -> str:
    return db._validated_text(value, "user", db.MAX_USER_LENGTH)


@mcp.tool()
def create_ticket(user: str, issue: str, priority: str = "medium") -> dict:
    """Create a ticket for the authenticated caller."""
    try:
        return db.create_ticket(_user(user), issue, priority)
    except ValueError as error:
        return {"error": str(error)}


@mcp.tool()
def get_ticket_status(user: str, ticket_id: int) -> dict:
    """Get a ticket owned by the authenticated caller."""
    try:
        ticket = db.get_ticket_for_user(ticket_id, _user(user))
        return ticket or {"error": "Ticket not found or not accessible."}
    except ValueError as error:
        return {"error": str(error)}


@mcp.tool()
def list_user_tickets(user: str) -> dict:
    """List tickets owned by the authenticated caller."""
    try:
        return {"tickets": db.list_tickets(_user(user))}
    except ValueError as error:
        return {"error": str(error)}


if __name__ == "__main__":
    mcp.run(transport="stdio")
