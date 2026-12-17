"""티켓 시스템을 MCP 도구로 노출한다.

Claude Desktop이나 Claude Code에 연결하면 "내 케이스 중 고객 대기 건 알려줘"처럼
대화로 케이스를 조회할 수 있다. 읽기 전용 도구만 제공한다.

실행(stdio): python -m mcp_server.server
"""
from __future__ import annotations

from dataclasses import asdict

from mcp.server.mcpserver import MCPServer

from agent import ticket_client
from agent.rules import BUCKETS, triage

server = MCPServer("support-case-tools")


@server.tool()
def list_my_cases(owner: str) -> list[dict]:
    """List support cases owned by the given engineer (id, subject, priority, status)."""
    return ticket_client.list_cases(owner=owner)


@server.tool()
def get_case_activity(case_id: str) -> dict:
    """Get one case with its full activity log (emails, internal notes, SME replies), oldest first."""
    return ticket_client.get_case(case_id)


@server.tool()
def triage_my_cases(owner: str) -> dict:
    """Classify the engineer's cases into: my action today, waiting on customer, and waiting internally
    (SME, engineering or a colleague). Returns each case with the rule-based reason and flags (stale,
    needs check, follow-up due, status mismatch, SLA)."""
    result: dict[str, list[dict]] = {label: [] for label in BUCKETS.values()}
    for c in ticket_client.list_cases(owner=owner):
        t = asdict(triage(ticket_client.get_case(c["id"]), owner))
        result[BUCKETS[t["bucket"]]].append({"id": c["id"], "subject": c["subject"],
                                             "priority": c["priority"], **t})
    return result


if __name__ == "__main__":
    server.run()
