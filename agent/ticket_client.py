"""티켓 데이터 공급원. 실제 시스템으로 바꿀 때는 이 파일만 고친다.

두 가지 방식을 지원한다.
- API 모드(기본): 가짜 티켓 API(ticket_api)를 HTTP로 호출
- 파일 모드: TICKET_SOURCE=file:<경로> 로 지정한 JSON 내보내기 파일을 읽음
  (실제 케이스 시스템에서 내보낸 데이터를 회사 PC 안에서만 처리할 때 사용)

파일 형식(정규화된 스키마):
{
  "owner": "담당자 이름 (activities의 author와 같은 표기)",
  "exported_at": "ISO 시각",
  "cases": [
    {"id", "subject", "account", "priority", "status", "owner",
     "created_at", "sla_due_at"(없으면 null),
     "activities": [{"ts", "type", "author", "body"}]}
  ]
}
activities.type: email_in | email_out | note_internal | sme_reply | note_other
  자동 기록(system | auto_reminder | sla_alert)은 차례 판단에서 빼고 플래그로만 쓴다.
  그 밖의 값은 '확인 필요'로 분류
"""
from __future__ import annotations

import html
import json
import os
from functools import lru_cache
from pathlib import Path

import httpx

TICKET_API_URL = os.environ.get("TICKET_API_URL", "http://localhost:8000")
TICKET_SOURCE = os.environ.get("TICKET_SOURCE", "api")


def _file_path() -> Path | None:
    if TICKET_SOURCE.startswith("file:"):
        return Path(TICKET_SOURCE[len("file:"):]).expanduser()
    return None


@lru_cache(maxsize=4)
def _load_file(path: str, mtime: float) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    for c in data.get("cases", []):
        c["subject"] = html.unescape(c.get("subject") or "")  # 원본 제목의 &gt; 같은 HTML 엔티티 정리
    return data


def _file_data() -> dict:
    p = _file_path()
    if not p.exists():
        raise FileNotFoundError(f"내보내기 파일이 없습니다: {p}")
    return _load_file(str(p), p.stat().st_mtime)


def source_owner() -> str | None:
    """파일 모드일 때 내보내기 파일에 기록된 담당자 이름."""
    return _file_data().get("owner") if _file_path() else None


def list_cases(owner: str | None = None) -> list[dict]:
    if _file_path():
        cases = _file_data()["cases"]
        return [{k: v for k, v in c.items() if k != "activities"}
                for c in cases if not owner or c.get("owner") == owner]
    params = {"owner": owner} if owner else None
    r = httpx.get(f"{TICKET_API_URL}/cases", params=params, timeout=10)
    r.raise_for_status()
    return r.json()


def get_case(case_id: str) -> dict:
    if _file_path():
        for c in _file_data()["cases"]:
            if c["id"] == case_id:
                return c
        raise KeyError(f"Case {case_id} not found in export file")
    r = httpx.get(f"{TICKET_API_URL}/cases/{case_id}", timeout=10)
    r.raise_for_status()
    return r.json()
