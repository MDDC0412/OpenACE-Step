"""Request and response models for the bridge API."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from webui import store
from webui.config import Settings


class GenerateRequest(BaseModel):
    """Parameters accepted by ``POST /api/generate``."""

    caption: str = Field(default="", description="音乐描述")
    lyrics: str = Field(default="", description="歌词，空表示纯音乐")
    mode: Literal[
        "inspiration", "custom", "cover", "repaint", "extract", "lego", "complete"
    ] = "custom"
    task_type: Literal["text2music", "cover", "repaint", "lego", "complete", "extract"] = "text2music"
    bpm: int | None = Field(default=None, ge=30, le=300)
    key_scale: str = ""
    time_signature: str = ""
    duration: float | None = Field(default=None, ge=10, le=600)
    inference_steps: int = Field(default=8, ge=1, le=200)
    shift: float = Field(default=3.0, ge=1.0, le=5.0)
    seed: int | None = None
    batch_size: int = Field(default=1, ge=1, le=8)
    audio_format: Literal["mp3", "flac", "wav", "aac", "opus", "wav32"] = "mp3"
    model: str | None = None
    # 歌词语言（上游字段 vocal_language，默认 en）；留空则用上游默认值
    vocal_language: str = Field(default="", max_length=8, description="歌词语言，如 zh/en/ja")

    # ---- 高级编辑（P5）：素材与任务专属参数 ----
    src_asset_id: str | None = Field(
        default=None, max_length=64, description="翻唱/重绘的源音频素材 id（POST /api/assets 返回）"
    )
    reference_asset_id: str | None = Field(
        default=None, max_length=64, description="参考音频素材 id（风格参考，可选）"
    )
    audio_cover_strength: float = Field(
        default=0.7, ge=0.0, le=1.0, description="翻唱还原强度：越高越接近原曲"
    )
    repainting_start: float | None = Field(default=None, ge=0.0, description="重绘起点（秒）")
    repainting_end: float | None = Field(default=None, ge=0.0, description="重绘终点（秒）")
    repaint_strength: float = Field(
        default=0.5, ge=0.0, le=1.0, description="重绘强度：越高改动越大（0=尽量保留原曲）"
    )
    # 分轨 / 加层 / 续写
    track_name: str | None = Field(
        default=None, max_length=32, description="音轨名（drums / bass / vocals …，见 webui/stems.py）"
    )
    track_classes: list[str] | None = Field(
        default=None, max_length=12, description="续写时可选的音轨类别列表"
    )

    def to_backend_payload(self, settings: Settings) -> dict[str, Any]:
        """Convert the request into the upstream ``/release_task`` payload.

        Values are clamped to what this GPU tier can actually do, and the built-in
        5Hz LM is always disabled because the machine has no VRAM for it.
        """
        duration = self.duration or 30.0
        duration = max(10.0, min(duration, float(settings.max_duration)))
        batch_size = max(1, min(self.batch_size, settings.max_batch))
        payload: dict[str, Any] = {
            "prompt": self.caption.strip(),
            "lyrics": self.lyrics.strip(),
            "thinking": False,
            "sample_mode": False,
            "sample_query": "",
            "use_format": False,
            "use_cot_caption": False,
            "use_cot_language": False,
            "task_type": self.task_type,
            "audio_duration": duration,
            "inference_steps": self.inference_steps,
            "shift": self.shift,
            "batch_size": batch_size,
            "audio_format": self.audio_format,
        }
        if self.bpm is not None:
            payload["bpm"] = self.bpm
        if self.key_scale:
            payload["key_scale"] = self.key_scale
        if self.time_signature:
            payload["time_signature"] = self.time_signature
        if self.model:
            payload["model"] = self.model
        # 只有非空白才上送：空白串应当走上游默认值，而不是写成空的语言代码
        language = self.vocal_language.strip().lower()
        if language:
            payload["vocal_language"] = language
        if self.seed is not None:
            payload["use_random_seed"] = False
            payload["seed"] = self.seed
        return payload


class TrackPatchRequest(BaseModel):
    """``PATCH /api/tracks/{id}`` 允许修改的元数据字段（None = 不改）。"""

    caption: str | None = Field(default=None, max_length=600)
    title: str | None = Field(default=None, max_length=120, description="短标题（可重命名）")
    lyrics: str | None = Field(default=None, max_length=20000)
    bpm: int | None = Field(default=None, ge=30, le=300)
    key_scale: str | None = Field(default=None, max_length=32)
    time_signature: str | None = Field(default=None, max_length=8)
    duration: float | None = Field(default=None, ge=10, le=600)
    favorite: bool | None = Field(default=None, description="喜欢/取消喜欢（服务端持久化）")

    def to_updates(self) -> dict[str, Any]:
        """转成 ``store.update_track`` 的关键字参数（跳过未提供的字段）。"""
        updates: dict[str, Any] = {}
        for field in ("bpm", "duration"):
            value = getattr(self, field)
            if value is not None:
                updates[field] = value
        for field in ("caption", "lyrics", "key_scale", "time_signature"):
            value = getattr(self, field)
            if value is not None:
                updates[field] = value.strip()
        if self.title is not None:
            updates["title"] = self.title.strip() or None
        if self.favorite is not None:
            updates["favorite"] = 1 if self.favorite else 0
        return updates


def serialize_track(track: dict[str, Any]) -> dict[str, Any]:
    """Convert a database row into the JSON shape the frontend consumes."""
    succeeded = track.get("status") == store.STATUS_SUCCEEDED and bool(track.get("audio_path"))
    return {
        "id": track["id"],
        "status": track["status"],
        "mode": track.get("mode"),
        "task_type": track.get("task_type"),
        "title": track.get("title") or None,
        "source": track.get("source") or "generate",
        "caption": track.get("caption") or "",
        "lyrics": track.get("lyrics") or "",
        "bpm": track.get("bpm"),
        "key_scale": track.get("key_scale") or "",
        "time_signature": track.get("time_signature") or "",
        "duration": track.get("duration"),
        "model": track.get("model"),
        "seed": track.get("seed"),
        "error": track.get("error"),
        "favorite": bool(track.get("favorite")),
        "created_at": track.get("created_at"),
        # 分轨结果：同一次提取的多条音轨共享 group_id，stem_name 是这条轨道的音轨名
        "group_id": track.get("group_id") or None,
        "stem_name": track.get("stem_name") or None,
        # 歌词时间轴（生成时由模型对齐算出；纯器乐或算失败时为 null）
        "has_lrc": bool(track.get("lrc_text")),
        "lrc_url": f"/api/tracks/{track['id']}/lrc" if track.get("lrc_text") else None,
        "audio_url": f"/api/audio/{track['id']}" if succeeded else None,
        "download_url": f"/api/audio/{track['id']}?download=1" if succeeded else None,
        # 版本号让前端在换封面后自动失效缓存：优先 updated_at，老数据退回 created_at
        "cover_url": (
            f"/api/tracks/{track['id']}/cover?v="
            f"{track.get('updated_at') or track.get('created_at')}"
        ) if track.get("cover_path") else None,
    }
