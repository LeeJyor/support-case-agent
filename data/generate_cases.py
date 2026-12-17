"""합성(가짜) 지원 케이스 데이터를 만든다.

실제 회사 데이터는 쓰지 않는다. 기술 지원 현장에서 자주 보는 패턴
(고객 회신 대기, SME 답변 대기, 고객이 답했는데 내가 놓친 건, 방치된 건, 개발 단계,
동료가 처리 중인 건)을
시나리오로 만들어 SQLite에 저장한다.

각 케이스에는 사람이 붙인 정답 라벨(expected_bucket)이 들어 있어서
분류 정확도를 측정할 수 있다 (tests/eval_rules.py).

실행: python data/generate_cases.py [--db data/cases.db] [--seed 42]
"""
from __future__ import annotations

import argparse
import random
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

ME = "Sora Lee"
OTHER_OWNERS = ["Min Park", "Jae Kim"]
SMES = ["Alex Chen (SME)", "Priya Rao (SME)", "Tom Weber (ENG)"]
ACCOUNTS = [
    ("Hanbit Retail", "partner-a@hanbit-partner.example"),
    ("Daehan Bank", "it-ops@daehan-partner.example"),
    ("Mirae Telecom", "support@mirae-partner.example"),
    ("Seoul Insurance", "bi-team@seoul-partner.example"),
    ("Nuri Logistics", "ops@nuri-partner.example"),
]
SUBJECTS = [
    ("Intelligence Server crash after dataset change", "P2"),
    ("Dashboard export to PDF times out", "P3"),
    ("Java security vulnerability impact assessment", "P2"),
    ("SAML login loop on web application", "P3"),
    ("Metadata DB slowness after migration", "P2"),
    ("Scheduled report delivered twice", "P3"),
    ("Cube refresh fails with out-of-memory error", "P3"),
    ("SSL certificate renewal for cloud environment", "P4"),
    ("Request for supported JDK version matrix", "P4"),
    ("Session expires when switching dashboard pages", "P3"),
    ("Upgrade planning: compatibility check", "P4"),
    ("Analytical engine error on report execution", "P2"),
]
SLA_HOURS = {"P1": 1, "P2": 2, "P3": 8, "P4": 24}

# 시나리오 이름 -> (사람이 붙인 정답 분류, 활동 기록을 만드는 함수 이름)
SCENARIOS = {
    "new_unanswered": "MY_ACTION",          # 새로 들어왔는데 아직 첫 응답 안 함
    "customer_replied": "MY_ACTION",        # 내가 질문 → 고객이 답함 → 내 차례
    "sme_answered": "MY_ACTION",            # SME에게 물었고 SME가 답함 → 고객에게 전달할 차례
    "waiting_customer": "WAITING_CUSTOMER", # 내가 고객에게 요청하고 대기 중
    "waiting_customer_long": "WAITING_CUSTOMER",  # 위와 같지만 4일째 무응답 → follow-up 필요
    "waiting_sme": "WAITING_INTERNAL",      # SME에게 질의하고 답변 대기 중
    "stale": "WAITING_CUSTOMER",            # 마지막 활동이 오래됨 → 칸은 그대로, '오래 방치됨' 경고
    "dev_in_progress": "WAITING_INTERNAL",  # 개발 단계, 새 회신 없음 → 개발 결과 대기
    "colleague_handling": "WAITING_INTERNAL",  # 동료가 회신한 뒤 고객이 답함 → 그 동료 차례
    "colleague_question_answered": "WAITING_INTERNAL",  # 동료의 @질의에 SME가 답함 → 그 동료 차례
}


def _ts(now: datetime, days_ago: float) -> str:
    return (now - timedelta(days=days_ago)).isoformat(timespec="minutes")


def build_activities(kind: str, now: datetime, contact: str, sme: str) -> tuple[list[tuple], str]:
    """(활동 목록, 현재 상태 값)을 돌려준다. 활동 = (days_ago, type, author, body)."""
    acts: list[tuple] = []
    status = "Assigned"
    if kind == "new_unanswered":
        acts = [(0.2, "email_in", contact, "Partner opened the case and attached the server log bundle.")]
        status = "New"
    elif kind == "customer_replied":
        acts = [
            (3.0, "email_in", contact, "Partner reported the issue with logs."),
            (2.5, "email_out", ME, "Requested DSSErrors.log and the exact time of the failure."),
            (0.5, "email_in", contact, "Attached the requested log. Failure happened at 09:12 KST."),
        ]
        status = "Awaiting Customer"  # 고객이 답했는데 상태가 그대로 → 불일치 사례
    elif kind == "sme_answered":
        acts = [
            (4.0, "email_in", contact, "Partner asked whether the environment is affected."),
            (3.5, "note_internal", ME, f"@{sme} Could you confirm impact for this version?"),
            (1.0, "sme_reply", sme, "Confirmed: this version is not affected. Workaround not needed."),
        ]
    elif kind == "waiting_customer":
        acts = [
            (2.0, "email_in", contact, "Partner reported intermittent failures."),
            (1.0, "email_out", ME, "Shared the workaround and asked the partner to test it."),
        ]
        status = "Awaiting Customer"
    elif kind == "waiting_customer_long":
        acts = [
            (6.0, "email_in", contact, "Partner asked for upgrade guidance."),
            (4.0, "email_out", ME, "Asked whether the guidance on JDK replacement is still needed."),
        ]
        status = "Assigned"  # 고객 대기인데 상태가 Assigned → 불일치 사례
    elif kind == "waiting_sme":
        acts = [
            (2.0, "email_in", contact, "Partner sent a crash dump."),
            (1.5, "note_internal", ME, f"@{sme} Could you review the crash dump? Stack trace points to the query engine."),
        ]
    elif kind == "stale":
        acts = [
            (15.0, "email_in", contact, "Partner raised an enhancement request."),
            (12.0, "email_out", ME, "Logged the enhancement request with product management."),
        ]
    elif kind == "dev_in_progress":
        acts = [
            (5.0, "email_in", contact, "Partner confirmed the defect reproduces on their side."),
            (3.0, "email_out", ME, "Shared that engineering scheduled a fix and we will update when it is ready."),
        ]
        status = "C5_DEV_SCHEDULED"
    elif kind == "colleague_handling":
        acts = [
            (3.0, "email_in", contact, "Partner reported a login issue."),
            (2.0, "email_out", OTHER_OWNERS[0], "Covering for the owner: asked for the browser console log."),
            (0.3, "email_in", contact, "Attached the browser console log."),
        ]
    elif kind == "colleague_question_answered":
        acts = [
            (3.0, "email_in", contact, "Partner asked about a configuration limit."),
            (2.0, "note_internal", OTHER_OWNERS[1], f"@{sme} Is this limit configurable in this version?"),
            (0.5, "sme_reply", sme, f"@{OTHER_OWNERS[1]} @{ME} Yes, it can be raised in the server settings."),
        ]
    return acts, status


def generate(db_path: Path, seed: int = 42, now: datetime | None = None) -> int:
    rng = random.Random(seed)
    now = now or datetime.now(timezone.utc)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()
    con = sqlite3.connect(db_path)
    con.executescript(
        """
        CREATE TABLE cases (
            id TEXT PRIMARY KEY, subject TEXT, account TEXT, priority TEXT,
            status TEXT, owner TEXT, created_at TEXT, sla_due_at TEXT,
            expected_bucket TEXT
        );
        CREATE TABLE activities (
            id INTEGER PRIMARY KEY AUTOINCREMENT, case_id TEXT, ts TEXT,
            type TEXT, author TEXT, body TEXT
        );
        CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
        """
    )
    con.execute("INSERT INTO meta VALUES ('generated_at', ?)", (now.isoformat(timespec="minutes"),))

    kinds = list(SCENARIOS)
    count = 0
    for i in range(30):
        owner = ME if i < 21 else rng.choice(OTHER_OWNERS)
        kind = kinds[i % len(kinds)]
        subject, priority = rng.choice(SUBJECTS)
        account, contact = rng.choice(ACCOUNTS)
        sme = rng.choice(SMES)
        acts, status = build_activities(kind, now, contact, sme)
        created_days_ago = max(a[0] for a in acts)
        created = now - timedelta(days=created_days_ago)
        sla_due = created + timedelta(hours=SLA_HOURS[priority])
        case_id = f"CS{20000 + i}"
        con.execute(
            "INSERT INTO cases VALUES (?,?,?,?,?,?,?,?,?)",
            (case_id, f"[{account}] {subject}", account, priority, status, owner,
             created.isoformat(timespec="minutes"), sla_due.isoformat(timespec="minutes"),
             SCENARIOS[kind]),
        )
        for days_ago, typ, author, body in acts:
            con.execute(
                "INSERT INTO activities (case_id, ts, type, author, body) VALUES (?,?,?,?,?)",
                (case_id, _ts(now, days_ago), typ, author, body),
            )
        count += 1
    con.commit()
    con.close()
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default=str(Path(__file__).parent / "cases.db"))
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    n = generate(Path(args.db), args.seed)
    print(f"{n} synthetic cases written to {args.db}")
