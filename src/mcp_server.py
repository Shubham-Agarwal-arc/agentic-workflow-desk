"""MCP server exposing ticket operations backed by SQLite."""
from mcp.server.fastmcp import FastMCP
from src import db

mcp = FastMCP("agentic-workflow-desk")


@mcp.tool()
def create_ticket(user: str, issue: str, priority: str = "medium") -> dict:
    """Create a helpdesk ticket. Priority must be low, medium, or high."""
    try:
        return db.create_ticket(user, issue, priority)
    except ValueError as error:
        return {"error": str(error)}


@mcp.tool()
def get_ticket_status(ticket_id: int) -> dict:
    """Get the details and current status of a ticket by its numeric ID."""
    try:
        return db.get_ticket(ticket_id) or {
            "error": f"Ticket {ticket_id} was not found."
        }
    except ValueError as error:
        return {"error": str(error)}


@mcp.tool()
def list_user_tickets(user: str) -> list[dict] | dict:
    """List all helpdesk tickets raised by the specified username."""
    try:
        return db.list_tickets(user)
    except ValueError as error:
        return {"error": str(error)}


if __name__ == "__main__":
    mcp.run(transport="stdio")
