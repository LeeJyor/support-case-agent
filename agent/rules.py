"""케이스 분류 규칙 (사람의 업무 판단을 코드로 옮긴 부분).

이 파일이 데모의 핵심이다. 기술 지원 엔지니어가 매일 머릿속으로 하는 판단
("지금 누구 차례인가?", "언제 follow-up 하는가?")을 명시적인 규칙으로 적었다.
LLM은 이 규칙의 결과를 받아 요약, 다음 조치, 메일 초안을 쓴다.

규칙을 바꾸면 tests/eval_rules.py 로 정확도를 다시 측정한다.
"""
from __future__ import annotations

import os
import re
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
# 차례 판단에서 빼는 자동 기록 (시스템 노트, 고객 자동 리마인더, SLA 알림 메일)
NOISE_TYPES = {"system", "auto_reminder", "sla_alert"}
# 개발·엔지니어링 단계를 뜻하는 상태 값 접두어. 이 상태에서는 'Awaiting Customer' 불일치를 따지지 않는다.
# 예: 회사 시스템의 C5_DEV_SCHEDULED, C5_DEV_EVALUATION. 환경 변수 DEV_STATUS_PREFIXES(쉼표 구분)로 바꾼다.
DEV_STATUS_PREFIXES = tuple(p for p in os.environ.get("DEV_STATUS_PREFIXES", "C5_DEV").split(",") if p)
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
    my_last_at: str = ""          # 내가 마지막으로 한 조치 시각 (ISO)
    my_last_action: str = ""      # 그 조치의 종류 (예: 파트너에게 회신)
    my_last_summary: str = ""     # 그 조치 내용 앞부분
    waits: list[dict] = field(default_factory=list)  # 분류와 별개로 아직 답을 못 받은 내 요청


def _parse(ts: str) -> datetime:
    dt = datetime.fromisoformat(ts)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


MY_ACTION_LABELS = {"email_out": "파트너에게 회신", "note_internal": "내부 메모"}


def _my_last(acts: list[dict], me: str) -> tuple[str, str, str]:
    """내가 남긴 마지막 활동: (시각, 종류, 내용 요약)."""
    mine = [a for a in acts if a["author"] == me]
    if not mine:
        return "", "", ""
    a = mine[-1]
    label = MY_ACTION_LABELS.get(a["type"], a["type"])
    if a["type"] == "note_internal" and "@" in a["body"]:
        label = "SME·엔지니어에게 질의"
    body = " ".join(a["body"].split())
    return a["ts"], label, body[:160] + ("…" if len(body) > 160 else "")


MENTION = re.compile(r"@([A-Z][\w.'-]*(?:[ \t]+[A-Z][\w.'-]*){0,3})(?:[ \t]*\([A-Z]{2,5}\))?")
STAFF_REPLY = {"sme_reply", "note_other", "note_internal"}


def pending_waits(acts: list[dict], me: str, now: datetime) -> list[dict]:
    """아직 답을 못 받은 내 요청.
    SME: 내가 @멘션한 내부 노트 뒤에 다른 동료 노트가 없음 / 고객: 내 회신 뒤에 파트너 회신이 없음."""
    waits: list[dict] = []
    q = next((i for i in range(len(acts) - 1, -1, -1)
              if acts[i]["author"] == me and acts[i]["type"] == "note_internal" and "@" in acts[i]["body"]), -1)
    if q >= 0 and not any(a["type"] in STAFF_REPLY and a["author"] != me for a in acts[q + 1:]):
        names = list(dict.fromkeys(m.strip() for m in MENTION.findall(acts[q]["body"])))
        days = (now - _parse(acts[q]["ts"])).total_seconds() / 86400
        waits.append({"who": "SME", "names": [n for n in names if not me.startswith(n)], "since": acts[q]["ts"],
                      "days": round(days, 1), "overdue": days >= INTERNAL_REMIND_DAYS})
    r = next((i for i in range(len(acts) - 1, -1, -1)
              if acts[i]["author"] == me and acts[i]["type"] == "email_out"), -1)
    if r >= 0 and not any(a["type"] == "email_in" for a in acts[r + 1:]):
        days = (now - _parse(acts[r]["ts"])).total_seconds() / 86400
        waits.append({"who": "CUSTOMER", "names": [], "since": acts[r]["ts"],
                      "days": round(days, 1), "overdue": days >= FOLLOW_UP_DAYS})
    return waits


def triage(case: dict, me: str, now: datetime | None = None) -> Triage:
    """케이스 하나를 분류한다. case = 티켓 API의 /cases/{id} 응답."""
    now = now or datetime.now(timezone.utc)
    all_acts = sorted(case.get("activities", []), key=lambda a: a["ts"])
    acts = [a for a in all_acts if a["type"] not in NOISE_TYPES]
    if not acts:
        return Triage(case["id"], "MY_ACTION", "활동 기록이 없음: 첫 응답 필요", 0.0, "-")

    last = acts[-1]
    days = (now - _parse(last["ts"])).total_seconds() / 86400
    flags: list[str] = []
    after_last = [a for a in all_acts if a["ts"] > last["ts"]]
    reminders = sum(a["type"] == "auto_reminder" for a in after_last)
    if reminders:
        flags.append(f"고객 자동 리마인더 {reminders}회 발송됨")
    if any(a["type"] == "sla_alert" for a in after_last):
        flags.append("SLA 경고 알림 발생")

    # 1) 방치: 누구 차례든 오래 움직임이 없으면 우선 드러낸다.
    #    단, 고객 대기 중 시스템이 자동 리마인더를 보내고 있으면 방치가 아니라 '고객 대기'로 둔다.
    if days >= STALE_DAYS and not (last["type"] == "email_out" and reminders):
        bucket, reason = "STALE", f"마지막 활동 후 {days:.0f}일 경과"
    # 2) 마지막 사건이 무엇인지로 '지금 누구 차례인가'를 판단한다.
    elif last["type"] == "email_in":
        if not any(a["type"] == "email_out" for a in acts):
            bucket, reason = "MY_ACTION", "새 케이스: 첫 응답 전"
            if case.get("sla_due_at") and _parse(case["sla_due_at"]) <= now:
                flags.append("첫 응답 SLA 초과")
        else:
            bucket, reason = "MY_ACTION", "고객·파트너가 회신함: 내 차례"
    elif last["type"] == "sme_reply":
        bucket, reason = "MY_ACTION", f"{last['author']} 답변 도착: 고객에게 전달 필요"
    elif last["type"] == "email_out":
        who = "내가" if last["author"] == me else f"{last['author']}이(가)"
        bucket, reason = "WAITING_CUSTOMER", f"{who} 고객에게 회신·요청함"
        if reminders >= 3:
            flags.append(f"고객 무응답 {days:.0f}일, 자동 리마인더 끝남: 종료 또는 직접 연락 결정")
        elif days >= FOLLOW_UP_DAYS and not reminders:
            flags.append(f"고객 무응답 {days:.0f}일: follow-up 필요")
    elif last["type"] == "note_internal" and "@" in last["body"]:
        who = "내가" if last["author"] == me else f"{last['author']}이(가)"
        bucket, reason = "WAITING_INTERNAL", f"{who} SME·엔지니어에게 질의함"
        if days >= INTERNAL_REMIND_DAYS:
            flags.append(f"내부 무응답 {days:.0f}일: 리마인드 필요")
    elif last["type"] == "note_other":
        bucket, reason = "MY_ACTION", f"{last['author']}이(가) 노트를 남김: 내용 확인 필요"
    else:
        bucket, reason = "MY_ACTION", f"마지막 활동({last['type']})을 확인하고 다음 조치 결정"

    # 3) 상태 값 불일치: 고객 대기인데 Assigned, 내 차례인데 Awaiting Customer 등
    expected = EXPECTED_STATUS.get(bucket)
    in_dev = str(case.get("status", "")).startswith(DEV_STATUS_PREFIXES) if DEV_STATUS_PREFIXES else False
    if in_dev and bucket == "WAITING_CUSTOMER":
        reason += " (개발 진행 단계)"
    if expected and case["status"] not in expected and not in_dev:
        flags.append(f"상태 불일치: 현재 '{case['status']}', 'Awaiting Customer'가 맞음")
    if bucket == "MY_ACTION" and case["status"] == "Awaiting Customer":
        flags.append("상태 불일치: 고객이 회신했는데 아직 'Awaiting Customer'")

    # 분류와 겹치지 않는 대기만 남긴다. 내 차례인 케이스는 고객 follow-up 경고를 띄우지 않는다.
    waits = []
    for w in pending_waits(acts, me, now):
        if (w["who"] == "SME" and bucket == "WAITING_INTERNAL") or (w["who"] == "CUSTOMER" and bucket == "WAITING_CUSTOMER"):
            continue
        if w["who"] == "CUSTOMER" and bucket == "MY_ACTION":
            w["overdue"] = False
        waits.append(w)
    return Triage(case["id"], bucket, reason, round(days, 1), last["author"], flags, *_my_last(acts, me), waits=waits)
