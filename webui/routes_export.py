"""歌词时间轴与「导出」接口。

- ``GET /api/tracks/{id}/lrc``：返回这首歌的 LRC 纯文本（生成时由模型对齐算出）。
- ``GET /api/tracks/{id}/export``：按勾选项打一个 zip（音频 / 歌曲信息 / 可复现参数 / LRC）。
- ``GET /api/groups/{group_id}/export``：把一次分轨的所有音轨打进同一个 zip。

导出是纯本地打包，不联网；缺什么就少打什么，不报错。
"""

from __future__ import annotations

import asyncio
import io
import json
import re
import zipfile
from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import PlainTextResponse, Response

from webui import store
from webui.audio import MEDIA_TYPES, resolve_audio_path
from webui.stems import label as stem_label

router = APIRouter(prefix="/api")

_UNSAFE = re.compile(r'[\\/:*?"<>|\s]+')


def _settings(request: Request):
    """Return settings from application state."""
    return request.app.state.settings


def _safe(text: str, fallback: str) -> str:
    """Turn a title into a filesystem-safe base name."""
    cleaned = _UNSAFE.sub("_", (text or "").strip()).strip("._")
    return cleaned[:40] or fallback


def _info(track: dict[str, Any]) -> dict[str, Any]:
    """Human-readable song info exported alongside the audio."""
    return {
        "id": track.get("id"),
        "title": track.get("title"),
        "caption": track.get("caption"),
        "lyrics": track.get("lyrics"),
        "bpm": track.get("bpm"),
        "key_scale": track.get("key_scale"),
        "time_signature": track.get("time_signature"),
        "duration": track.get("duration"),
        "model": track.get("model"),
        "seed": track.get("seed"),
        "task_type": track.get("task_type"),
        "mode": track.get("mode"),
        "stem_name": track.get("stem_name"),
        "favorite": bool(track.get("favorite")),
        "has_lrc": bool(track.get("lrc_text")),
        "created_at": track.get("created_at"),
    }


def _wanted(request: Request) -> dict[str, bool]:
    """Read the checkbox-style query flags."""
    def flag(name: str, default: bool) -> bool:
        raw = request.query_params.get(name)
        if raw is None:
            return default
        return raw.strip().lower() in ("1", "true", "yes", "on")

    return {
        "audio": flag("audio", True),
        "info": flag("info", True),
        "params": flag("params", False),
        "lrc": flag("lrc", True),
    }


def _add_track(
    archive: zipfile.ZipFile,
    settings,
    track: dict[str, Any],
    wanted: dict[str, bool],
    base: str,
) -> int:
    """Write one track's selected artefacts into ``archive``; returns file count."""
    added = 0
    if wanted["audio"]:
        path = resolve_audio_path(settings, track.get("audio_path"))
        if path is not None:
            suffix = path.suffix.lstrip(".") or "mp3"
            archive.write(path, f"{base}.{suffix}")
            added += 1
    if wanted["lrc"] and (track.get("lrc_text") or "").strip():
        archive.writestr(f"{base}.lrc", str(track["lrc_text"]))
        added += 1
    if wanted["info"]:
        archive.writestr(f"{base}.info.json", json.dumps(_info(track), ensure_ascii=False, indent=2))
        added += 1
    if wanted["params"] and track.get("params_json"):
        archive.writestr(f"{base}.params.json", str(track["params_json"]))
        added += 1
    return added


def _build_zip(settings, tracks: list[dict[str, Any]], wanted: dict[str, bool]) -> tuple[bytes, int]:
    """Build the zip in memory; returns ``(bytes, file_count)``."""
    buffer = io.BytesIO()
    total = 0
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for index, track in enumerate(tracks):
            fallback = str(track.get("id") or f"track-{index + 1}")
            if track.get("stem_name"):
                base = f"{index + 1:02d}-{stem_label(str(track['stem_name']))}"
            else:
                base = _safe(str(track.get("title") or ""), fallback)
            total += _add_track(archive, settings, track, wanted, base)
    return buffer.getvalue(), total


def _zip_response(payload: bytes, filename: str) -> Response:
    """Return a downloadable zip response.

    HTTP 头只能是 latin-1：中文文件名要用 RFC 5987 的 ``filename*`` 形式，
    再配一个纯 ASCII 的 ``filename`` 兜底（老浏览器/下载器只认前者）。
    """
    safe = _safe(filename, "ace-music")
    ascii_name = re.sub(r"[^A-Za-z0-9._-]+", "_", filename or "").strip("._") or "ace-music"
    disposition = (
        f'attachment; filename="{ascii_name[:40]}.zip"; '
        f"filename*=UTF-8''{quote(safe)}.zip"
    )
    return Response(
        content=payload,
        media_type="application/zip",
        headers={
            "Content-Disposition": disposition,
            "Content-Length": str(len(payload)),
        },
    )


@router.get("/tracks/{track_id}/lrc")
async def get_lrc(request: Request, track_id: str) -> PlainTextResponse:
    """Return the lyric timestamp file (LRC) for one track."""
    settings = _settings(request)
    track = await asyncio.to_thread(store.get_track, settings.db_path, track_id)
    if track is None:
        raise HTTPException(status_code=404, detail="作品不存在")
    text = (track.get("lrc_text") or "").strip()
    if not text:
        raise HTTPException(status_code=404, detail="这首歌没有歌词时间轴（纯器乐，或生成时未算出）")
    return PlainTextResponse(text, headers={"Content-Disposition": 'inline; filename="lyrics.lrc"'})


@router.get("/tracks/{track_id}/export")
async def export_track(request: Request, track_id: str) -> Response:
    """Export one track as a zip with the selected artefacts."""
    settings = _settings(request)
    wanted = _wanted(request)
    if not any(wanted.values()):
        raise HTTPException(status_code=400, detail="至少选择一项要导出的内容")
    track = await asyncio.to_thread(store.get_track, settings.db_path, track_id)
    if track is None:
        raise HTTPException(status_code=404, detail="作品不存在")
    payload, count = await asyncio.to_thread(_build_zip, settings, [track], wanted)
    if count == 0:
        raise HTTPException(status_code=400, detail="没有可导出的内容（音频可能已丢失）")
    return _zip_response(payload, str(track.get("title") or track_id))


@router.get("/groups/{group_id}/export")
async def export_group(request: Request, group_id: str) -> Response:
    """Export every stem of one extraction group into a single zip."""
    settings = _settings(request)
    wanted = _wanted(request)
    if not any(wanted.values()):
        raise HTTPException(status_code=400, detail="至少选择一项要导出的内容")
    tracks = await asyncio.to_thread(store.list_by_group, settings.db_path, group_id)
    if not tracks:
        raise HTTPException(status_code=404, detail="分轨组不存在")
    payload, count = await asyncio.to_thread(_build_zip, settings, tracks, wanted)
    if count == 0:
        raise HTTPException(status_code=400, detail="没有可导出的内容（音频可能还没生成完）")
    return _zip_response(payload, f"分轨-{group_id[:8]}")
