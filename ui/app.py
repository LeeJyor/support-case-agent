"""케이스 브리핑 대시보드 (Streamlit).

실행: streamlit run ui/app.py
파일 모드(TICKET_SOURCE=file:<폴더>)에서는 새 내보내기 파일이 생기면 몇 초 안에 화면이 자동으로 바뀐다.
"""
from __future__ import annotations

import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st  # noqa: E402

from agent import llm, ticket_client  # noqa: E402
from agent.briefing import build_briefing  # noqa: E402
from agent.rules import BUCKETS  # noqa: E402

REFRESH_SECONDS = int(os.environ.get("DASHBOARD_REFRESH_SECONDS", "5"))

st.set_page_config(page_title="Support Case Dashboard", layout="wide")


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
    default_owner = ticket_client.source_owner() or os.environ.get("CASE_OWNER", "Sora Lee")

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
st.title("지원 케이스 대시보드")
exported = info.get("exported_at")
st.caption(f"데이터 기준 {_local(exported)} ({_ago(exported)})" if exported else "티켓 API 실시간 조회")

cols = st.columns(len(BUCKETS))
for col, (bucket, label) in zip(cols, BUCKETS.items()):
    col.metric(label, len(grouped[bucket]))

for bucket, label in BUCKETS.items():
    items = grouped[bucket]
    if not items:
        continue
    st.subheader(f"{label} ({len(items)})")
    for item in items:
        c, t = item["case"], item["triage"]
        with st.container(border=True):
            link = f" · [열기]({c['url']})" if c.get("url") else ""
            st.markdown(f"**{c['id']}** · {c['priority']} · {c['subject']}{link}")
            left, right = st.columns([2, 3])
            left.markdown(f"**판단** {t['reason']}  \n**상태** `{c['status']}`")
            if t["my_last_at"]:
                right.markdown(f"**내 마지막 조치** {_local(t['my_last_at'])} ({_ago(t['my_last_at'])}) · {t['my_last_action']}")
                right.caption(t["my_last_summary"] or "(내용 없음)")
            else:
                right.markdown("**내 마지막 조치** 아직 없음")
            for f in t["flags"]:
                st.warning(f, icon="⚠️")
    for item in items:
        c, t, ai = item["case"], item["triage"], item["ai"]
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
            st.write("**활동 기록**")
            st.dataframe(c["activities"], hide_index=True, use_container_width=True)
