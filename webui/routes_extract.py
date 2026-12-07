"""``POST /api/extract``：一次提取多条音轨，结果归到一个「分轨组」。

上游一次请求只能提取**一条**音轨（`track_name`），所以这里对每条选中的音轨各建一条
作品行（共享同一个 ``group_id``），再依次提交。前端把同一组折叠成一张「分轨结果」卡片展示。
"""

from __future__ import annotations

import asyncio
import logging
import uuid

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from webui import stems, store, tasks
from webui.client import BackendError
from webui.schemas import GenerateRequest, serialize_track

logger = logging.getLogger("webui.extract")

router = APIRouter(prefix="/api")


class ExtractRequest(BaseModel):
    """``POST /api/extract`` 的请求体。"""

    caption: str = Field(default="", max_length=600, description="整首歌的描述")
    lyrics: str = Field(default="", max_length=20000, description="歌词（可留空）")
    src_asset_id: str = Field(..., max_length=64, description="要分轨的素材 id")
    stem_names: list[str] = Field(
        ..., min_length=1, max_length=12, description="音轨名列表（drums / bass / vocals …）"
    )
    model: str | None = Field(default=None, max_length=64)
    # base 模型是非蒸馏的，步数太少分离会混；默认取官方建议区间的下限
    inference_steps: int = Field(default=32, ge=1, le=100)
    audio_format: str = Field(default="mp3")


@router.post("/extract")
async def extract(request: Request, body: ExtractRequest) -> dict:
    """提交一次多音轨提取，返回分轨组 id 与各条音轨的作品记录。"""
    settings = request.app.state.settings
    jobs = request.app.state.jobs
    if not body.caption.strip():
        raise HTTPException(status_code=400, detail="描述（caption）不能为空")
    generator = GenerateRequest(
        caption=body.caption,
        lyrics=body.lyrics,
        mode="extract",
        task_type="extract",
        src_asset_id=body.src_asset_id,
        model=body.model,
        inference_steps=body.inference_steps,
        audio_format=body.audio_format,
    )
    # 素材镜像与 payload 组装是阻塞 IO
    try:
        payloads = await asyncio.to_thread(
            tasks.build_stem_payloads, generator, settings, body.stem_names
        )
    except tasks.TaskError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    group_id = uuid.uuid4().hex
    track_ids = await asyncio.to_thread(
        _insert_group_rows, settings, group_id, payloads, body.caption, body.lyrics
    )
    tracks = []
    for (stem_name, payload), track_id in zip(payloads, track_ids):
        try:
            await jobs.submit(track_id, payload)
        except BackendError as exc:
            logger.warning("提交分轨 %s 失败：%s", stem_name, exc)
            await asyncio.to_thread(
                store.update_track, settings.db_path, track_id,
                status=store.STATUS_FAILED, error=str(exc),
            )
        track = await asyncio.to_thread(store.get_track, settings.db_path, track_id)
        if track is not None:
            tracks.append(serialize_track(track))
    logger.info("已提交分轨组 %s（%d 条）", group_id, len(tracks))
    return {"group_id": group_id, "tracks": tracks}


def _insert_group_rows(settings, group_id: str, payloads, caption: str, lyrics: str) -> list[str]:
    """Create one queued row per stem and return their ids in submission order."""
    ids: list[str] = []
    for stem_name, payload in payloads:
        ids.append(
            store.insert_track(
                settings.db_path,
                {
                    "status": store.STATUS_QUEUED,
                    "source": "generate",
                    "task_type": "extract",
                    "mode": "extract",
                    "title": f"分轨 · {stems.label(stem_name)}",
                    "caption": caption,
                    "lyrics": lyrics,
                    "duration": payload.get("audio_duration"),
                    "model": payload.get("model"),
                    "params_json": payload,
                    "group_id": group_id,
                    "stem_name": stem_name,
                },
            )
        )
    return ids
