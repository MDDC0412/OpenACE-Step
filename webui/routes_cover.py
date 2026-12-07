"""封面路由：上传、按提示词生成、输出与删除；配置每次请求现取，封面 URL 自带版本号。"""

from __future__ import annotations

import asyncio
import logging

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from webui import store
from webui.config import Settings, get_settings
from webui.cover import (
    CoverError,
    decode_base64_image,
    remove_cover,
    request_cover,
    resolve_cover_path,
    save_cover,
)
from webui.schemas import serialize_track

logger = logging.getLogger("webui.cover")

router = APIRouter(prefix="/api")

MEDIA_TYPES = {"png": "image/png", "jpg": "image/jpeg", "webp": "image/webp"}
CACHE_HEADERS = {"Cache-Control": "private, max-age=86400"}
MIME_TO_EXT = {"png": "png", "jpeg": "jpg", "jpg": "jpg", "webp": "webp"}
NOT_READY = "图片模型未配置，可在「设置」里填写 Base URL / Key"
PROMPT_TEMPLATE = (
    "album cover art for a song. Style/mood: {mood}. "
    "Square composition, no text, no watermark, cinematic lighting."
)


class CoverUpload(BaseModel):
    """``POST /api/tracks/{id}/cover`` 的请求体：base64 数据 + MIME。"""

    data: str = Field(description="封面图片的 base64 文本（不含 data URL 前缀也可）")
    mime: str = Field(default="image/png", description="image/png | image/jpeg | image/webp")


class CoverGenerate(BaseModel):
    """``POST /api/tracks/{id}/cover/generate`` 的请求体。"""

    prompt: str = Field(default="", max_length=2000, description="可选，覆盖默认提示词")


def decode_cover(data: str, mime: str) -> tuple[bytes, str]:
    """校验上传的 base64 数据与 MIME 白名单，返回 (图片字节, 扩展名)。"""
    name = (mime or "").split(";")[0].strip().lower().removeprefix("image/")
    extension = MIME_TO_EXT.get(name)
    if extension is None:
        raise CoverError("封面只支持 PNG、JPEG、WebP 格式")
    return decode_base64_image(data), extension


def build_prompt(caption: str, prompt: str | None) -> str:
    """优先用请求里的提示词，否则用作品 caption 拼默认封面提示词。"""
    explicit = (prompt or "").strip()
    if explicit:
        return explicit[:2000]
    mood = (caption or "").strip()[:300] or "instrumental music"
    return PROMPT_TEMPLATE.format(mood=mood)


def detect_image_ext(payload: bytes) -> str | None:
    """按文件头识别 png/jpg/webp，识别不出返回 ``None``。"""
    if payload.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if payload.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if payload[:4] == b"RIFF" and payload[8:12] == b"WEBP":
        return "webp"
    return None


async def _load_track(settings: Settings, track_id: str) -> dict:
    """读取作品记录，不存在时抛 404「作品不存在」。"""
    track = await asyncio.to_thread(store.get_track, settings.db_path, track_id)
    if track is None:
        raise HTTPException(status_code=404, detail="作品不存在")
    return track


async def _reload(settings: Settings, track_id: str) -> dict:
    """重新读取并序列化，保证返回的 cover_url 版本号是最新的。"""
    return serialize_track(await _load_track(settings, track_id))


@router.get("/tracks/{track_id}/cover")
async def get_cover(track_id: str) -> FileResponse:
    """输出封面文件（404 表示没有封面），带一天私有缓存头。"""
    settings = get_settings()
    track = await _load_track(settings, track_id)
    path = resolve_cover_path(settings, track.get("cover_path"))
    if path is None:
        raise HTTPException(status_code=404, detail="封面不存在")
    media_type = MEDIA_TYPES.get(path.suffix.lstrip(".").lower(), "application/octet-stream")
    return FileResponse(path, media_type=media_type, headers=CACHE_HEADERS)


@router.post("/tracks/{track_id}/cover")
async def upload_cover(track_id: str, body: CoverUpload) -> dict:
    """上传 base64 封面：校验 → 落盘 → 更新 cover_path → 返回作品。"""
    settings = get_settings()
    await _load_track(settings, track_id)
    try:
        payload, extension = decode_cover(body.data, body.mime)
        path = await asyncio.to_thread(save_cover, settings, track_id, payload, extension)
    except CoverError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except OSError as exc:
        logger.warning("保存封面失败 %s：%s", track_id, exc)
        raise HTTPException(status_code=500, detail="封面文件保存失败，请检查磁盘空间") from exc
    await asyncio.to_thread(store.update_track, settings.db_path, track_id, cover_path=path)
    return await _reload(settings, track_id)


@router.post("/tracks/{track_id}/cover/generate")
async def generate_cover(track_id: str, body: CoverGenerate) -> dict:
    """按提示词生成封面：未配置返回 503，上游/解析失败返回 502。"""
    settings = get_settings()
    track = await _load_track(settings, track_id)
    if not settings.image_ready():
        raise HTTPException(status_code=503, detail=NOT_READY)
    try:
        prompt = build_prompt(track.get("caption") or "", body.prompt)
        payload = await request_cover(settings, prompt)
        extension = detect_image_ext(payload)
        if extension is None:
            raise CoverError("图片模型返回的不是有效图片")
        path = await asyncio.to_thread(save_cover, settings, track_id, payload, extension)
    except CoverError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    await asyncio.to_thread(store.update_track, settings.db_path, track_id, cover_path=path)
    return await _reload(settings, track_id)


@router.delete("/tracks/{track_id}/cover")
async def delete_cover(track_id: str) -> dict:
    """删除封面文件并把 cover_path 置空，返回更新后的作品。"""
    settings = get_settings()
    track = await _load_track(settings, track_id)
    await asyncio.to_thread(remove_cover, settings, track)
    await asyncio.to_thread(store.update_track, settings.db_path, track_id, cover_path=None)
    return await _reload(settings, track_id)
