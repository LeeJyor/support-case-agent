"""가짜 티켓 시스템 REST API.

실제 케이스 관리 시스템의 API를 흉내 낸다. 에이전트와 MCP 서버는 이 API만 호출하므로,
나중에 이 부분만 실제 시스템 API로 바꾸면 나머지는 그대로 쓸 수 있다.

실행: uvicorn ticket_api.main:app --port 8000
"""
from __future__ import annotations

import os
import sqlite3
from pathlib import Path

from fastapi import FastAPI, HTTPException

DB_PATH = Path(os.environ.get("CASES_DB", Path(__file__).resolve().parent.parent / "data" / "cases.db"))

app = FastAPI(title="Mock Ticket System", version="0.1.0")


def _connect() -> sqlite3.Connection:
    if not DB_PATH.exists():
        raise HTTPException(503, f"Database not found at {DB_PATH}. Run data/generate_cases.py first.")
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con


@app.get("/health")
def health() -> dict:
    return {"ok": DB_PATH.exists()}


@app.get("/cases")
def list_cases(owner: str | None = None) -> list[dict]:
    """케이스 목록. 정답 라벨(expected_bucket)은 API로 노출하지 않는다."""
    with _connect() as con:
        sql = "SELECT id, subject, account, priority, status, owner, created_at, sla_due_at FROM cases"
        params: tuple = ()
        if owner:
            sql += " WHERE owner = ?"
            params = (owner,)
        return [dict(r) for r in con.execute(sql + " ORDER BY id", params)]


@app.get("/cases/{case_id}")
def get_case(case_id: str) -> dict:
    """케이스 상세와 활동 기록(오래된 순)."""
    with _connect() as con:
        row = con.execute(
            "SELECT id, subject, account, priority, status, owner, created_at, sla_due_at FROM cases WHERE id = ?",
            (case_id,),
        ).fetchone()
        if not row:
            raise HTTPException(404, f"Case {case_id} not found")
        acts = con.execute(
            "SELECT ts, type, author, body FROM activities WHERE case_id = ? ORDER BY ts", (case_id,)
        ).fetchall()
        return {**dict(row), "activities": [dict(a) for a in acts]}
