"""케이스 분류 규칙 (사람의 업무 판단을 코드로 옮긴 부분).

이 파일이 데모의 핵심이다. 기술 지원 엔지니어가 매일 머릿속으로 하는 판단
("지금 누구 차례인가?", "언제 follow-up 하는가?")을 명시적인 규칙으로 적었다.
LLM은 이 규칙의 결과를 받아 요약, 다음 조치, 메일 초안을 쓴다.

규칙을 바꾸면 tests/eval_rules.py 로 정확도를 다시 측정한다.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

# ---- 조정 가능한 기준값 (팀 운영 방식에 맞게 바꾼다) ----
STALE_DAYS = 7               # 마지막 활동 후 이 일수가 지나면 '방치'
FOLLOW_UP_DAYS = 3           # 고객 무응답이 이 일수를 넘으면 follow-up 제안
INTERNAL_REMIND_DAYS = 1     # SME/엔지니어 무응답이 이 일수를 넘으면 리마인드 제안

BUCKETS = {
    "MY_ACTION": "오늘 내가 처리할 것",
    "WAITING_CUSTOMER": "고객·파트너 대기",
    "WAITING_INTERNAL": "SME·엔지니어 대기",
    "STALE": "오래 방치됨",
}
# 상태 값이 실제 상황과 맞는지 확인할 때 쓰는 기대 상태
EXPECTED_STATUS = {"WAITING_CUSTOMER": {"Awaiting Customer"}}


@dataclass
class Triage:
    case_id: str
    bucket: str
    reason: str
    days_since_last: float
    last_actor: str
    flags: list[str] = field(default_factory=list)


def _parse(ts: str) -> datetime:
    dt = datetime.fromisoformat(ts)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def triage(case: dict, me: str, now: datetime | None = None) -> Triage:
    """케이스 하나를 분류한다. case = 티켓 API의 /cases/{id} 응답."""
    now = now or datetime.now(timezone.utc)
    acts = sorted(case.get("activities", []), key=lambda a: a["ts"])
    if not acts:
        return Triage(case["id"], "MY_ACTION", "활동 기록이 없음: 첫 응답 필요", 0.0, "-")

    last = acts[-1]
    days = (now - _parse(last["ts"])).total_seconds() / 86400
    flags: list[str] = []

    # 1) 방치: 누구 차례든 오래 움직임이 없으면 우선 드러낸다.
    if days >= STALE_DAYS:
        bucket, reason = "STALE", f"마지막 활동 후 {days:.0f}일 경과"
    # 2) 마지막 사건이 무엇인지로 '지금 누구 차례인가'를 판단한다.
    elif last["type"] == "email_in":
        if not any(a["type"] == "email_out" for a in acts):
            bucket, reason = "MY_ACTION", "새 케이스: 첫 응답 전"
            if _parse(case["sla_due_at"]) <= now:
                flags.append("첫 응답 SLA 초과")
        else:
            bucket, reason = "MY_ACTION", "고객·파트너가 회신함: 내 차례"
    elif last["type"] == "sme_reply":
        bucket, reason = "MY_ACTION", f"{last['author']} 답변 도착: 고객에게 전달 필요"
    elif last["type"] == "email_out" and last["author"] == me:
        bucket, reason = "WAITING_CUSTOMER", "내가 고객에게 회신·요청함"
        if days >= FOLLOW_UP_DAYS:
            flags.append(f"고객 무응답 {days:.0f}일: follow-up 필요")
    elif last["type"] == "note_internal" and last["author"] == me and "@" in last["body"]:
        bucket, reason = "WAITING_INTERNAL", "SME·엔지니어에게 질의함"
        if days >= INTERNAL_REMIND_DAYS:
            flags.append(f"내부 무응답 {days:.0f}일: 리마인드 필요")
    else:
        bucket, reason = "MY_ACTION", f"마지막 활동({last['type']})을 확인하고 다음 조치 결정"

    # 3) 상태 값 불일치: 고객 대기인데 Assigned, 내 차례인데 Awaiting Customer 등
    expected = EXPECTED_STATUS.get(bucket)
    if expected and case["status"] not in expected:
        flags.append(f"상태 불일치: 현재 '{case['status']}', 'Awaiting Customer'가 맞음")
    if bucket == "MY_ACTION" and case["status"] == "Awaiting Customer":
        flags.append("상태 불일치: 고객이 회신했는데 아직 'Awaiting Customer'")

    return Triage(case["id"], bucket, reason, round(days, 1), last["author"], flags)
