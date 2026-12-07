"""Persistence of one generated file into the library.

Kept separate from :mod:`webui.jobs` so the orchestration code stays small and
each result (including batch siblings) is stored independently: one bad file
must never fail the whole generation.
"""

from __future__ import annotations

import asyncio
import sqlite3
import logging
from typing import Any, Callable

from webui import store
from webui.audio import save_audio
from webui.client import AceStepClient, BackendError
from webui.config import Settings

logger = logging.getLogger("webui.persist")


def sibling_values(track: dict[str, Any], index: int) -> dict[str, Any]:
    """Build insert values for an extra batch result of the same request."""
    return {
        "status": store.STATUS_RUNNING,
        "source": track.get("source") or "generate",
        "task_type": track.get("task_type") or "text2music",
        "mode": track.get("mode"),
        "caption": track.get("caption"),
        "lyrics": track.get("lyrics"),
        "bpm": track.get("bpm"),
        "key_scale": track.get("key_scale"),
        "time_signature": track.get("time_signature"),
        "duration": track.get("duration"),
        "model": track.get("model"),
        "seed": f"{track.get('seed') or ''}#{index}",
        "params_json": track.get("params_json"),
    }


async def save_result(
    settings: Settings,
    client: AceStepClient,
    track: dict[str, Any],
    index: int,
    item: dict[str, Any],
    audio_format: str,
    on_pending: Callable[[str, bool], None] | None = None,
) -> tuple[str, str | None]:
    """Download and store one result file.

    Args:
        settings: Runtime settings for paths.
        client: Backend client used to download the file.
        track: Primary track row (source of shared metadata).
        index: Position inside the batch; ``0`` is the primary track.
        item: One entry of the backend ``result`` list.
        audio_format: Normalized audio format for the stored file.

    Returns:
        ``(target_track_id, error)`` where ``error`` is ``None`` on success.
    """
    target_id = track["id"]
    try:
        if index > 0:
            # Pre-generate the id so a failed insert cannot be attributed to the
            # (already succeeded) primary track.
            target_id = store.new_track_id()
            values = sibling_values(track, index)
            values["id"] = target_id
            await asyncio.to_thread(store.insert_track, settings.db_path, values)
            if on_pending is not None:
                on_pending(target_id, True)
        payload = await client.download(str(item.get("file") or ""))
        if await asyncio.to_thread(store.get_track, settings.db_path, target_id) is None:
            logger.info("track %s deleted during download, dropping result", target_id)
            return target_id, None
        path = await asyncio.to_thread(save_audio, settings, target_id, payload, audio_format)
        # 上游若在生成时算出了 LRC，随结果一起落库（纯器乐/算失败时为空）
        lrc_text = str(item.get("lrc") or "").strip() or None
        await asyncio.to_thread(
            store.update_track,
            settings.db_path,
            target_id,
            status=store.STATUS_SUCCEEDED,
            audio_path=str(path),
            audio_format=audio_format,
            lrc_text=lrc_text,
            error=None,
        )
        if on_pending is not None:
            on_pending(target_id, False)
        return target_id, None
    except asyncio.CancelledError:
        raise
    except (BackendError, OSError, ValueError, sqlite3.Error) as exc:
        logger.warning("failed to store result %d for %s: %s", index, track["id"], exc)
        if on_pending is not None:
            on_pending(target_id, False)
        return target_id, str(exc)
