"""티켓 시스템 API 클라이언트. 실제 시스템으로 바꿀 때는 이 파일만 고친다."""
from __future__ import annotations

import os

import httpx

TICKET_API_URL = os.environ.get("TICKET_API_URL", "http://localhost:8000")


def list_cases(owner: str | None = None) -> list[dict]:
    params = {"owner": owner} if owner else None
    r = httpx.get(f"{TICKET_API_URL}/cases", params=params, timeout=10)
    r.raise_for_status()
    return r.json()


def get_case(case_id: str) -> dict:
    r = httpx.get(f"{TICKET_API_URL}/cases/{case_id}", timeout=10)
    r.raise_for_status()
    return r.json()
