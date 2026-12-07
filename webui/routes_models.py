"""模型能力查询与「预热切换」接口。

为什么要预热：6GB 只能常驻一个模型，turbo ↔ base 切换实测约 9 秒。
前端在用户**打开需要 base 的面板 / 选中 base 模型**时就把切换放到后台开始，
等真正点「生成」时模型通常已经就绪，用户几乎感觉不到等待（见 HANDOFF-P5 §10）。
"""

from __future__ import annotations

import asyncio
import logging
import time

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from webui import models

logger = logging.getLogger("webui.models.routes")

router = APIRouter(prefix="/api")

MODEL_LABELS = {
    models.TURBO_MODEL: "ACE-Step v1.5 Turbo",
    models.BASE_MODEL: "ACE-Step v1.5 Base",
}
#: 有生成任务在跑时，最多等这么久再去切模型（超时就放弃这次预热）
IDLE_WAIT_SECONDS = 180.0
#: 已排队但还没真正开始的预热目标（等生成任务结束）
_pending: str | None = None


class WarmRequest(BaseModel):
    """``POST /api/models/warm`` 的请求体。"""

    model: str = Field(..., max_length=64, description="要提前加载的模型名")


def _view() -> dict:
    """当前模型状态：已加载哪个、有哪些可选、是否正在切换、上次切换的错误。"""
    available = [
        {**item, "label": MODEL_LABELS.get(item["name"], item["name"])}
        for item in models.available_models()
    ]
    loaded = next((item["name"] for item in available if item.get("loaded")), None)
    return {
        "loaded": loaded,
        # 排队等生成结束也算「正在准备」，否则前端会以为切换已完成
        "warming": models.is_warming() or _pending,
        "last_error": models.last_error(),
        "models": available,
    }


@router.get("/models")
async def get_models(request: Request) -> dict:
    """返回模型清单、能力（supported task types）与当前加载状态。

    这里**强制刷新**上游清单：切换模型后 ``loaded`` 必须立刻反映出来，
    而 tasks.py 用的 60 秒缓存只服务于能力校验，不适合这个「状态查询」接口。
    """
    await models.inventory(request.app.state.client, force=True)
    return _view()


@router.post("/models/warm")
async def warm_model(request: Request, body: WarmRequest) -> dict:
    """在后台开始加载 ``model``；本接口立即返回，前端轮询 ``GET /api/models`` 看进度。

    有生成任务在跑时不会立刻切，而是排队等任务结束后再切（避免打断生成）。
    """
    global _pending
    known = {item["name"] for item in models.available_models()}
    if body.model not in known:
        raise HTTPException(status_code=400, detail=f"没有这个模型：{body.model}")
    if models.is_warming() == body.model or _pending == body.model:
        return {"warming": body.model, "started": False}
    task = getattr(request.app.state, "warm_task", None)
    if task is not None and not task.done():
        # 已经有一个切换在跑：不排队重复切换，让前端等它完成即可
        return {"warming": models.is_warming() or _pending, "started": False}
    _pending = body.model
    request.app.state.warm_task = asyncio.create_task(
        _warm_in_background(request.app.state, body.model)
    )
    return {"warming": body.model, "started": True}


async def _wait_until_idle(jobs, timeout: float) -> bool:
    """Wait for in-flight generations to finish; returns whether the queue is idle.

    正在生成的 job 和 `/v1/init` 会碰同一个 handler，必须在生成结束后再切模型，
    否则可能把正在跑的任务打断（P5 审查 high）。
    """
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not jobs.has_active():
            return True
        await asyncio.sleep(0.5)
    return False


async def _warm_in_background(app_state, model: str) -> None:
    """后台切换模型：先等生成任务结束；失败只记日志与 last_error。"""
    global _pending
    try:
        idle = await _wait_until_idle(app_state.jobs, IDLE_WAIT_SECONDS)
        if not idle:
            logger.info("有生成任务一直在跑，跳过本次预热 %s", model)
            return
        await models.warm(app_state.client, model)
    except Exception as exc:  # noqa: BLE001 - 后台任务不能把异常抛给 asyncio
        logger.warning("后台预热 %s 失败：%s", model, exc)
    finally:
        _pending = None
