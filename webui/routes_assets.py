"""``/api/assets``：翻唱 / 重绘用的输入素材（源音频、参考音频）。

和 ``/api/upload`` 的区别：上传的音频是**作品**（进作品库、能播放、能编辑）；
这里的音频是**素材**（只作为一次生成的输入，用完可删，不占作品库）。
接口形态与上传保持一致（JSON + base64），避免引入 python-multipart 依赖。
"""

from __future__ import annotations

import asyncio
import logging
import time

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from webui import assets
from webui.analysis import probe_duration
from webui.audio import MEDIA_TYPES, serve_media
from webui.config import Settings
from webui.media import MediaError, decode_base64_audio, resolve_format

logger = logging.getLogger("webui.assets")

router = APIRouter(prefix="/api")


class AssetRequest(BaseModel):
    """``POST /api/assets`` 的请求体。"""

    data: str = Field(..., min_length=1, description="音频 base64（可带 data URL 前缀）")
    filename: str = Field(default="", max_length=200, description="原始文件名")
    mime: str = Field(default="", max_length=100, description="MIME 类型，可留空")


def _settings(request: Request) -> Settings:
    """Return settings from application state."""
    return request.app.state.settings


@router.post("/assets")
async def create_asset(request: Request, body: AssetRequest) -> dict:
    """上传一段素材音频，落盘到 ``data/assets/`` 并返回 id 与时长。"""
    settings = _settings(request)
    try:
        raw = decode_base64_audio(body.data)
        audio_format = resolve_format(body.mime, body.filename)
    except MediaError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    # 读时长要用 soundfile 解码，和写盘一起丢到线程里
    duration = await asyncio.to_thread(probe_duration, raw)
    try:
        meta = await asyncio.to_thread(
            assets.save_asset, settings, raw, body.filename, audio_format, duration
        )
    except OSError as exc:
        logger.error("保存素材失败：%s", exc)
        raise HTTPException(status_code=500, detail="保存素材失败，请检查磁盘空间") from exc
    logger.info("已上传素材 %s（%s，%s 秒）", meta["id"], audio_format, duration or "-")
    return assets.public_asset(meta)


@router.get("/assets/{asset_id}")
async def get_asset_audio(request: Request, asset_id: str):
    """流式返回素材音频（带 Range，供波形播放与选区使用）。"""
    settings = _settings(request)
    path = assets.asset_file(settings, asset_id)
    if path is None:
        raise HTTPException(status_code=404, detail="素材不存在或已过期")
    media_type = MEDIA_TYPES.get(path.suffix.lstrip(".").lower(), "application/octet-stream")
    return serve_media(path, request.headers.get("range"), media_type)


@router.get("/assets/{asset_id}/meta")
async def get_asset_meta(request: Request, asset_id: str) -> dict:
    """返回素材元数据（文件名、时长等），供刷新页面后恢复选择。"""
    meta = assets.load_asset(_settings(request), asset_id)
    if meta is None:
        raise HTTPException(status_code=404, detail="素材不存在或已过期")
    return assets.public_asset(meta)


@router.delete("/assets/{asset_id}")
async def delete_asset(request: Request, asset_id: str) -> dict:
    """删除素材（音频 + 元数据）；已经用它生成过的作品不受影响。"""
    settings = _settings(request)
    if not assets.is_valid_asset_id(asset_id):
        raise HTTPException(status_code=404, detail="素材不存在或已过期")
    removed = await asyncio.to_thread(assets.delete_asset, settings, asset_id)
    if not removed:
        raise HTTPException(status_code=404, detail="素材不存在或已过期")
    return {"deleted": asset_id, "at": int(time.time() * 1000)}
