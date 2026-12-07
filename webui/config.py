"""Configuration for the bridge service.

Values merge from built-in defaults, the project ``.env`` and ``data/settings.json``
written from the settings page (page values win). Layout settings such as
``data_dir`` only come from the environment.
"""

from __future__ import annotations

import logging
import os
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from webui.settings_store import load_raw

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env", override=False)

logger = logging.getLogger("webui.settings")


def _env_str(name: str, default: str) -> str:
    """Return a stripped string environment value or ``default``."""
    value = os.getenv(name, "")
    return value.strip() or default


def _env_int(name: str, default: int) -> int:
    """Return an integer environment value, falling back to ``default``."""
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise SystemExit(f"[webui] {name} must be an integer, got {raw!r}") from exc


def _env_float(name: str, default: float) -> float:
    """Return a float environment value, falling back to ``default``."""
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError as exc:
        raise SystemExit(f"[webui] {name} must be a number, got {raw!r}") from exc


def _page_str(page: dict[str, Any], key: str, fallback: str) -> str:
    """页面配置里的字符串优先；缺失或类型不对时回退到 ``fallback``（.env/默认值）。"""
    value = page.get(key)
    return value.strip() if isinstance(value, str) else fallback


def _page_float(
    page: dict[str, Any], key: str, fallback: float, *, low: float, high: float
) -> float:
    """页面配置里的数值优先；非法或越界时记 warning 并回退到 ``fallback``。"""
    value = page.get(key)
    if value is None:
        return fallback
    try:
        number = float(value)
    except (TypeError, ValueError):
        logger.warning("页面配置 %s=%r 不是数字，已回退到 .env/默认值", key, value)
        return fallback
    if isinstance(value, bool) or not low <= number <= high:
        logger.warning("页面配置 %s=%r 不在 %s-%s 范围内，已回退", key, value, low, high)
        return fallback
    return number


def _timeout(page: dict[str, Any], key: str, env_name: str, default: float,
             low: float, high: float) -> float:
    """超时类配置：页面值优先，缺省取 ``env_name``（越界即启动/重载失败）。"""
    return _page_float(page, key, _checked_float(env_name, default, low=low, high=high),
                       low=low, high=high)


@dataclass(frozen=True)
class Settings:
    """Resolved runtime settings for the bridge."""

    host: str
    port: int
    backend_base: str
    api_key: str
    data_dir: Path
    audio_dir: Path
    db_path: Path
    poll_interval: float
    task_timeout: int
    max_duration: int
    max_batch: int
    llm_base_url: str
    llm_api_key: str
    llm_model: str
    llm_timeout: float
    image_base_url: str = ""
    image_api_key: str = ""
    image_model: str = ""
    image_path: str = "/images/generations"
    image_timeout: float = 180.0

    @classmethod
    def load(cls) -> "Settings":
        """按「默认值 ← .env ← data/settings.json」合并配置，并确保数据目录存在。"""
        data_dir = (PROJECT_ROOT / _env_str("DATA_DIR", "data")).resolve()
        audio_dir = data_dir / "audio"
        assets_dir = data_dir / "assets"
        data_dir.mkdir(parents=True, exist_ok=True)
        audio_dir.mkdir(parents=True, exist_ok=True)
        assets_dir.mkdir(parents=True, exist_ok=True)
        page = load_raw(data_dir)
        return cls(
            host=_env_str("STUDIO_HOST", "127.0.0.1"),
            port=_env_int("STUDIO_PORT", 8187),
            backend_base=_resolve_backend_base(),
            api_key=_env_str("ACESTEP_API_KEY", ""),
            data_dir=data_dir,
            audio_dir=audio_dir,
            db_path=data_dir / "library.db",
            poll_interval=_checked_float("STUDIO_POLL_INTERVAL", 1.0, low=0.05, high=60.0),
            task_timeout=_checked_int("STUDIO_TASK_TIMEOUT", 900, low=30, high=7200),
            max_duration=_checked_int("STUDIO_MAX_DURATION", 480, low=10, high=600),
            max_batch=_checked_int("STUDIO_MAX_BATCH", 2, low=1, high=8),
            llm_base_url=_page_str(page, "llm_base_url", _env_str("LLM_BASE_URL", "")).rstrip("/"),
            llm_api_key=_page_str(page, "llm_api_key", _env_str("LLM_API_KEY", "")),
            llm_model=_page_str(page, "llm_model", _env_str("LLM_MODEL", "gpt-4o-mini")),
            llm_timeout=_timeout(page, "llm_timeout", "LLM_TIMEOUT", 30.0, 5.0, 120.0),
            image_base_url=_page_str(
                page, "image_base_url", _env_str("IMG_BASE_URL", "")
            ).rstrip("/"),
            image_api_key=_page_str(page, "image_api_key", _env_str("IMG_API_KEY", "")),
            image_model=_page_str(page, "image_model", _env_str("IMG_MODEL", "")),
            image_path=_page_str(page, "image_path", _env_str("IMG_PATH", "/images/generations")),
            image_timeout=_timeout(page, "image_timeout", "IMG_TIMEOUT", 180.0, 5.0, 600.0),
        )

    @property
    def assets_dir(self) -> Path:
        """翻唱/重绘素材目录（由 ``data_dir`` 派生，不单独配置）。"""
        return self.data_dir / "assets"

    def llm_ready(self) -> bool:
        """LLM 是否已配置可用：占位配置（example.com / 空 key）视为未配置。"""
        configured = bool(self.llm_base_url and self.llm_api_key)
        return configured and "example.com" not in self.llm_base_url

    def image_ready(self) -> bool:
        """图片模型是否已配置可用：占位配置（example.com / 空 key）视为未配置。"""
        configured = bool(self.image_base_url and self.image_api_key)
        return configured and "example.com" not in self.image_base_url


def _checked_int(name: str, default: int, *, low: int, high: int) -> int:
    """Return an integer setting clamped to a documented range."""
    value = _env_int(name, default)
    if not low <= value <= high:
        raise SystemExit(f"[webui] {name} must be between {low} and {high}, got {value}")
    return value


def _checked_float(name: str, default: float, *, low: float, high: float) -> float:
    """Return a float setting validated against a documented range."""
    value = _env_float(name, default)
    if not low <= value <= high:
        raise SystemExit(f"[webui] {name} must be between {low} and {high}, got {value}")
    return value


def _resolve_backend_base() -> str:
    """Return the backend base URL, deriving it from host/port when not set."""
    explicit = os.getenv("ACESTEP_API_BASE", "").strip()
    if explicit:
        return explicit.rstrip("/")
    host = _env_str("ACESTEP_API_HOST", "127.0.0.1")
    port = _env_int("ACESTEP_API_PORT", 8001)
    return f"http://{host}:{port}"


_settings_cache: Settings | None = None
_settings_lock = threading.Lock()


def get_settings() -> Settings:
    """返回进程内缓存的配置；页面保存后由 :func:`reload_settings` 失效重载。"""
    global _settings_cache
    with _settings_lock:
        if _settings_cache is None:
            _settings_cache = Settings.load()
        return _settings_cache


def reload_settings() -> Settings:
    """清空缓存并重新加载配置，让页面上的修改立即生效。"""
    global _settings_cache
    with _settings_lock:
        _settings_cache = Settings.load()
    return _settings_cache
