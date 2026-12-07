"""灵感润色路由：一句话 → caption/lyrics/bpm/调性/拍号/时长/语言。"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from webui.config import Settings
from webui.llm import NOT_READY, LlmError, polish

router = APIRouter(prefix="/api")


class PolishRequest(BaseModel):
    """``POST /api/llm/polish`` 的请求体。"""

    text: str = Field(min_length=1, max_length=2000, description="用户的一句话灵感")
    duration_hint: float | None = Field(default=None, description="目标时长（秒），可选")


@router.post("/llm/polish")
async def polish_inspiration(request: Request, body: PolishRequest) -> dict:
    """把一句话灵感扩写成结构化音乐参数。

    Args:
        request: FastAPI 请求，``app.state.settings`` 提供运行配置。
        body: 灵感和可选目标时长。

    Returns:
        caption/lyrics/bpm/key_scale/time_signature/duration/language/model。

    Raises:
        HTTPException: 400 文本为空；503 润色服务未配置；502 上游不可用。
    """
    settings: Settings = request.app.state.settings
    text = body.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="请先写一句灵感描述")
    if not settings.llm_ready():
        raise HTTPException(status_code=503, detail=NOT_READY)
    try:
        return await polish(settings, text, body.duration_hint)
    except LlmError as exc:
        raise HTTPException(status_code=502, detail=f"润色服务不可用：{exc}") from exc
