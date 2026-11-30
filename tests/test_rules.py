from datetime import datetime, timezone

from agent.rules import triage
from tests.eval_rules import evaluate

NOW = datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)


def _case(acts, status="Assigned"):
    return {"id": "T1", "status": status, "sla_due_at": "2026-11-30T00:00", "activities": acts}


def test_rules_match_labels():
    acc, misses = evaluate(NOW)
    assert acc == 1.0, misses


def test_customer_wait_with_wrong_status_is_flagged():
    t = triage(_case([{"ts": "2026-11-26T00:00", "type": "email_out", "author": "Me", "body": "asked"}]), "Me", NOW)
    assert t.bucket == "WAITING_CUSTOMER"
    assert any("follow-up" in f for f in t.flags)
    assert any("상태 불일치" in f for f in t.flags)


def test_new_case_past_sla_is_flagged():
    t = triage(_case([{"ts": "2026-11-30T20:00", "type": "email_in", "author": "p", "body": "help"}], "New"), "Me", NOW)
    assert t.bucket == "MY_ACTION"
    assert "첫 응답 SLA 초과" in t.flags
