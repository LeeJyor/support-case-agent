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


# ---- 실제 케이스 시스템에서 본 패턴 (자동 알림·시스템 노트) ----
def test_system_noise_does_not_decide_whose_turn():
    acts = [
        {"ts": "2026-11-27T01:13", "type": "note_internal", "author": "Me", "body": "@SME 확인 부탁"},
        {"ts": "2026-11-30T01:38", "type": "sme_reply", "author": "Kim (CPS)", "body": "@Me 답변"},
        {"ts": "2026-11-30T04:00", "type": "system", "author": "System", "body": "[Automated] Severity"},
    ]
    t = triage(_case(acts), "Me", NOW)
    assert t.bucket == "MY_ACTION" and "답변 도착" in t.reason


def test_auto_reminders_keep_case_in_customer_wait():
    acts = [{"ts": "2026-11-18T00:08", "type": "email_out", "author": "Me", "body": "logs please"}] + [
        {"ts": f"2026-11-{d}T01:23", "type": "auto_reminder", "author": "system", "body": ""} for d in (21, 24, 27)]
    t = triage(_case(acts, "Awaiting Customer"), "Me", NOW)
    assert t.bucket == "WAITING_CUSTOMER"
    assert any("자동 리마인더 3회" in f for f in t.flags)
    assert any("종료 또는 직접 연락" in f for f in t.flags)


def test_dev_status_is_not_a_mismatch():
    acts = [{"ts": "2026-11-29T00:00", "type": "email_out", "author": "Me", "body": "dev scheduled"}]
    t = triage(_case(acts, "C5_DEV_SCHEDULED"), "Me", NOW)
    assert t.bucket == "WAITING_CUSTOMER"
    assert not any("상태 불일치" in f for f in t.flags)


# ---- 새 케이스 알림 ----
def test_new_cases_first_run_then_ack(tmp_path):
    from agent.new_cases import find_new, mark_seen
    seen = tmp_path / "seen.txt"
    team = [{"id": "OLD", "created_at": "2026-11-01T00:00:00Z"},
            {"id": "NEW", "created_at": "2026-11-30T20:00:00Z"}]
    first = find_new(team, seen, NOW)
    assert [c["id"] for c in first] == ["NEW"]          # 첫 실행: 최근 24시간 것만
    assert find_new(team, seen, NOW)[0]["id"] == "NEW"  # 확인 전에는 계속 보임
    mark_seen(["NEW"], seen)
    assert find_new(team, seen, NOW) == []
    team.append({"id": "NEWER", "created_at": "2026-11-30T23:00:00Z"})
    assert [c["id"] for c in find_new(team, seen, NOW)] == ["NEWER"]


def test_my_turn_while_waiting_on_sme():
    """파트너가 회신해 내 차례지만, 내가 SME에게 한 질의는 아직 답이 없다."""
    from datetime import datetime, timezone
    from agent.rules import triage
    me = "Sora Lee (CSS)"
    now = datetime(2026, 12, 1, 1, 0, tzinfo=timezone.utc)
    case = {"id": "CS1", "status": "C2_ASSIGNED", "activities": [
        {"ts": "2026-11-30T14:00:00+00:00", "type": "email_out", "author": me, "body": "reply"},
        {"ts": "2026-11-30T23:52:00+00:00", "type": "note_internal", "author": me,
         "body": "Hi @Yihuan Qian (CSS) @Shuang Qi (CSS)\n\nI tested"},
        {"ts": "2026-12-01T00:11:00+00:00", "type": "email_in", "author": "partner", "body": "loaded today"},
    ]}
    t = triage(case, me, now)
    assert t.bucket == "MY_ACTION"
    assert [w["who"] for w in t.waits] == ["SME"]
    assert t.waits[0]["names"] == ["Yihuan Qian", "Shuang Qi"]
    case["activities"].append({"ts": "2026-12-01T00:30:00+00:00", "type": "note_other",
                               "author": "Yihuan Qian (CSS)", "body": "checked"})
    assert triage(case, me, now).waits == []
