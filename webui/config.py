"""Configuration for the bridge service.

All values come from environment variables or the project ``.env`` file, which
is also read by the upstream backend. Nothing here is hard-coded per machine.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env", override=False)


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

    @classmethod
    def load(cls) -> "Settings":
        """Build settings from the environment and ensure directories exist."""
        data_dir = (PROJECT_ROOT / _env_str("DATA_DIR", "data")).resolve()
        audio_dir = data_dir / "audio"
        data_dir.mkdir(parents=True, exist_ok=True)
        audio_dir.mkdir(parents=True, exist_ok=True)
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
            llm_base_url=_env_str("LLM_BASE_URL", "").rstrip("/"),
            llm_api_key=_env_str("LLM_API_KEY", ""),
            llm_model=_env_str("LLM_MODEL", "gpt-4o-mini"),
            llm_timeout=_checked_float("LLM_TIMEOUT", 30.0, low=5.0, high=120.0),
        )

    def llm_ready(self) -> bool:
        """LLM 是否已配置可用：占位配置（example.com / 空 key）视为未配置。"""
        configured = bool(self.llm_base_url and self.llm_api_key)
        return configured and "example.com" not in self.llm_base_url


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


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the process-wide settings singleton."""
    return Settings.load()
