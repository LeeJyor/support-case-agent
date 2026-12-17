# Support Case Follow-up Agent

기술 지원 엔지니어의 **아침 케이스 점검**을 자동화하는 데모입니다. 담당 케이스를 읽어
"오늘 내가 처리할 것 / 고객·파트너 대기 / 내부 대기(SME·엔지니어·동료)"로 분류하고
(7일 넘게 기록이 없으면 칸은 그대로 두고 "오래 방치됨" 경고를 붙임),
Claude가 케이스별 요약, 다음 조치, follow-up 메일 초안을 만듭니다.

> 모든 데이터는 합성(가짜) 데이터입니다. 실제 고객, 케이스, 사내 시스템 정보는 포함하지 않습니다.

![브리핑 화면](docs/screenshot.png)

## 1. 배경

엔터프라이즈 BI 소프트웨어 기술 지원 업무에서 케이스는 주로 파트너를 통해 들어옵니다.
엔지니어는 매일 아침 케이스 시스템에 들어가 케이스마다 다음을 확인합니다.

- 지금 상태가 무엇인가
- 내가 마지막으로 무엇을 했나
- 지금 누구를 기다리고 있나 (고객·파트너, SME·엔지니어, 아니면 나)
- 오늘 무엇을 해야 하나 (회신, follow-up, 리마인드, 상태 정리)

케이스가 수십 건이면 이 확인만으로 시간이 꽤 걸리고, 고객이 회신했는데 상태가
'Awaiting Customer'로 남아 놓치는 일도 생깁니다. 이 데모는 그 판단을 규칙으로 명시하고,
문장 작업(요약, 초안)은 Claude에 맡기는 구조로 이 문제를 줄입니다.

## 2. 무엇을 하나

| 기능 | 설명 |
| --- | --- |
| 케이스 분류 | 활동 기록의 마지막 사건으로 "지금 누구 차례인가"를 판단해 3개 묶음으로 분류, 오래 방치·확인 필요는 경고로 |
| 경고 표시 | follow-up 시점 도래, 내부 리마인드 필요, 상태 값 불일치, 첫 응답 SLA 초과 |
| AI 분석 | 케이스별 1~2문장 요약, 오늘의 다음 조치, 파트너 메일 또는 내부 리마인드 초안 |
| MCP 도구 | Claude Desktop 등에서 "내 케이스 중 고객 대기 건 알려줘"처럼 대화로 조회 |
| 정확도 측정 | 정답 라벨과 규칙 결과를 비교하는 평가 스크립트 |

하지 않는 것: 케이스 상태 변경, 메일 발송, 노트 작성. AI는 초안만 만들고 실행은 사람이 합니다.

## 3. 아키텍처

```
┌───────────────┐   REST    ┌──────────────────────────────┐
│ Mock Ticket   │◀─────────│ agent/                        │
│ API (FastAPI) │           │  ticket_client → rules.py     │──▶ Claude API / Bedrock
│ + SQLite      │           │  (분류)           llm.py      │    (요약·다음 조치·초안)
└───────────────┘           │  briefing.py (조합)           │
        ▲                   └──────────────┬───────────────┘
        │ REST                             │
┌───────┴────────┐                 ┌──────▼───────┐
│ MCP server     │                 │ Streamlit UI │
│ (읽기 전용 도구)│                 │ (브리핑 화면) │
└────────────────┘                 └──────────────┘
```

설계 원칙

1. **판단은 규칙, 문장은 LLM.** 분류(누구 차례인가)는 `agent/rules.py`의 명시적 규칙이 하고,
   LLM은 분류를 바꾸지 않습니다. 규칙이 틀렸다고 보면 `rule_disagreement`에 의견만 남깁니다.
   결과를 설명할 수 있고, 같은 입력에 같은 분류가 나옵니다.
2. **교체 가능한 연결부.** 에이전트는 `agent/ticket_client.py`로만 티켓 시스템을 호출합니다.
   실제 케이스 시스템 API로 바꿀 때는 이 파일만 고치면 됩니다.
3. **구조화 출력.** Claude 응답은 JSON 스키마로 강제해 화면과 코드가 항상 같은 형태를 받습니다.
4. **API 키 없이도 동작.** `AI_PROVIDER=none`이면 규칙 결과만으로 브리핑을 보여줍니다.

## 4. 기술 스택

| 영역 | 선택 | 이유 |
| --- | --- | --- |
| 언어 | Python 3.13 | Anthropic SDK, MCP SDK 지원 |
| AI | Claude (`claude-opus-5-5`), Anthropic API 또는 AWS Bedrock | 구조화 출력, 서버 측 거절 대비(fallback) |
| 가짜 티켓 시스템 | FastAPI + SQLite | 실제 시스템 REST API를 흉내 |
| 도구 계층 | MCP Python SDK (`mcp` 2.x) | Claude 클라이언트에서 대화형 조회 |
| 화면 | Streamlit | 파이썬만으로 웹 화면 |
| 패키징 | Docker, Docker Compose | 명령 한 줄 실행 |
| 테스트 | pytest | 규칙 회귀 테스트 |

## 5. 폴더 구조

```
support-case-agent/
├── data/generate_cases.py   # 합성 케이스 30건 생성 (정답 라벨 포함)
├── ticket_api/main.py       # 가짜 티켓 시스템 API
├── agent/
│   ├── rules.py             # 분류 규칙 (업무 판단을 코드로)
│   ├── llm.py               # Claude 호출 (Anthropic API / Bedrock / none)
│   ├── briefing.py          # 조회 → 분류 → AI 분석 → 묶음 정리 (CLI 포함)
│   ├── ticket_client.py     # 티켓 API 클라이언트 (교체 지점)
│   └── prompts/system.md    # 시스템 프롬프트
├── mcp_server/server.py     # MCP 도구 (읽기 전용)
├── ui/app.py                # Streamlit 화면
├── tests/                   # 규칙 테스트, 정확도 측정
├── Dockerfile, docker-compose.yml, requirements.txt, .env.example
└── docs/                    # 화면, 배포, 프리세일즈 자료
```

## 6. 실행 방법

### 6.1 도커로 실행 (권장)

```bash
git clone https://github.com/LeeJyor/support-case-agent.git
cd support-case-agent
cp .env.example .env          # AI를 쓰려면 AI_PROVIDER=anthropic, ANTHROPIC_API_KEY 입력
docker compose up --build -d
# 브라우저: http://localhost:8501  →  '브리핑 생성'
```

### 6.2 로컬 실행

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python data/generate_cases.py
uvicorn ticket_api.main:app --port 8000          # 터미널 1
streamlit run ui/app.py                           # 터미널 2
python -m agent.briefing --owner "Sora Lee"       # 또는 CLI로 바로 출력
```

### 6.3 환경 변수

| 이름 | 기본값 | 설명 |
| --- | --- | --- |
| `AI_PROVIDER` | 키가 있으면 `anthropic`, 없으면 `none` | `anthropic` / `bedrock` / `none` |
| `ANTHROPIC_API_KEY` | | Anthropic API 키 (`.env`에만 두고 커밋하지 않음) |
| `CLAUDE_MODEL` | `claude-opus-5-5` | Anthropic API 모델 |
| `AWS_REGION`, `BEDROCK_MODEL` | `us-east-1`, `anthropic.claude-opus-5-5` | Bedrock 사용 시. 사용 리전에서 제공되는 모델 ID를 Bedrock 콘솔에서 확인 |
| `CASE_OWNER` | `Sora Lee` | 브리핑 대상 담당자 |
| `TICKET_API_URL` | `http://localhost:8000` | 티켓 API 주소 |

### 6.4 MCP 서버 연결 (Claude Desktop 예시)

티켓 API를 먼저 띄운 뒤, Claude Desktop 설정의 `mcpServers`에 추가합니다.

```json
{
  "mcpServers": {
    "support-cases": {
      "command": "/절대경로/support-case-agent/.venv/bin/python",
      "args": ["-m", "mcp_server.server"],
      "cwd": "/절대경로/support-case-agent",
      "env": { "TICKET_API_URL": "http://localhost:8000" }
    }
  }
}
```

제공 도구: `list_my_cases`, `get_case_activity`, `triage_my_cases` (모두 읽기 전용)

### 실제 케이스 시스템 데이터로 쓰기 (파일 모드)

실제 티켓 시스템은 사내망에 있고 고객 데이터가 들어 있으므로, 서버 연동 대신 **내보내기 파일**을 읽는 방식을 지원합니다.
데이터는 내 PC 밖으로 나가지 않습니다 (`AI_PROVIDER=none` 기준).

1. 티켓 시스템에서 내 케이스를 정규화 스키마 JSON으로 내보낸다 (스키마는 `agent/ticket_client.py` 상단 참고).
   시스템마다 API가 달라서 내보내기 스크립트는 저장소에 넣지 않고 `local/`(git 제외)에 둡니다.
2. 파일 경로를 지정해서 실행한다.

```powershell
$env:TICKET_SOURCE = "file:$HOME\Downloads\my_cases.export.json"
$env:AI_PROVIDER = "none"
python -m agent.briefing                 # 담당자 이름은 파일의 owner 값을 씀
streamlit run ui/app.py --browser.gatherUsageStats false
```

Windows에서는 **설치형 프로그램**으로 쓰는 것을 권장합니다. `windows\install.bat`을 더블클릭하면
바탕화면·시작 메뉴 바로가기와 '설치된 앱' 제거 항목이 생깁니다. 자세한 내용은 [docs/install-windows.md](docs/install-windows.md)를 보세요.

설치 없이 저장소 폴더에서 바로 쓰려면 아래 파일을 더블클릭합니다.
- `dashboard.bat`: 브라우저에 대시보드를 엽니다. 다운로드 폴더에 새 내보내기 파일이 생기면 5초 안에 화면이 갱신됩니다.
- `briefing.bat`: 같은 내용을 텍스트(`briefing.txt`)로 만들어 메모장으로 엽니다.

케이스마다 분류 결과와 함께 **내 마지막 조치**(시각, 종류, 내용 앞부분)를 보여 줍니다.
내보내기 파일에 팀 리스트(`team_cases`)가 있으면 아직 확인하지 않은 **새 케이스**를 맨 위에 띄우고,
'확인함'을 누르면 `seen.txt`(기본 `%LOCALAPPDATA%\support-case-agent\seen.txt`)에 기록합니다.

실제 시스템에서 확인한 잡음과 처리 방식:

| 실제 데이터에서 본 것 | 처리 |
| --- | --- |
| 노트를 쓸 때마다 몇 초 뒤 알림 메일이 자동 발송됨 | 사람이 보낸 메일만 `email_out`으로 쓰고 알림 메일은 버림 |
| 고객 무응답 시 3·6·9일 자동 리마인더 | `auto_reminder`: 차례 판단에서 빼고, 3회 끝나면 "종료 또는 직접 연락" 플래그 |
| 시스템·Jira 연동 노트, 매일 정해진 시각의 배치 노트 | `system`: 차례 판단에서 뺌 |
| 개발 단계 상태값(예: `C5_DEV_*`) | 'Awaiting Customer' 불일치로 보지 않음 (`DEV_STATUS_PREFIXES`) |

## 7. 검증

```bash
python -m pytest -q          # 규칙 회귀 테스트
python -m tests.eval_rules   # 정답 라벨 대비 분류 정확도
```

현재 합성 데이터 21건 기준 분류 정확도 100%입니다. 단, 합성 데이터는 규칙과 같은 시나리오로
만들었기 때문에 이 숫자는 "규칙이 의도대로 동작한다"는 확인일 뿐입니다.
실제 효과는 다음 단계에서 측정합니다.

- [ ] 실제 업무 패턴을 반영한 까다로운 케이스(고객과 SME가 동시에 답한 경우 등)를 추가하고 직접 정답 라벨 붙이기
- [ ] Claude가 낸 `rule_disagreement`를 모아 규칙 개선 근거로 쓰기
- [ ] 아침 점검 시간 측정: 도구 사용 전 ___분 → 사용 후 ___분

## 8. 배포

AWS EC2 + Docker Compose로 시작하고, Bedrock 전환 시 API 키 없이 IAM 역할로 호출합니다.
절차는 [docs/deploy-aws.md](docs/deploy-aws.md)에 있습니다.

## 9. 보안과 비용

- 데이터: 합성 데이터만 사용. 실제 도입 시 고객명, 이메일, IP를 LLM 호출 전에 마스킹하는 단계가 필요합니다.
- 권한: 모든 도구가 읽기 전용입니다. 상태 변경, 메일 발송 기능은 일부러 넣지 않았습니다.
- 비밀값: API 키는 `.env`(로컬) 또는 AWS Secrets Manager(서버)에만 둡니다. Bedrock은 IAM 역할을 사용합니다.
- 포트: compose는 `127.0.0.1`에만 열어 외부에서 접근할 수 없습니다.
- 비용: 케이스 1건당 Claude 호출 1회입니다. 실제 토큰 사용량은 Anthropic Console 사용량 화면에서 확인하고 이 문서에 기록합니다.

## 10. 한계

- 분류는 마지막 활동 하나만 봅니다. 여러 사람이 동시에 답한 복잡한 흐름은 규칙 보완이 필요합니다.
- 메일 본문의 의미(예: "다음 주에 테스트하겠다")는 규칙이 아니라 Claude 요약에만 반영됩니다.
- 실제 티켓 시스템 연동, 인증, 마스킹은 구현하지 않았습니다.
