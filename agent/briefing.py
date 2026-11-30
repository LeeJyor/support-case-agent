"""담당자의 아침 케이스 브리핑을 만든다.

흐름: 티켓 API에서 내 케이스 조회 → 규칙으로 분류(rules.py) → Claude로 요약·다음 조치·초안 생성(llm.py)
LLM을 끄면(AI_PROVIDER=none) 규칙 결과만으로 브리핑을 만든다.

CLI 실행: python -m agent.briefing --owner "Sora Lee"
"""
from __future__ import annotations

import argparse
import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict

from agent import llm, ticket_client
from agent.rules import BUCKETS, triage

PRIORITY_ORDER = {"P1": 0, "P2": 1, "P3": 2, "P4": 3}


def _analyze(case_id: str, me: str, use_llm: bool) -> dict:
    case = ticket_client.get_case(case_id)
    t = asdict(triage(case, me))
    item = {"case": case, "triage": t, "ai": None, "ai_error": None}
    if use_llm:
        try:
            item["ai"] = llm.analyze_case(case, t)
        except llm.LLMUnavailable as e:
            item["ai_error"] = str(e)
    return item


def build_briefing(me: str, use_llm: bool | None = None) -> dict[str, list[dict]]:
    """버킷별로 정렬된 케이스 목록을 돌려준다."""
    use_llm = llm.enabled() if use_llm is None else use_llm
    ids = [c["id"] for c in ticket_client.list_cases(owner=me)]
    workers = int(os.environ.get("BRIEFING_WORKERS", "4"))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        items = list(pool.map(lambda cid: _analyze(cid, me, use_llm), ids))

    grouped: dict[str, list[dict]] = {b: [] for b in BUCKETS}
    for item in items:
        grouped[item["triage"]["bucket"]].append(item)
    for bucket_items in grouped.values():
        bucket_items.sort(key=lambda i: (PRIORITY_ORDER.get(i["case"]["priority"], 9),
                                         -len(i["triage"]["flags"]), -i["triage"]["days_since_last"]))
    return grouped


def render_text(grouped: dict[str, list[dict]]) -> str:
    lines = []
    for bucket, label in BUCKETS.items():
        items = grouped[bucket]
        lines.append(f"\n## {label} ({len(items)})")
        for i in items:
            c, t, ai = i["case"], i["triage"], i["ai"]
            lines.append(f"- {c['id']} [{c['priority']}] {c['subject']} | 상태 {c['status']} | {t['reason']}")
            if t["my_last_at"]:
                lines.append(f"    내 마지막 조치: {t['my_last_at'][:16].replace('T', ' ')} UTC · {t['my_last_action']} · {t['my_last_summary'][:80]}")
            for f in t["flags"]:
                lines.append(f"    ! {f}")
            if ai:
                lines.append(f"    요약: {ai['summary']}")
                lines.append(f"    다음 조치: {ai['next_action']}")
            elif i["ai_error"]:
                lines.append(f"    (AI 분석 실패: {i['ai_error']})")
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--owner", default=None, help="기본값: 내보내기 파일의 담당자, 없으면 CASE_OWNER")
    parser.add_argument("--no-llm", action="store_true", help="규칙 기반 결과만 출력")
    args = parser.parse_args()
    owner = args.owner or ticket_client.source_owner() or os.environ.get("CASE_OWNER", "Sora Lee")
    print(render_text(build_briefing(owner, use_llm=False if args.no_llm else None)))
