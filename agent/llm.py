"""Claude 호출 계층. AI_PROVIDER 환경 변수로 Anthropic API / AWS Bedrock / 끄기(none)를 고른다.

- anthropic: Anthropic API 직접 호출 (ANTHROPIC_API_KEY 필요)
- bedrock:   AWS Bedrock 호출 (IAM 역할 또는 AWS 자격 증명, AWS_REGION 필요)
- none:      LLM 없이 규칙 기반 결과만 사용 (API 키 없이 데모 실행 가능)
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import anthropic

PROVIDER = os.environ.get("AI_PROVIDER", "anthropic" if os.environ.get("ANTHROPIC_API_KEY") else "none")
MODEL = os.environ.get("CLAUDE_MODEL", "claude-opus-5-5")
BEDROCK_MODEL = os.environ.get("BEDROCK_MODEL", "anthropic.claude-opus-5-5")
SYSTEM_PROMPT = (Path(__file__).parent / "prompts" / "system.md").read_text(encoding="utf-8")

# 구조화 출력: 응답이 항상 이 JSON 형태로 오도록 강제한다.
OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "next_action": {"type": "string"},
        "draft_recipient": {"type": "string", "enum": ["partner", "internal", "none"]},
        "draft": {"type": "string"},
        "rule_disagreement": {"type": "string"},
    },
    "required": ["summary", "next_action", "draft_recipient", "draft", "rule_disagreement"],
    "additionalProperties": False,
}


class LLMUnavailable(RuntimeError):
    pass


def enabled() -> bool:
    return PROVIDER in ("anthropic", "bedrock")


def _client():
    if PROVIDER == "bedrock":
        return anthropic.AnthropicBedrockMantle(aws_region=os.environ.get("AWS_REGION", "us-east-1"))
    return anthropic.Anthropic()


def analyze_case(case: dict, triage: dict) -> dict:
    """케이스 하나에 대해 요약, 다음 조치, 초안을 받는다."""
    if not enabled():
        raise LLMUnavailable("AI_PROVIDER is 'none'")
    user_content = (
        "Case:\n" + json.dumps({k: v for k, v in case.items() if k != "activities"}, ensure_ascii=False)
        + "\n\nActivity log (oldest first):\n" + json.dumps(case["activities"], ensure_ascii=False, indent=1)
        + "\n\nRule-based triage:\n" + json.dumps(triage, ensure_ascii=False)
    )
    common = dict(
        max_tokens=4000,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_content}],
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": OUTPUT_SCHEMA}},
    )
    client = _client()
    try:
        if PROVIDER == "bedrock":
            response = client.messages.create(model=BEDROCK_MODEL, **common)
        else:
            # 안전 분류기가 요청을 거절하면 서버가 다른 모델로 자동 재시도하도록 설정한다.
            response = client.beta.messages.create(
                model=MODEL,
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
                **common,
            )
    except anthropic.AuthenticationError as e:
        raise LLMUnavailable("API 인증 실패: ANTHROPIC_API_KEY를 확인하세요") from e
    except anthropic.RateLimitError as e:
        raise LLMUnavailable("요청 한도 초과: 잠시 후 다시 시도하세요") from e
    except anthropic.APIStatusError as e:
        raise LLMUnavailable(f"API 오류 ({e.status_code}): {e.message}") from e
    except anthropic.APIConnectionError as e:
        raise LLMUnavailable("네트워크 오류: API에 연결할 수 없습니다") from e

    if response.stop_reason == "refusal":
        raise LLMUnavailable("모델이 이 케이스 분석을 거절했습니다")
    if response.stop_reason == "max_tokens":
        raise LLMUnavailable("응답이 길이 제한에 걸려 잘렸습니다")
    text = next(b.text for b in response.content if b.type == "text")
    return json.loads(text)
