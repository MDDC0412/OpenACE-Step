"""Audio delivery routes: streaming with HTTP range support."""

from __future__ import annotations

import asyncio

from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse

from webui.audio import MEDIA_TYPES, resolve_audio_path, serve_media
from webui.config import Settings
from webui import store

router = APIRouter(prefix="/api")


def _settings(request: Request) -> Settings:
    """Return settings from application state."""
    return request.app.state.settings


@router.get("/audio/{track_id}")
async def audio(request: Request, track_id: str, download: int = 0):
    """Serve a stored audio file, honouring ``Range`` for player seeking."""
    settings = _settings(request)
    track = await asyncio.to_thread(store.get_track, settings.db_path, track_id)
    if track is None:
        raise HTTPException(status_code=404, detail="作品不存在")
    path: Path | None = resolve_audio_path(settings, track.get("audio_path"))
    if path is None:
        raise HTTPException(status_code=404, detail="音频文件不存在")
    media_type = MEDIA_TYPES.get(str(track.get("audio_format") or "mp3"), "application/octet-stream")
    if download:
        return FileResponse(path, media_type=media_type, filename=path.name)
    return serve_media(path, request.headers.get("range"), media_type)
