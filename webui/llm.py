"""外部 OpenAI 兼容 LLM：把「一句话灵感」扩写成结构化音乐参数（httpx + 标准库，Key 只发给 LLM）。"""

from __future__ import annotations

import json
import logging
import re
from typing import Any

import httpx

from webui.config import Settings

logger = logging.getLogger("webui.llm")

OUTPUT_KEYS = ("caption", "lyrics", "bpm", "key_scale", "time_signature", "duration", "language")

SYSTEM_PROMPT = (
    "你是一位资深音乐制作人，负责把用户的一句话灵感扩写成音乐生成参数。"
    f"只输出一个 JSON 对象，不要输出解释、Markdown 或代码围栏，字段固定为：{'/'.join(OUTPUT_KEYS)}。"
    "要求：caption 用英文描述风格/乐器/情绪/编曲，≤60 词；lyrics 若原意是纯音乐则返回 [instrumental]，"
    "否则用 [Verse]/[Chorus] 分段且语言与用户一致；bpm 为整数（30-300）；key_scale 形如 \"D minor\"；"
    "time_signature 只能取 4/4、3/4、6/8、2/4 之一；duration 为整数秒；language 为歌词语言。"
)

TIME_SIGNATURES = ("4/4", "3/4", "6/8", "2/4")
BPM_RANGE = (30, 300)
DURATION_RANGE = (10.0, 600.0)
NOT_READY = "润色服务未配置（LLM_BASE_URL / LLM_API_KEY），可直接手填参数"


class LlmError(RuntimeError):
    """润色服务未配置、不可达或返回内容不可用（消息为可读中文）。"""


class _RetryableError(LlmError):
    """可重试的临时失败：网络错误、5xx 或响应内容无法解析。"""


def _text(value: Any) -> str:
    """把任意值转成去首尾空白的字符串，``None`` 转为空串。"""
    return "" if value is None else str(value).strip()


def _number(value: Any) -> float | None:
    """从数字或含数字的字符串里取出第一个数值，取不到返回 ``None``。"""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    match = re.search(r"-?\d+(?:\.\d+)?", _text(value))
    return float(match.group(0)) if match else None


def _extract_json(text: str) -> dict:
    """从模型输出抽 JSON：整体解析 → 剥 ```json 围栏 → 正则截取第一个 ``{...}``；失败抛 ``LlmError``。"""
    raw = _text(text)
    fence = re.search(r"```(?:json)?\s*(.*?)```", raw, re.DOTALL | re.IGNORECASE)
    braces = re.search(r"\{.*\}", raw, re.DOTALL)
    extras = [fence.group(1).strip() if fence else "", braces.group(0) if braces else ""]
    for candidate in filter(None, [raw, *extras]):
        try:
            parsed = json.loads(candidate)
        except ValueError:
            continue
        if isinstance(parsed, dict):
            return parsed
    raise _RetryableError("润色服务返回了无法解析的内容")


def _normalize(data: dict, settings: Settings) -> dict[str, Any]:
    """把模型输出清洗成前端要的形状：缺字段给默认值，越界值 clamp。"""
    bpm = _number(data.get("bpm"))
    bpm_int = int(bpm) if bpm is not None and BPM_RANGE[0] <= bpm <= BPM_RANGE[1] else None
    time_signature = _text(data.get("time_signature"))
    time_signature = time_signature if time_signature in TIME_SIGNATURES else ""
    duration = _number(data.get("duration"))
    upper = min(float(settings.max_duration), DURATION_RANGE[1])
    duration = 30.0 if duration is None else max(DURATION_RANGE[0], min(duration, upper))
    return {
        "caption": _text(data.get("caption"))[:600],
        "lyrics": _text(data.get("lyrics")) or "[instrumental]",
        "bpm": bpm_int,
        "key_scale": _text(data.get("key_scale")),
        "time_signature": time_signature,
        "duration": duration,
        "language": _text(data.get("language")),
    }


def _build_messages(text: str, duration_hint: float | None) -> list[dict]:
    """组装 chat 消息：系统提示 + 包了一层的用户灵感文本。"""
    user = f"用户的一句话灵感：{text.strip()}"
    if duration_hint is not None:
        user += f"\n目标时长约 {float(duration_hint):g} 秒"
    return [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user}]


async def _post_chat(settings: Settings, messages: list[dict]) -> str:
    """POST ``{llm_base_url}/chat/completions`` 并取回正文。

    鉴权头只发给 LLM 的临时 client；4xx 抛 ``LlmError``，网络/5xx/非 JSON 抛 ``_RetryableError``。
    """
    body = {"model": settings.llm_model, "messages": messages, "temperature": 0.7,
            "response_format": {"type": "json_object"}}
    headers = {"Authorization": f"Bearer {settings.llm_api_key}"}
    try:
        async with httpx.AsyncClient(timeout=settings.llm_timeout) as client:
            response = await client.post(
                f"{settings.llm_base_url}/chat/completions", json=body, headers=headers
            )
    except httpx.HTTPError as exc:
        raise _RetryableError(f"无法连接润色服务（{settings.llm_base_url}）：{exc}") from exc
    if response.status_code >= 400:
        logger.warning("润色服务返回 %d：%s", response.status_code, response.text[:300])
        if response.status_code >= 500:
            raise _RetryableError(f"润色服务返回 {response.status_code}，请稍后重试")
        raise LlmError(f"润色服务拒绝了请求（HTTP {response.status_code}），请检查 LLM_* 配置")
    try:
        content = response.json()["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        logger.warning("润色服务返回了无法解析的响应：%s", response.text[:300])
        raise _RetryableError("润色服务返回了无法解析的内容") from exc
    if not isinstance(content, str) or not content.strip():
        raise _RetryableError("润色服务返回了空内容")
    return content


async def polish(settings: Settings, text: str, duration_hint: float | None = None) -> dict:
    """把一句话灵感扩写成结构化音乐参数。

    未配置直接报错；网络错误/5xx/内容无法解析时重试 1 次，4xx 立即失败。
    成功返回清洗后的参数字典（额外带 ``model`` 字段），失败抛 ``LlmError``。
    """
    if not settings.llm_ready():
        raise LlmError(NOT_READY)
    messages = _build_messages(text, duration_hint)
    try:
        result = _normalize(_extract_json(await _post_chat(settings, messages)), settings)
    except _RetryableError as first:
        logger.warning("润色请求首次失败，重试一次：%s", first)
        try:
            result = _normalize(_extract_json(await _post_chat(settings, messages)), settings)
        except _RetryableError as second:
            raise LlmError(
                f"润色服务不可用（重试后仍失败）；首次错误：{first}；再次错误：{second}"
            ) from second
    result["model"] = settings.llm_model
    return result
