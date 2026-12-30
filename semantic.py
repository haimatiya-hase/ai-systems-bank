"""MCP process receives only an expiring user capability via stdio environment."""

import os, requests, time, json
from mcp.server.fastmcp import FastMCP

server = FastMCP("Bank3")
URL = "http://127.0.0.1:14001/cubejs-api/v1/"


def cube(method, token, query=None):
    for _ in range(45):
        r = requests.request(
            "POST" if query else "GET",
            URL + method,
            headers={"Authorization": "Bearer " + token},
            json={"query": query, "renewQuery": True} if query else None,
            timeout=60,
        )
        obj = r.json()
        if obj.get("error") == "Continue wait":
            time.sleep(0.5)
            continue
        if not r.ok or "error" in obj:
            raise PermissionError(str(obj.get("error", "Access denied"))[:160])
        return obj
    raise TimeoutError("Cube timeout")


@server.tool()
def list_trays() -> list[str]:
    """List public views for the authenticated principal."""
    return [x["name"] for x in cube("meta", os.environ["CAPABILITY"])["cubes"]]


@server.tool()
def describe_tray(view: str) -> dict:
    """Business fields, units and measures."""
    return next(
        x for x in cube("meta", os.environ["CAPABILITY"])["cubes"] if x["name"] == view
    )


REPORTS = {
    "customers": ("Customers", "customer_id branch_id representative_id", ""),
    "closures": ("Service", "representative_id", "closed_count open_count pending_approval_count"),
    "quality": (
        "ServiceQuality",
        "service_id evaluation_version",
        "quality satisfaction sla documentation points",
    ),
    "league": (
        "TeamLeague",
        "team_id",
        "standing league_score completion_rate approved_cases",
    ),
    "change": ("TeamLeague", "team_id", "round_two_gain league_score"),
    "events": ("ServiceEvents", "event_id event_type event_version service_id", ""),
    "representatives": (
        "Representatives",
        "representative_id",
        "service_count completed average_score completion_rate on_target standing",
    ),
}


def report(name):
    view, d, m = REPORTS[name]
    return dict(
        dimensions=[view + "." + x for x in d.split()],
        measures=[view + "." + x for x in m.split()],
        limit=200,
    )


@server.tool()
def query_tray(report_name: str) -> dict:
    """Run one scoped report: customers, closures, quality, league, change, events, representatives."""
    q = report(report_name)
    return dict(query=q, rows=cube("load", os.environ["CAPABILITY"], q)["data"])


if __name__ == "__main__":
    server.run(transport="stdio")
