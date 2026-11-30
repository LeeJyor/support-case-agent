"""새 케이스 알림: 팀 리스트에서 아직 확인하지 않은 케이스를 찾는다.

내보내기 파일의 team_cases(팀 리스트 전체 목록)를 '이미 본 케이스' 파일과 비교한다.
- 처음 실행하면 기존 케이스를 전부 '본 것'으로 기록하고, 최근 FIRST_RUN_HOURS 안에 생긴 것만 새 케이스로 보여 준다.
- 화면에서 '확인함'을 누르면 그 케이스들을 본 것으로 기록한다.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

FIRST_RUN_HOURS = 24


def seen_path() -> Path:
    default = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share") / "support-case-agent" / "seen.txt"
    return Path(os.environ.get("SEEN_FILE", default)).expanduser()


def load_seen(path: Path | None = None) -> set[str] | None:
    """본 케이스 번호 집합. 파일이 없으면 None(첫 실행)."""
    p = path or seen_path()
    if not p.exists():
        return None
    return {line.strip() for line in p.read_text(encoding="utf-8").splitlines() if line.strip()}


def mark_seen(ids: list[str], path: Path | None = None) -> None:
    p = path or seen_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    seen = load_seen(p) or set()
    new = [i for i in ids if i not in seen]
    with p.open("a", encoding="utf-8") as f:
        for i in new:
            f.write(i + "\n")


def _created(c: dict) -> datetime:
    dt = datetime.fromisoformat(str(c.get("created_at", "1970-01-01")).replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def find_new(team_cases: list[dict], path: Path | None = None, now: datetime | None = None) -> list[dict]:
    """아직 확인하지 않은 케이스를 최신순으로 돌려준다. 첫 실행이면 기준선을 기록한다."""
    if not team_cases:
        return []
    p = path or seen_path()
    seen = load_seen(p)
    if seen is None:
        now = now or datetime.now(timezone.utc)
        recent = [c for c in team_cases if now - _created(c) <= timedelta(hours=FIRST_RUN_HOURS)]
        mark_seen([c["id"] for c in team_cases if c not in recent], p)
        if not recent:
            p.touch()
        new = recent
    else:
        new = [c for c in team_cases if c["id"] not in seen]
    return sorted(new, key=_created, reverse=True)
