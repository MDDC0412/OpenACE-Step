"""模型能力与运行时切换。

6GB 显存只能常驻一个 DiT：turbo 能做生成/翻唱/重绘，base 才能做分轨/加层/续写。
好消息是上游支持**运行时切换**（``POST /v1/init``，本机实测 ~9 秒），不需要重启进程。

这里负责三件事：
1. 缓存上游 ``/v1/model_inventory``（含每个模型的 ``supported_task_types``），
   让「这个任务在当前模型上能不能跑」有唯一依据，而不是在桥接层另抄一份常量；
2. 提供静态兜底表（上游接口挂了时仍能给出正确的能力边界）；
3. 串行化切换动作（同一时刻只允许一个切换在跑），并对外暴露当前状态。
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

from webui.client import AceStepClient, BackendError

logger = logging.getLogger("webui.models")

TURBO_MODEL = "acestep-v15-turbo"
BASE_MODEL = "acestep-v15-base"
#: 只有 base 模型才做得动的任务类型
BASE_ONLY_TASKS = {"extract", "lego", "complete"}
#: 上游接口不可用时的兜底能力表（与 acestep/constants.py 一致）
FALLBACK_TASKS: dict[str, tuple[str, ...]] = {
    TURBO_MODEL: ("text2music", "repaint", "cover", "cover-nofsq"),
    BASE_MODEL: ("text2music", "repaint", "cover", "cover-nofsq", "extract", "lego", "complete"),
}

#: 清单元数据缓存多久（秒）；切换模型后会主动失效
CACHE_TTL = 60.0
#: 「从未缓存」的哨兵：用 -inf 而不是 0，因为 time.monotonic() 的零点不确定
_NEVER = float("-inf")

_lock = asyncio.Lock()
_cache: dict[str, Any] = {"at": _NEVER, "data": None}
_warming: str | None = None
_last_error: str | None = None


def invalidate() -> None:
    """Drop the cached inventory (called after a model switch)."""
    _cache["at"] = _NEVER


async def inventory(client: AceStepClient, *, force: bool = False) -> dict:
    """Return the normalized model inventory, refreshing the cache when stale.

    Args:
        client: Backend client.
        force: Ignore the cache and re-read the backend.

    Returns:
        ``{"loaded": str|None, "default": str|None, "models": [{name, loaded, tasks}]}``.
    """
    now = time.monotonic()
    if not force and _cache["data"] is not None and now - _cache["at"] < CACHE_TTL:
        return _cache["data"]
    try:
        raw = await client.model_inventory()
    except BackendError as exc:
        logger.warning("读取模型清单失败，使用缓存/兜底能力表：%s", exc)
        if _cache["data"] is not None:
            return _cache["data"]
        return _fallback_inventory()
    data = normalize(raw)
    _cache.update(at=now, data=data)
    return data


def snapshot() -> dict | None:
    """Return the last cached inventory without touching the network."""
    data = _cache["data"]
    return data if isinstance(data, dict) else None


def normalize(raw: dict) -> dict:
    """Convert the upstream inventory payload into the shape the bridge uses."""
    models = []
    loaded = None
    for item in raw.get("models") or []:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "")
        if not name:
            continue
        tasks = item.get("supported_task_types")
        models.append(
            {
                "name": name,
                "loaded": bool(item.get("is_loaded")),
                "tasks": list(tasks) if isinstance(tasks, list) else list(FALLBACK_TASKS.get(name, ())),
            }
        )
        if item.get("is_loaded"):
            loaded = name
    return {
        "loaded": loaded,
        "default": raw.get("default_model") or None,
        "models": models,
    }


def _fallback_inventory() -> dict:
    """Build an inventory from the static table when the backend cannot be read."""
    return {
        "loaded": None,
        "default": TURBO_MODEL,
        "models": [
            {"name": name, "loaded": False, "tasks": list(tasks)}
            for name, tasks in FALLBACK_TASKS.items()
        ],
    }


def supported_tasks(model: str) -> set[str]:
    """Task types ``model`` can run (cached inventory first, static table as fallback)."""
    data = snapshot()
    if data is not None:
        for item in data.get("models") or []:
            if item.get("name") == model:
                return set(item.get("tasks") or ())
    return set(FALLBACK_TASKS.get(model, ()))


def available_models() -> list[dict]:
    """Models that have weights on disk, per the cached inventory."""
    data = snapshot()
    if data is None:
        return [{"name": name, "loaded": False, "tasks": list(tasks)}
                for name, tasks in FALLBACK_TASKS.items()]
    return list(data.get("models") or [])


def is_warming() -> str | None:
    """Model name currently being loaded in the background, if any."""
    return _warming


def last_error() -> str | None:
    """Message of the most recent failed switch (cleared by the next success)."""
    return _last_error


async def warm(client: AceStepClient, model: str) -> dict:
    """Load ``model`` so a later generation does not have to wait for the switch.

    Args:
        client: Backend client.
        model: Target model name.

    Returns:
        Upstream ``/v1/init`` result (with ``loaded_model``).

    Raises:
        BackendError: When the backend refuses or fails the switch.
    """
    global _warming, _last_error
    async with _lock:
        _warming = model
        try:
            result = await client.init_model(model)
            logger.info("已切换到模型 %s", result.get("loaded_model") or model)
            invalidate()
            _last_error = None
            return result
        except BackendError as exc:
            _last_error = str(exc)
            logger.error("切换模型失败：%s", exc)
            raise
        finally:
            _warming = None
