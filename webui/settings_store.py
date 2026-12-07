"""页面可编辑配置的持久化：读写 ``data/settings.json`` 并提供脱敏视图。

页面上的值只覆盖 LLM / 图片模型相关字段，目录与路径类设置仍由 ``.env`` 决定。
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:  # 仅用于类型标注，避免与 webui.config 循环导入
    from webui.config import Settings

logger = logging.getLogger("webui.settings")

SETTINGS_FILE_NAME = "settings.json"
SECRET_FIELDS = ("llm_api_key", "image_api_key")
ALLOWED_FIELDS = (
    "llm_base_url",
    "llm_api_key",
    "llm_model",
    "llm_timeout",
    "image_base_url",
    "image_api_key",
    "image_model",
    "image_path",
    "image_timeout",
)


def settings_path(data_dir: Path) -> Path:
    """返回 ``data_dir`` 下页面配置文件的路径。"""
    return Path(data_dir) / SETTINGS_FILE_NAME


def load_raw(data_dir: Path) -> dict[str, Any]:
    """读取页面配置的原始字典；文件缺失或损坏时返回 ``{}`` 并记 warning。"""
    path = settings_path(data_dir)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        logger.warning("读取 %s 失败，已忽略页面配置：%s", path, exc)
        return {}
    if not isinstance(raw, dict):
        logger.warning("%s 顶层不是对象，已忽略页面配置", path)
        return {}
    return _clean(raw)


def save_patch(data_dir: Path, patch: dict[str, Any]) -> dict[str, Any]:
    """合并补丁并写盘，返回合并后的完整配置。

    ``None`` 或未知字段 = 不改；``""`` = 清空；其它值 = 覆盖。
    """
    merged = load_raw(data_dir)
    for key, value in patch.items():
        if key not in ALLOWED_FIELDS or value is None:
            continue
        merged[key] = value.strip() if key in SECRET_FIELDS and isinstance(value, str) else value
    _atomic_write(settings_path(data_dir), merged)
    return merged


def masked_view(settings: Settings) -> dict[str, Any]:
    """页面用的脱敏视图：密钥只回 ``has_key``/``hint``，并带各服务 ready 布尔。"""
    return {
        "llm": {
            "base_url": settings.llm_base_url,
            "model": settings.llm_model,
            "timeout": settings.llm_timeout,
            "has_key": bool(settings.llm_api_key),
            "hint": _hint(settings.llm_api_key),
            "ready": settings.llm_ready(),
        },
        "image": {
            "base_url": settings.image_base_url,
            "model": settings.image_model,
            "timeout": settings.image_timeout,
            "path": settings.image_path,
            "has_key": bool(settings.image_api_key),
            "hint": _hint(settings.image_api_key),
            "ready": settings.image_ready(),
        },
    }


def _clean(raw: dict[str, Any]) -> dict[str, Any]:
    """只保留允许页面修改的标量字段，丢弃未知键与非法类型。"""
    cleaned: dict[str, Any] = {}
    for key in ALLOWED_FIELDS:
        value = raw.get(key)
        if isinstance(value, bool) or not isinstance(value, (str, int, float)):
            continue
        cleaned[key] = value.strip() if key in SECRET_FIELDS and isinstance(value, str) else value
    return cleaned


def _hint(api_key: str) -> str:
    """生成密钥尾部提示（只露后 4 位，如 ``sk-…abcd``）；无密钥返回空串。"""
    if not api_key:
        return ""
    return f"{api_key[:3]}…{api_key[-4:]}" if len(api_key) >= 8 else f"…{api_key[-4:]}"


def _atomic_write(path: Path, payload: dict[str, Any]) -> None:
    """UTF-8 原子写入（先写 ``.tmp`` 再 replace），并尽力把权限收窄到 600。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            logger.debug("无法收窄 %s 的权限（Windows 上属正常）", tmp)
        tmp.replace(path)
    except OSError:
        tmp.unlink(missing_ok=True)
        raise
