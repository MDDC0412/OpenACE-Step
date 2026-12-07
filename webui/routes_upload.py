"""``POST /api/upload``：上传音频入库，自动分析 BPM / 调性 / 时长。

请求用 JSON + base64（和封面上传一致，避免引入 python-multipart 依赖）。
上传的文件按 ``data/audio/YYYY-MM-DD/{track_id}.{ext}`` 落盘，随后进入作品库。
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from webui import store
from webui.analysis import analyze_audio
from webui.audio import save_audio
from webui.config import get_settings
from webui.media import MediaError, decode_base64_audio, resolve_format
from webui.schemas import serialize_track

logger = logging.getLogger("webui.upload")

router = APIRouter(prefix="/api")


class UploadRequest(BaseModel):
    """``POST /api/upload`` 的请求体。"""

    data: str = Field(..., min_length=1, description="音频 base64（可带 data URL 前缀）")
    filename: str = Field(default="", max_length=200, description="原始文件名，用于标题")
    mime: str = Field(default="", max_length=100, description="MIME 类型，可留空")



def _build_caption(bpm: int | None, key_scale: str, time_signature: str) -> str:
    """拼一条给人看的描述：上传音频 · 95 BPM · D minor · 4/4。"""
    parts = ["上传音频"]
    if bpm:
        parts.append(f"{bpm} BPM")
    if key_scale:
        parts.append(key_scale)
    if time_signature:
        parts.append(time_signature)
    if len(parts) == 1:
        parts.append("未识别出节拍/调性")
    return " · ".join(parts)


@router.post("/upload")
async def upload_audio(body: UploadRequest) -> dict:
    """上传音频 → 落盘 → 分析节拍/调性 → 写库 → 返回作品记录。"""
    settings = get_settings()
    try:
        raw = decode_base64_audio(body.data)
        audio_format = resolve_format(body.mime, body.filename)
    except MediaError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    track_id = store.new_track_id()
    try:
        path = await asyncio.to_thread(save_audio, settings, track_id, raw, audio_format)
    except OSError as exc:
        logger.error("保存上传音频失败：%s", exc)
        raise HTTPException(status_code=500, detail="保存音频失败，请检查磁盘空间") from exc

    # 分析失败绝不能让上传变 500（文件已落盘），所以这里再兜一层
    try:
        analysis = await asyncio.to_thread(analyze_audio, raw)
    except Exception as exc:  # noqa: BLE001 - 分析是增强功能，失败就退化为「未识别」
        logger.warning("音频分析异常，按未识别处理：%s", exc)
        analysis = {"bpm": None, "key_scale": "", "duration": None}
    title = (Path(body.filename or "").stem.strip() or "上传音频")[:60]
    values = {
        "id": track_id,
        "status": store.STATUS_SUCCEEDED,
        "source": "upload",
        "task_type": "upload",
        "mode": "custom",
        "title": title,
        "caption": _build_caption(analysis["bpm"], analysis["key_scale"], ""),
        "lyrics": "",
        "bpm": analysis["bpm"],
        "key_scale": analysis["key_scale"],
        "time_signature": "",
        "duration": analysis["duration"],
        "audio_path": str(path),
        "audio_format": audio_format,
    }
    try:
        await asyncio.to_thread(store.insert_track, settings.db_path, values)
    except Exception as exc:  # noqa: BLE001 - 写库失败要把文件回滚掉
        logger.error("写入作品库失败：%s", exc)
        Path(path).unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail="写入作品库失败，请重试") from exc

    track = await asyncio.to_thread(store.get_track, settings.db_path, track_id)
    result = serialize_track(track or values)
    logger.info("已上传 %s（%s，%.1fs，bpm=%s，key=%s）", track_id, audio_format,
                analysis["duration"] or 0, analysis["bpm"], analysis["key_scale"] or "-")
    return result
