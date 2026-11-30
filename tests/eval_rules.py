"""분류 규칙 정확도 측정.

합성 데이터의 정답 라벨(expected_bucket)과 rules.triage() 결과를 비교한다.
규칙을 바꿀 때마다 실행해서 정확도가 떨어지지 않았는지 확인한다.

실행: python -m tests.eval_rules
"""
from __future__ import annotations

import sqlite3
import sys
import tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent.rules import triage  # noqa: E402
from data.generate_cases import ME, generate  # noqa: E402


def load_cases(db: Path) -> list[dict]:
    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    cases = []
    for row in con.execute("SELECT * FROM cases WHERE owner = ?", (ME,)):
        acts = con.execute("SELECT ts, type, author, body FROM activities WHERE case_id = ? ORDER BY ts",
                           (row["id"],)).fetchall()
        cases.append({**dict(row), "activities": [dict(a) for a in acts]})
    return cases


def evaluate(now: datetime | None = None) -> tuple[float, list[tuple[str, str, str]]]:
    now = now or datetime.now(timezone.utc)
    with tempfile.TemporaryDirectory() as tmp:
        db = Path(tmp) / "cases.db"
        generate(db, seed=42, now=now)
        cases = load_cases(db)
    misses = []
    for c in cases:
        got = triage(c, ME, now).bucket
        if got != c["expected_bucket"]:
            misses.append((c["id"], c["expected_bucket"], got))
    return 1 - len(misses) / len(cases), misses


if __name__ == "__main__":
    acc, misses = evaluate()
    print(f"accuracy: {acc:.0%}")
    for case_id, want, got in misses:
        print(f"  miss {case_id}: expected {want}, got {got}")
    print(Counter(m[1] for m in misses) or "no misses")
