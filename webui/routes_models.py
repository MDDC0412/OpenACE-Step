"""模型能力查询与「预热切换」接口。

为什么要预热：6GB 只能常驻一个模型，turbo ↔ base 切换实测约 9 秒。
前端在用户**打开需要 base 的面板 / 选中 base 模型**时就把切换放到后台开始，
等真正点「生成」时模型通常已经就绪，用户几乎感觉不到等待（见 HANDOFF-P5 §10）。
"""

from __future__ import annotations

import asyncio
import logging

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from webui import models

logger = logging.getLogger("webui.models.routes")

router = APIRouter(prefix="/api")

MODEL_LABELS = {
    models.TURBO_MODEL: "ACE-Step v1.5 Turbo",
    models.BASE_MODEL: "ACE-Step v1.5 Base",
}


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
        "warming": models.is_warming(),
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
    """在后台开始加载 ``model``；本接口立即返回，前端轮询 ``GET /api/models`` 看进度。"""
    known = {item["name"] for item in models.available_models()}
    if body.model not in known:
        raise HTTPException(status_code=400, detail=f"没有这个模型：{body.model}")
    if models.is_warming() == body.model:
        return {"warming": body.model, "started": False}
    task = getattr(request.app.state, "warm_task", None)
    if task is not None and not task.done():
        # 已经有一个切换在跑：不排队重复切换，让前端等它完成即可
        return {"warming": models.is_warming(), "started": False}
    request.app.state.warm_task = asyncio.create_task(
        _warm_in_background(request.app.state.client, body.model)
    )
    return {"warming": body.model, "started": True}


async def _warm_in_background(client, model: str) -> None:
    """后台切换模型；失败只记日志与 last_error，不抛到事件循环。"""
    try:
        await models.warm(client, model)
    except Exception as exc:  # noqa: BLE001 - 后台任务不能把异常抛给 asyncio
        logger.warning("后台预热 %s 失败：%s", model, exc)
