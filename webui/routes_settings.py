"""页面设置路由：读写 ``data/settings.json`` 并探测 LLM / 图片服务连通性。"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import replace
from typing import Any
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, HTTPException

from webui import config
from webui.settings_store import ALLOWED_FIELDS, masked_view, save_patch

router = APIRouter(prefix="/api")
logger = logging.getLogger("webui.settings")

PROBE_TIMEOUT = 10.0
DEFAULT_IMAGE_PATH = "/images/generations"
TIMEOUT_RANGES = {"llm_timeout": (5.0, 120.0), "image_timeout": (5.0, 600.0)}
URL_FIELDS = ("llm_base_url", "image_base_url")
MODEL_FIELDS = ("llm_model", "image_model")
FIELD_MAP = {
    "llm": {
        "base_url": "llm_base_url",
        "api_key": "llm_api_key",
        "model": "llm_model",
        "timeout": "llm_timeout",
    },
    "image": {
        "base_url": "image_base_url",
        "api_key": "image_api_key",
        "model": "image_model",
        "path": "image_path",
        "timeout": "image_timeout",
    },
}


def _checked_value(field: str, value: Any) -> Any:
    """校验并规范化单个字段值；``None`` 表示「保持原值」。

    Raises:
        HTTPException: 400 类型、URL scheme、超时范围或空模型不合法。
    """
    if value is None:
        return None
    if field in TIMEOUT_RANGES:
        low, high = TIMEOUT_RANGES[field]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise HTTPException(status_code=400, detail=f"{field} 必须是数字")
        if not low <= float(value) <= high:
            raise HTTPException(status_code=400, detail=f"{field} 必须在 {low:g}-{high:g} 之间")
        return float(value)
    if not isinstance(value, str):
        raise HTTPException(status_code=400, detail=f"{field} 必须是字符串")
    text = value.strip()
    if field in URL_FIELDS and text:
        parts = urlsplit(text)
        if parts.scheme not in ("http", "https") or not parts.netloc:
            raise HTTPException(status_code=400, detail=f"{field} 必须以 http:// 或 https:// 开头")
        return text.rstrip("/")
    if field in MODEL_FIELDS and not text:
        # 空模型 = 清空该服务配置（页面把输入框删空就是这个意图），不要报 400
        return ""
    if field == "image_path":
        if not text.startswith("/"):
            raise HTTPException(status_code=400, detail="image_path 必须以 / 开头")
        return text.rstrip("/") or DEFAULT_IMAGE_PATH
    return text


def _build_patch(body: dict[str, Any]) -> dict[str, Any]:
    """把 ``{"llm": {...}, "image": {...}}``（同时兼容扁平字段名）整理成扁平补丁。"""
    patch: dict[str, Any] = {}
    for group, mapping in FIELD_MAP.items():
        values = body.get(group)
        if values is None:
            continue
        if not isinstance(values, dict):
            raise HTTPException(status_code=400, detail=f"{group} 必须是对象")
        for short, field in mapping.items():
            if short in values:
                checked = _checked_value(field, values[short])
                if checked is not None:
                    patch[field] = checked
    for field in ALLOWED_FIELDS:
        if field in body:
            checked = _checked_value(field, body[field])
            if checked is not None:
                patch[field] = checked
    return patch


@router.get("/settings")
async def read_settings() -> dict:
    """返回当前设置（密钥已脱敏，只露后 4 位提示）。"""
    return masked_view(config.get_settings())


@router.put("/settings")
async def update_settings(body: dict[str, Any]) -> dict:
    """保存页面设置、热加载并返回新的脱敏视图。

    Raises:
        HTTPException: 400 字段非法；500 写盘失败。
    """
    patch = _build_patch(body)
    settings = config.get_settings()
    try:
        await asyncio.to_thread(save_patch, settings.data_dir, patch)
    except OSError as exc:
        logger.error("写入页面配置失败：%s", exc)
        raise HTTPException(status_code=500, detail="保存设置失败，请检查 data 目录权限") from exc
    updated = await asyncio.to_thread(config.reload_settings)
    logger.info("页面设置已更新：%s", ", ".join(sorted(patch)) or "无变更")
    return masked_view(updated)


@router.post("/settings/test")
async def test_connections(body: dict[str, Any] | None = None) -> dict:
    """探测 LLM 与图片服务，返回 ``{"llm": {...}, "image": {...}}``。

    body 可选：页面上的「测试连接」会把**当前输入框里的值**传进来，
    这样用户改完还没保存也能先测通不通（不落盘）。
    Raises:
        HTTPException: 400 override 字段非法。
    """
    settings = config.get_settings()
    override = _build_patch(body or {})
    if override:
        try:
            settings = replace(settings, **override)
        except TypeError as exc:  # pragma: no cover - _build_patch 已过滤字段
            raise HTTPException(status_code=400, detail="测试参数不合法") from exc
    llm, image = await asyncio.gather(
        _probe(settings.llm_base_url, settings.llm_api_key, "润色服务"),
        _probe(settings.image_base_url, settings.image_api_key, "图片服务"),
    )
    return {"llm": llm, "image": image}


async def _probe(base_url: str, api_key: str, label: str) -> dict[str, Any]:
    """探测一个 OpenAI 兼容服务：GET ``{base}/models``，返回中文 ``{ok, message}``。"""
    if not base_url or not api_key or "example.com" in base_url:
        return {"ok": False, "message": f"{label}尚未配置（接口地址或密钥为空）"}
    try:
        async with httpx.AsyncClient(timeout=PROBE_TIMEOUT) as client:
            response = await client.get(
                f"{base_url}/models", headers={"Authorization": f"Bearer {api_key}"}
            )
    except (httpx.HTTPError, httpx.InvalidURL) as exc:
        logger.warning("%s探测失败：%s", label, type(exc).__name__)
        return {
            "ok": False,
            "message": f"无法连接{label}（{base_url}），网络错误：{type(exc).__name__}",
        }
    if response.status_code >= 400:
        return {
            "ok": False,
            "message": f"{label}返回 HTTP {response.status_code}，请检查接口地址与密钥",
        }
    models = _model_ids(response)
    if models:
        message = f"{label}连接正常，可用模型 {len(models)} 个，例如 {models[0]}"
        return {"ok": True, "message": message}
    return {"ok": True, "message": f"{label}连接正常（服务未返回模型列表）"}


def _model_ids(response: httpx.Response) -> list[str]:
    """从 ``{"data": [{"id": ...}]}`` 或裸列表响应里取出模型 id 列表。"""
    try:
        payload = response.json()
    except ValueError:
        return []
    items = payload.get("data") if isinstance(payload, dict) else payload
    if not isinstance(items, list):
        return []
    return [str(item["id"]) for item in items if isinstance(item, dict) and item.get("id")]
