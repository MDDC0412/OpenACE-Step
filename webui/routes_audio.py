"""Audio delivery routes: streaming with HTTP range support."""

from __future__ import annotations

import asyncio

from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, Response, StreamingResponse

from webui.audio import iter_file_range, parse_range, resolve_audio_path
from webui.config import Settings
from webui import store

router = APIRouter(prefix="/api")

MEDIA_TYPES = {
    "mp3": "audio/mpeg",
    "flac": "audio/flac",
    "wav": "audio/wav",
    "wav32": "audio/wav",
    "aac": "audio/aac",
    "opus": "audio/opus",
}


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
    size = path.stat().st_size
    range_header = request.headers.get("range")
    try:
        byte_range = parse_range(range_header, size)
    except ValueError:
        return Response(status_code=416, headers={"Content-Range": f"bytes */{size}"})
    if byte_range is None:
        return FileResponse(path, media_type=media_type, headers={"Accept-Ranges": "bytes"})
    start, end = byte_range
    return StreamingResponse(
        iter_file_range(path, start, end),
        status_code=206,
        media_type=media_type,
        headers={
            "Content-Range": f"bytes {start}-{end}/{size}",
            "Content-Length": str(end - start + 1),
            "Accept-Ranges": "bytes",
        },
    )
