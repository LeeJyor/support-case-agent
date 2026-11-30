"""케이스 브리핑 웹 화면 (Streamlit).

실행: streamlit run ui/app.py
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st  # noqa: E402

from agent import llm, ticket_client  # noqa: E402
from agent.briefing import build_briefing  # noqa: E402
from agent.rules import BUCKETS  # noqa: E402

st.set_page_config(page_title="Support Case Briefing", layout="wide")
st.title("지원 케이스 아침 브리핑")
st.caption("합성(가짜) 데이터로 동작하는 데모입니다. AI는 초안만 만들고, 상태 변경과 발송은 하지 않습니다.")

default_owner = ticket_client.source_owner() or os.environ.get("CASE_OWNER", "Sora Lee")
owner = st.sidebar.text_input("담당자", default_owner)
st.sidebar.write(f"데이터: `{ticket_client.TICKET_SOURCE}`")
use_llm = st.sidebar.toggle("Claude 분석 사용", value=llm.enabled(), disabled=not llm.enabled())
st.sidebar.write(f"AI 제공자: `{llm.PROVIDER}`")

if st.sidebar.button("브리핑 생성", type="primary"):
    with st.spinner("케이스를 읽고 분류하는 중..."):
        st.session_state["briefing"] = build_briefing(owner, use_llm=use_llm)

grouped = st.session_state.get("briefing")
if not grouped:
    st.info("왼쪽에서 담당자를 확인하고 '브리핑 생성'을 누르세요.")
    st.stop()

cols = st.columns(len(BUCKETS))
for col, (bucket, label) in zip(cols, BUCKETS.items()):
    col.metric(label, len(grouped[bucket]))

for bucket, label in BUCKETS.items():
    items = grouped[bucket]
    if not items:
        continue
    st.subheader(f"{label} ({len(items)})")
    for item in items:
        c, t, ai = item["case"], item["triage"], item["ai"]
        title = f"{c['id']} · {c['priority']} · {c['subject']}"
        with st.expander(("⚠ " if t["flags"] else "") + title):
            st.write(f"**상태** {c['status']} · **판단 근거** {t['reason']} · **마지막 활동** {t['days_since_last']}일 전 ({t['last_actor']})")
            for f in t["flags"]:
                st.warning(f)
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
