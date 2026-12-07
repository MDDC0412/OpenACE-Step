"""Track CRUD routes: health, library, generation, lookup and deletion."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, HTTPException, Request

from webui import store, tasks
from webui.audio import resolve_audio_path
from webui.client import BackendError
from webui.config import Settings, get_settings
from webui.cover import remove_cover
from webui.hardware import read_gpu
from webui.schemas import GenerateRequest, TrackPatchRequest, serialize_track

router = APIRouter(prefix="/api")


def _settings(request: Request) -> Settings:
    """Return settings from application state."""
    return request.app.state.settings


@router.get("/health")
async def health(request: Request) -> dict:
    """Report bridge status plus upstream backend status."""
    client = request.app.state.client
    # 设置页可以热改 LLM/图片配置，所以这里现取（不要用启动时的快照）
    settings = get_settings()
    llm_ready = settings.llm_ready()
    image_ready = settings.image_ready()
    result = {
        "bridge": "ok",
        "backend_base": settings.backend_base,
        "max_duration": settings.max_duration,
        "max_batch": settings.max_batch,
        # 真实读取本机显卡（nvidia-smi，不初始化 CUDA）；取不到时 available=false
        "gpu": read_gpu().as_dict(),
        "llm": {
            "configured": llm_ready,
            "model": settings.llm_model if llm_ready else None,
        },
        "image": {
            "configured": image_ready,
            "model": settings.image_model if image_ready else None,
        },
    }
    try:
        result["backend"] = await client.health()
    except BackendError as exc:
        result["backend"] = {"status": "unreachable", "error": str(exc)}
    return result


@router.get("/library")
async def library(request: Request, limit: int = 50, offset: int = 0) -> dict:
    """List stored tracks, newest first."""
    settings = _settings(request)
    limit = max(1, min(limit, 200))
    tracks = await asyncio.to_thread(
        store.list_tracks, settings.db_path, limit, max(0, offset)
    )
    return {"items": [serialize_track(track) for track in tracks]}


@router.post("/generate")
async def generate(request: Request, body: GenerateRequest) -> dict:
    """Create a track row and submit it to the inference backend."""
    settings = _settings(request)
    jobs = request.app.state.jobs
    if not body.caption.strip():
        raise HTTPException(status_code=400, detail="描述（caption）不能为空")
    # 素材复制到临时目录是阻塞 IO（最大 40MB），放到线程里做
    try:
        payload = await asyncio.to_thread(tasks.build_payload, body, settings)
    except tasks.TaskError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    track_id = await asyncio.to_thread(
        store.insert_track,
        settings.db_path,
        {
            "status": store.STATUS_QUEUED,
            "source": "generate",
            "task_type": body.task_type,
            "mode": body.mode,
            "caption": payload["prompt"],
            "lyrics": payload["lyrics"],
            "bpm": payload.get("bpm"),
            "key_scale": payload.get("key_scale", ""),
            "time_signature": payload.get("time_signature", ""),
            "duration": payload["audio_duration"],
            "model": payload.get("model") or body.model,
            "seed": str(body.seed) if body.seed is not None else None,
            "params_json": payload,
        },
    )
    try:
        await jobs.submit(track_id, payload)
    except BackendError as exc:
        await asyncio.to_thread(
            store.update_track, settings.db_path, track_id,
            status=store.STATUS_FAILED, error=str(exc),
        )
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    track = await asyncio.to_thread(store.get_track, settings.db_path, track_id)
    return serialize_track(track or {"id": track_id, "status": store.STATUS_QUEUED})


@router.get("/tracks/{track_id}")
async def get_track(request: Request, track_id: str) -> dict:
    """Return one track record."""
    settings = _settings(request)
    track = await asyncio.to_thread(store.get_track, settings.db_path, track_id)
    if track is None:
        raise HTTPException(status_code=404, detail="作品不存在")
    return serialize_track(track)


@router.patch("/tracks/{track_id}")
async def patch_track(request: Request, track_id: str, body: TrackPatchRequest) -> dict:
    """Update track metadata (风格/歌词/BPM/调性/拍号/时长)，不重新生成音频。"""
    settings = _settings(request)
    track = await asyncio.to_thread(store.get_track, settings.db_path, track_id)
    if track is None:
        raise HTTPException(status_code=404, detail="作品不存在")
    updates = body.to_updates()
    if not updates:
        return serialize_track(track)
    if "caption" in updates and not updates["caption"]:
        raise HTTPException(status_code=400, detail="风格描述不能为空")
    await asyncio.to_thread(store.update_track, settings.db_path, track_id, **updates)
    latest = await asyncio.to_thread(store.get_track, settings.db_path, track_id)
    return serialize_track(latest or track)


@router.delete("/tracks/{track_id}")
async def delete_track(request: Request, track_id: str) -> dict:
    """Delete a track row, its audio file and its cover file."""
    settings = _settings(request)
    jobs = request.app.state.jobs
    existing = await asyncio.to_thread(store.get_track, settings.db_path, track_id)
    if existing is None:
        raise HTTPException(status_code=404, detail="作品不存在")
    jobs.cancel(track_id)
    resolved = resolve_audio_path(settings, existing.get("audio_path"))
    if resolved is not None:
        try:
            resolved.unlink(missing_ok=True)
        except OSError as exc:  # file may still be open by a streaming client
            raise HTTPException(
                status_code=409,
                detail=f"音频文件仍被占用，请停止播放后重试（{exc}）",
            ) from exc
    await asyncio.to_thread(remove_cover, settings, existing)
    await asyncio.to_thread(store.delete_track, settings.db_path, track_id)
    return {"deleted": track_id}
