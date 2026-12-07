"""Task orchestration: submit to the backend, poll, persist, broadcast.

The upstream API is asynchronous and keeps results in memory, so each submitted
task gets one polling coroutine. Status changes are pushed to any SSE
subscribers of that track and finally written into SQLite. Blocking SQLite and
disk work runs in worker threads so one slow write cannot stall the event loop.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any

from webui import persist, store
from webui.audio import normalize_format
from webui.client import AceStepClient, BackendError, parse_result_files
from webui.config import Settings

logger = logging.getLogger("webui.jobs")

MAX_POLL_ERRORS = 3
STATUS_RUNNING = store.STATUS_RUNNING
STATUS_SUCCEEDED = store.STATUS_SUCCEEDED
STATUS_FAILED = store.STATUS_FAILED


class JobManager:
    """Owns task submission, polling and event fan-out."""

    def __init__(self, settings: Settings, client: AceStepClient) -> None:
        """Bind the manager to settings and a backend client."""
        self._settings = settings
        self._client = client
        self._subscribers: dict[str, set[asyncio.Queue]] = {}
        self._tasks: dict[str, asyncio.Task] = {}
        # Sibling rows exist briefly before their own task is registered; treat
        # them as alive so the SSE orphan healer does not kill them mid-write.
        self._pending: set[str] = set()

    # ---------------------------------------------------------------- events
    def subscribe(self, track_id: str) -> asyncio.Queue:
        """Register and return an event queue for ``track_id``."""
        queue: asyncio.Queue = asyncio.Queue(maxsize=64)
        self._subscribers.setdefault(track_id, set()).add(queue)
        return queue

    def unsubscribe(self, track_id: str, queue: asyncio.Queue) -> None:
        """Remove a previously registered event queue."""
        queues = self._subscribers.get(track_id)
        if not queues:
            return
        queues.discard(queue)
        if not queues:
            self._subscribers.pop(track_id, None)

    def _publish(self, track_id: str, event: dict[str, Any]) -> None:
        """Push one event to subscribers, dropping the oldest when a queue is full."""
        for queue in list(self._subscribers.get(track_id, ())):
            if queue.full():
                try:
                    queue.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:
                logger.warning("dropped event %s for track %s", event.get("type"), track_id)

    def is_running(self, track_id: str) -> bool:
        """Return whether ``track_id`` still has work in flight."""
        return track_id in self._tasks or track_id in self._pending

    def has_active(self) -> bool:
        """Whether any generation is in flight (model switching must wait for it)."""
        return bool(self._tasks) or bool(self._pending)

    def mark_pending(self, track_id: str) -> None:
        """Mark a sibling row as in-flight until it is stored or failed."""
        self._pending.add(track_id)

    def clear_pending(self, track_id: str) -> None:
        """Drop the in-flight marker for a sibling row."""
        self._pending.discard(track_id)

    # ------------------------------------------------------------- lifecycle
    async def submit(self, track_id: str, payload: dict[str, Any]) -> str:
        """Submit ``payload`` to the backend and start polling in the background."""
        task_id = await self._client.release_task(payload)
        try:
            await asyncio.to_thread(
                store.update_track, self._settings.db_path, track_id,
                task_id=task_id, status=STATUS_RUNNING,
            )
        except Exception:
            # The backend task is already running but our row is unusable; mark it
            # failed so the frontend does not wait forever on a queued row. If the
            # database itself is broken, keep the original error instead of masking it.
            try:
                await self._fail(track_id, "提交成功但本地记录失败，请重试")
            except Exception:  # noqa: BLE001
                logger.exception("failed to mark %s as failed", track_id)
            raise
        self._publish(track_id, {"type": "status", "status": STATUS_RUNNING, "task_id": task_id})
        task = asyncio.create_task(self._poll(track_id, task_id))
        self._tasks[track_id] = task
        task.add_done_callback(lambda finished: self._on_task_done(track_id, finished))
        return task_id

    def _on_task_done(self, track_id: str, task: asyncio.Task) -> None:
        """Forget the task and surface crashes instead of swallowing them."""
        self._tasks.pop(track_id, None)
        if task.cancelled():
            return
        error = task.exception()
        if error is not None:
            logger.error("polling task %s crashed: %s", track_id, error, exc_info=error)

    def cancel(self, track_id: str) -> None:
        """Stop polling ``track_id`` and tell subscribers the stream is over."""
        task = self._tasks.get(track_id)
        if task is not None and not task.done():
            task.cancel()
        self._publish(track_id, {"type": "close"})

    async def shutdown(self) -> None:
        """Cancel every in-flight polling task and wait for them to stop."""
        tasks = list(self._tasks.values())
        self._tasks.clear()
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    # ---------------------------------------------------------------- polling
    async def _poll(self, track_id: str, task_id: str) -> None:
        """Poll one backend task until it finishes, tolerating transient errors."""
        started = time.monotonic()
        consecutive_errors = 0
        while True:
            await asyncio.sleep(self._settings.poll_interval)
            if time.monotonic() - started > self._settings.task_timeout:
                await self._fail(track_id, "生成超时，后端任务未在限定时间内完成")
                return
            try:
                record = await self._client.query_result(task_id)
            except BackendError as exc:
                consecutive_errors += 1
                logger.warning("query_result failed (%d/%d): %s", consecutive_errors, MAX_POLL_ERRORS, exc)
                if consecutive_errors >= MAX_POLL_ERRORS:
                    await self._fail(track_id, str(exc))
                    return
                continue
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 - a poller crash must not hang the track
                logger.exception("unexpected polling error")
                await self._fail(track_id, f"轮询任务异常：{exc}")
                return
            consecutive_errors = 0
            status = record.get("status")
            if status == 1:
                try:
                    await self._finish(track_id, record)
                except asyncio.CancelledError:
                    raise
                except Exception as exc:  # noqa: BLE001
                    logger.exception("failed to persist result")
                    await self._fail(track_id, f"保存生成结果失败：{exc}")
                return
            if status == 2:
                await self._fail(track_id, "后端报告生成失败")
                return
            self._publish(track_id, {"type": "progress", "status": STATUS_RUNNING})

    # ---------------------------------------------------------------- persist
    async def _finish(self, track_id: str, record: dict[str, Any]) -> None:
        """Download every generated file, store it, and mark the track(s) done."""
        track = await asyncio.to_thread(store.get_track, self._settings.db_path, track_id)
        if track is None:
            logger.info("track %s was deleted while running, skipping save", track_id)
            self._publish(track_id, {"type": "close"})
            return
        files = parse_result_files(record)
        if not files:
            await self._fail(track_id, "任务完成但后端未返回音频文件")
            return
        params = json.loads(track.get("params_json") or "{}")
        audio_format = normalize_format(params.get("audio_format"))
        for index, item in enumerate(files):
            def _on_pending(sibling_id: str, alive: bool) -> None:
                """Track sibling rows that exist but are still being written."""
                if alive:
                    self.mark_pending(sibling_id)
                else:
                    self.clear_pending(sibling_id)

            target_id, error = await persist.save_result(
                self._settings, self._client, track, index, item, audio_format,
                on_pending=_on_pending,
            )
            if error is not None:
                await self._fail(target_id, error)
            else:
                self._publish(target_id, {"type": "done", "status": STATUS_SUCCEEDED})
        self._publish(track_id, {"type": "close"})

    async def _fail(self, track_id: str, message: str) -> None:
        """Mark a track as failed and notify subscribers."""
        await asyncio.to_thread(
            store.update_track, self._settings.db_path, track_id,
            status=STATUS_FAILED, error=message,
        )
        self._publish(track_id, {"type": "error", "message": message})
        self._publish(track_id, {"type": "close"})
