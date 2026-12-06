"""Server-sent events for task progress."""

from __future__ import annotations

import asyncio
import json
from typing import AsyncIterator

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from webui import store
from webui.config import Settings
from webui.schemas import serialize_track

router = APIRouter(prefix="/api")


def _sse(event: dict) -> str:
    """Format one server-sent event."""
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


@router.get("/tracks/{track_id}/events")
async def track_events(request: Request, track_id: str) -> StreamingResponse:
    """Stream task progress as server-sent events."""
    settings: Settings = request.app.state.settings
    jobs = request.app.state.jobs
    # Subscribe first, then read the snapshot: any event published between the two
    # steps stays queued instead of being lost.
    queue = jobs.subscribe(track_id)
    try:
        track = await asyncio.to_thread(store.get_track, settings.db_path, track_id)
    except Exception as exc:
        jobs.unsubscribe(track_id, queue)
        raise HTTPException(status_code=500, detail=f"读取作品失败：{exc}") from exc
    if track is None:
        jobs.unsubscribe(track_id, queue)
        raise HTTPException(status_code=404, detail="作品不存在")

    async def event_stream() -> AsyncIterator[str]:
        """Yield the initial snapshot, then progress events until terminal."""
        deadline = asyncio.get_running_loop().time() + settings.task_timeout + 30
        try:
            yield _sse({"type": "snapshot", "track": serialize_track(track)})
            if track["status"] in {store.STATUS_SUCCEEDED, store.STATUS_FAILED}:
                yield _sse({"type": "close"})
                return
            # Re-read live state: the snapshot above may already be stale.
            live = await asyncio.to_thread(store.get_track, settings.db_path, track_id)
            if (
                live is not None
                and live["status"] in {store.STATUS_RUNNING, store.STATUS_QUEUED}
                and not jobs.is_running(track_id)
            ):
                # Orphaned row: the backend task is gone (restart/crash), so no
                # event will ever arrive. Fail it instead of pinging forever.
                await asyncio.to_thread(
                    store.update_track, settings.db_path, track_id,
                    status=store.STATUS_FAILED, error="任务已中断（服务重启或任务丢失），请重新生成",
                )
                latest = await asyncio.to_thread(store.get_track, settings.db_path, track_id)
                yield _sse({"type": "error", "message": "任务已中断，请重新生成"})
                yield _sse({"type": "snapshot", "track": serialize_track(latest or live)})
                yield _sse({"type": "close"})
                return
            while True:
                if await request.is_disconnected():
                    return
                if asyncio.get_running_loop().time() > deadline:
                    yield _sse({"type": "error", "message": "等待超时，请刷新作品状态"})
                    yield _sse({"type": "close"})
                    return
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=15)
                except asyncio.TimeoutError:
                    yield ": ping\n\n"
                    continue
                if event.get("type") == "done":
                    latest = await asyncio.to_thread(store.get_track, settings.db_path, track_id)
                    yield _sse({"type": "done", "track": serialize_track(latest or track)})
                    yield _sse({"type": "close"})
                    return
                yield _sse(event)
                if event.get("type") == "close":
                    return
        finally:
            jobs.unsubscribe(track_id, queue)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
