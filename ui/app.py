"""케이스 브리핑 대시보드 (Streamlit).

실행: streamlit run ui/app.py
파일 모드(TICKET_SOURCE=file:<폴더>)에서는 새 내보내기 파일이 생기면 몇 초 안에 화면이 자동으로 바뀐다.
"""
from __future__ import annotations

import html
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st  # noqa: E402

from agent import llm, new_cases, ticket_client  # noqa: E402
from agent.briefing import build_briefing  # noqa: E402
from agent.rules import BUCKETS  # noqa: E402

REFRESH_SECONDS = int(os.environ.get("DASHBOARD_REFRESH_SECONDS", "5"))

_new = new_cases.find_new(ticket_client.team_cases()) if ticket_client.source_info().get("mtime") else []
st.set_page_config(page_title=(f"({len(_new)}) 새 케이스 · " if _new else "") + "Support Case Dashboard",
                   layout="wide")


def _local(ts: str | None) -> str:
    """ISO 시각을 이 PC의 시간대로 'MM-DD HH:MM' 표시."""
    if not ts:
        return "-"
    dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    dt = dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    return dt.astimezone().strftime("%m-%d %H:%M")


def _ago(ts: str | None) -> str:
    if not ts:
        return ""
    dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    dt = dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    days = (datetime.now(timezone.utc) - dt).total_seconds() / 86400
    return "오늘" if days < 1 else f"{days:.0f}일 전"


@st.cache_data(show_spinner="케이스를 읽고 분류하는 중...")
def _briefing(owner: str, use_llm: bool, source_key: tuple) -> dict:
    # source_key(파일 경로, 수정 시각)가 바뀌면 다시 계산한다.
    return build_briefing(owner, use_llm=use_llm)


# ---- 사이드바 ----
info = ticket_client.source_info()
if info["mode"] == "file" and info["mtime"] is None:
    st.title("지원 케이스 대시보드")
    st.warning(f"내보내기 파일이 아직 없습니다: `{info['path']}`\n\n"
               "케이스 시스템 화면에서 '내 케이스 내보내기' 즐겨찾기를 누르면 자동으로 표시됩니다.")
    default_owner = os.environ.get("CASE_OWNER", "")
else:
    default_owner = ticket_client.source_owner() or os.environ.get("CASE_OWNER", "")

owner = st.sidebar.text_input("담당자", default_owner)
use_llm = st.sidebar.toggle("Claude 분석 사용", value=llm.enabled(), disabled=not llm.enabled())
st.sidebar.write(f"AI 제공자: `{llm.PROVIDER}`")
if info["mode"] == "file":
    st.sidebar.write(f"데이터 파일: `{Path(info['path']).name}`")
    st.sidebar.caption(f"새 파일을 {REFRESH_SECONDS}초마다 확인합니다.")
else:
    st.sidebar.write(f"티켓 API: `{info['url']}`")
    if st.sidebar.button("새로고침"):
        _briefing.clear()


@st.fragment(run_every=REFRESH_SECONDS if info["mode"] == "file" else None)
def _watch_file(seen: float | None):
    """내보내기 파일이 바뀌면 전체 화면을 다시 그린다."""
    now = ticket_client.source_info().get("mtime")
    if now != seen:
        st.rerun()


if info["mode"] == "file":
    _watch_file(info["mtime"])
    if info["mtime"] is None:
        st.stop()

grouped = _briefing(owner, use_llm, (info.get("path"), info.get("mtime")))

# ---- 본문 ----
BUCKET_COLORS = {"MY_ACTION": "#d9480f", "WAITING_CUSTOMER": "#1c7ed6",
                 "WAITING_INTERNAL": "#7048e8", "STALE": "#868e96"}
PRIORITY_COLORS = {"P1": "#c92a2a", "P2": "#e8590c", "P3": "#495057", "P4": "#868e96"}
TYPE_LABELS = {"email_in": "파트너 회신", "email_out": "파트너에게 회신", "note_internal": "내부 메모",
               "sme_reply": "SME 답변", "note_other": "기타 노트", "system": "시스템",
               "auto_reminder": "자동 리마인더", "sla_alert": "SLA 알림"}

st.html("""<style>
.block-container {padding-top: 2rem; max-width: 1200px;}
.sca-head {display:flex; align-items:baseline; gap:12px; margin:28px 0 8px;}
.sca-head h3 {margin:0; font-size:1.15rem;}
.sca-count {font:600 0.8rem ui-monospace,monospace; color:#fff; border-radius:10px; padding:1px 9px;}
.sca-card {border:1px solid #e9ecef; border-left:4px solid var(--c); border-radius:6px;
           padding:12px 16px; margin:8px 0 2px; background:#fff;}
.sca-top {display:flex; gap:8px; align-items:center; flex-wrap:wrap;}
.sca-id {font:600 0.9rem ui-monospace,monospace;}
.sca-id a {color:inherit; text-decoration:none; border-bottom:1px dotted #adb5bd;}
.sca-pill {font:600 0.72rem ui-monospace,monospace; border-radius:4px; padding:1px 6px; color:#fff;}
.sca-status {font:0.72rem ui-monospace,monospace; color:#495057; background:#f1f3f5; border-radius:4px; padding:1px 6px;}
.sca-subj {font-size:0.92rem; color:#212529; flex:1 1 100%; margin-top:2px;}
.sca-grid {display:grid; grid-template-columns: 1fr 1.4fr; gap:16px; margin-top:10px; font-size:0.86rem;}
.sca-k {font:600 0.7rem ui-monospace,monospace; color:#868e96; letter-spacing:.04em; text-transform:uppercase;}
.sca-reason {color:var(--c); font-weight:600;}
.sca-quote {color:#495057; border-left:2px solid #dee2e6; padding-left:8px; margin-top:4px;
            display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden;}
.sca-wait {margin-top:8px; padding:4px 10px; border-left:4px solid var(--w); background:#f8f9fa; border-radius:4px; font-size:0.86rem; font-weight:600;}
.sca-flags {margin-top:10px; display:flex; gap:6px; flex-wrap:wrap;}
.sca-flag {font-size:0.78rem; background:#fff4e6; color:#d9480f; border:1px solid #ffd8a8; border-radius:12px; padding:1px 9px;}
.sca-metric {border:1px solid #e9ecef; border-top:3px solid var(--c); border-radius:6px; padding:10px 14px;}
.sca-metric b {display:block; font:700 1.8rem ui-monospace,monospace; color:var(--c);}
.sca-metric span {font-size:0.82rem; color:#495057;}
</style>""")

st.title("지원 케이스 대시보드")
exported = info.get("exported_at")
st.caption(f"데이터 기준 {_local(exported)} ({_ago(exported)})" if exported else "티켓 API 실시간 조회")

cols = st.columns(len(BUCKETS))
for col, (bucket, label) in zip(cols, BUCKETS.items()):
    col.html(f'<div class="sca-metric" style="--c:{BUCKET_COLORS[bucket]}"><b>{len(grouped[bucket])}</b>'
             f'<span>{label}</span></div>')

E = html.escape

# ---- 새 케이스 알림 (팀 리스트에서 아직 확인하지 않은 케이스) ----
if _new:
    key = ",".join(c["id"] for c in _new)
    if st.session_state.get("toasted") != key:
        st.toast(f"새 케이스 {len(_new)}건", icon="🔔")
        st.session_state["toasted"] = key
    st.html(f'<div class="sca-head"><h3>새 케이스 <small style="font-weight:400;color:#868e96">· {E(info.get("team_view") or "팀 리스트")}</small></h3>'
            f'<span class="sca-count" style="background:#e03131">{len(_new)}</span></div>')
    for c in _new:
        cid = f'<a href="{E(c["url"])}" target="_blank">{E(c["id"])}</a>' if c.get("url") else E(c["id"])
        pc = PRIORITY_COLORS.get(c.get("priority"), "#495057")
        st.html(f"""<div class="sca-card" style="--c:#e03131">
  <div class="sca-top"><span class="sca-id">{cid}</span>
    <span class="sca-pill" style="background:{pc}">{E(c.get('priority',''))}</span>
    <span class="sca-status">{E(c.get('assignee',''))}</span>
    <span class="sca-status">{E(c.get('account',''))}</span>
    <div class="sca-subj">{E(c.get('subject',''))}</div></div>
  <div style="color:#868e96;font-size:.8rem;margin-top:6px">생성 {_local(c.get('created_at'))} ({_ago(c.get('created_at'))})</div>
</div>""")
    if st.button(f"새 케이스 {len(_new)}건 확인함", type="primary"):
        new_cases.mark_seen([c["id"] for c in _new])
        st.rerun()

for bucket, label in BUCKETS.items():
    items = grouped[bucket]
    if not items:
        continue
    color = BUCKET_COLORS[bucket]
    st.html(f'<div class="sca-head"><h3>{E(label)}</h3>'
            f'<span class="sca-count" style="background:{color}">{len(items)}</span></div>')
    for item in items:
        c, t, ai = item["case"], item["triage"], item["ai"]
        cid = f'<a href="{E(c["url"])}" target="_blank">{E(c["id"])}</a>' if c.get("url") else E(c["id"])
        pc = PRIORITY_COLORS.get(c["priority"], "#495057")
        if t["my_last_at"]:
            last = (f'{_local(t["my_last_at"])} · {_ago(t["my_last_at"])} · {E(t["my_last_action"])}'
                    f'<div class="sca-quote">{E(t["my_last_summary"]) or "(내용 없음)"}</div>')
        else:
            last = "아직 없음"
        flags = "".join(f'<span class="sca-flag">{E(f)}</span>' for f in t["flags"])
        waits = ""
        for w in t.get("waits", []):
            who = f"SME {', '.join(w['names']) or '답변'}" if w["who"] == "SME" else "고객·파트너 회신"
            act = "질의" if w["who"] == "SME" else "회신 보냄"
            warn = (" · <b style='color:#e03131'>" + ("리마인드 필요" if w["who"] == "SME" else "follow-up 필요") + "</b>") if w["overdue"] else ""
            wc = "#f59f00" if w["who"] == "SME" else "#1c7ed6"
            waits += (f'<div class="sca-wait" style="--w:{wc}">⏳ 기다리는 중: {E(who)} · {_local(w["since"])} {act}'
                      f' · {_ago(w["since"])}{warn}</div>')
        st.html(f"""<div class="sca-card" style="--c:{color}">
  <div class="sca-top"><span class="sca-id">{cid}</span>
    <span class="sca-pill" style="background:{pc}">{E(c['priority'])}</span>
    <span class="sca-status">{E(str(c['status']))}</span>
    <div class="sca-subj">{E(c['subject'])}</div></div>
  <div class="sca-grid">
    <div><div class="sca-k">지금 상황</div><div class="sca-reason">{E(t['reason'])}</div>
         <div style="color:#868e96;font-size:.8rem">마지막 활동 {'오늘' if t['days_since_last'] < 1 else f"{t['days_since_last']:.0f}일 전"}</div></div>
    <div><div class="sca-k">내 마지막 조치</div>{last}</div>
  </div>
  {waits}
  {f'<div class="sca-flags">{flags}</div>' if flags else ''}
</div>""")
        with st.expander(f"{c['id']} 활동 기록" + (" · AI 분석" if ai else "")):
            if ai:
                st.write(f"**요약** {ai['summary']}")
                st.write(f"**다음 조치** {ai['next_action']}")
                if ai["draft"]:
                    st.write(f"**초안** ({'파트너' if ai['draft_recipient'] == 'partner' else '내부'})")
                    st.code(ai["draft"], language=None)
                if ai["rule_disagreement"]:
                    st.info(f"AI 의견: {ai['rule_disagreement']}")
            elif item["ai_error"]:
                st.error(f"AI 분석 실패: {item['ai_error']}")
            rows = [{"시각": _local(a["ts"]), "종류": TYPE_LABELS.get(a["type"], a["type"]),
                     "작성자": a["author"], "내용": " ".join(a["body"].split())[:200]}
                    for a in reversed(c["activities"])]
            st.dataframe(rows, hide_index=True, use_container_width=True)

team = ticket_client.team_cases()
if team:
    with st.expander(f"팀 리스트 '{info.get('team_view') or '팀 리스트'}' 전체 ({len(team)}건)"):
        who = sorted({c.get("assignee", "") for c in team})
        pick = st.multiselect("담당자", who, default=who)
        rows = [{"케이스": c["id"], "우선순위": c.get("priority"), "담당자": c.get("assignee"),
                 "고객사": c.get("account"), "상태": c.get("status"), "제목": c.get("subject"),
                 "생성": _local(c.get("created_at")), "링크": c.get("url")}
                for c in sorted(team, key=lambda c: c.get("created_at", ""), reverse=True)
                if c.get("assignee") in pick]
        st.dataframe(rows, hide_index=True, use_container_width=True,
                     column_config={"링크": st.column_config.LinkColumn("링크", display_text="열기")})
