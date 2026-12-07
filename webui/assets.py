"""翻唱/重绘的输入素材（源音频、参考音频）落盘与临时镜像。

这些素材是「输入」而不是「作品」，所以**不进作品库**：只存在
``data/assets/<asset_id>.<ext>``，配一个同名 ``.json`` 记录元数据。

上游有个硬约束：``/release_task`` 的 ``src_audio_path`` / ``reference_audio_path``
只接受**系统临时目录内**的绝对路径（见 ``acestep/api/http/release_task_audio_paths.py``），
传 ``D:\\...`` 会直接 400。因此提交前要把素材复制到 ``%TEMP%`` 下再上送，
这份副本由 :func:`mirror_for_backend` 负责。
"""

from __future__ import annotations

import json
import logging
import re
import shutil
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

from webui.audio import normalize_format
from webui.config import Settings

logger = logging.getLogger("webui.assets")

# 素材 id 只允许 32 位小写十六进制，从源头上掐掉路径穿越
ASSET_ID_RE = re.compile(r"^[a-f0-9]{32}$")
# 临时镜像保留时长：够一次生成任务读完即可，超时清掉免得堆垃圾
MIRROR_TTL_SECONDS = 6 * 3600
# 素材（源音频/参考音频）保留时长：用户可能几天后才回来接着改，留 7 天
ASSET_TTL_SECONDS = 7 * 24 * 3600


def new_asset_id() -> str:
    """Return a fresh asset identifier (32 hex chars)."""
    return uuid.uuid4().hex


def is_valid_asset_id(asset_id: str | None) -> bool:
    """Whether ``asset_id`` looks like an id this module could have issued."""
    return bool(asset_id) and bool(ASSET_ID_RE.match(asset_id))


def _meta_path(settings: Settings, asset_id: str) -> Path:
    """Path of the metadata sidecar for one asset."""
    return settings.assets_dir / f"{asset_id}.json"


def asset_file(settings: Settings, asset_id: str) -> Path | None:
    """Resolve the audio file of an asset, refusing invalid ids or missing files.

    Args:
        settings: Runtime settings providing the assets directory.
        asset_id: Asset identifier from the request.

    Returns:
        Absolute path of the audio file, or ``None`` when it cannot be served.
    """
    if not is_valid_asset_id(asset_id):
        return None
    meta = load_asset(settings, asset_id)
    if meta is None:
        return None
    path = settings.assets_dir / f"{asset_id}.{normalize_format(meta.get('format'))}"
    try:
        path.resolve().relative_to(settings.assets_dir.resolve())
    except ValueError:
        return None
    return path if path.is_file() else None


def save_asset(
    settings: Settings,
    payload: bytes,
    filename: str,
    audio_format: str,
    duration: float | None,
) -> dict[str, Any]:
    """Store one uploaded asset and its metadata.

    Args:
        settings: Runtime settings providing the assets directory.
        payload: Raw audio bytes.
        filename: Original file name, shown in the UI.
        audio_format: Normalized format name.
        duration: Source duration in seconds, or ``None`` when it could not be read.

    Returns:
        The stored asset metadata dict.
    """
    asset_id = new_asset_id()
    fmt = normalize_format(audio_format)
    settings.assets_dir.mkdir(parents=True, exist_ok=True)
    target = settings.assets_dir / f"{asset_id}.{fmt}"
    target.write_bytes(payload)
    meta: dict[str, Any] = {
        "id": asset_id,
        "filename": (filename or "").strip()[:200] or "未命名音频",
        "format": fmt,
        "duration": round(float(duration), 2) if duration else None,
        "size": len(payload),
        "created_at": int(time.time() * 1000),
    }
    _meta_path(settings, asset_id).write_text(
        json.dumps(meta, ensure_ascii=False), encoding="utf-8"
    )
    return meta


def load_asset(settings: Settings, asset_id: str | None) -> dict[str, Any] | None:
    """Return asset metadata, or ``None`` when the id is invalid or unknown."""
    if not is_valid_asset_id(asset_id):
        return None
    meta_path = _meta_path(settings, str(asset_id))
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return meta if isinstance(meta, dict) else None


def delete_asset(settings: Settings, asset_id: str) -> bool:
    """Delete an asset's audio and metadata; returns whether anything was removed.

    先删音频，只有音频确实不在了才删元数据：否则会留下「没有记录、也没法再删」的孤儿文件
    （``asset_file`` 依赖元数据才能解析路径，清理任务也只扫描 ``*.json``）。
    """
    path = asset_file(settings, asset_id)
    meta_path = _meta_path(settings, asset_id)
    removed = False
    audio_gone = True
    if path is not None and path.exists():
        try:
            path.unlink()
            removed = True
        except OSError as exc:  # 被占用时不要假装删掉了
            audio_gone = False
            logger.warning("删除素材音频失败 %s：%s", path, exc)
    if audio_gone and meta_path.exists():
        try:
            meta_path.unlink()
            removed = True
        except OSError as exc:
            logger.warning("删除素材元数据失败 %s：%s", meta_path, exc)
    return removed


def public_asset(meta: dict[str, Any]) -> dict[str, Any]:
    """Convert stored metadata into the JSON shape the frontend consumes."""
    asset_id = str(meta.get("id") or "")
    return {
        "id": asset_id,
        "filename": meta.get("filename") or "未命名音频",
        "format": normalize_format(meta.get("format")),
        "duration": meta.get("duration"),
        "size": meta.get("size"),
        "url": f"/api/assets/{asset_id}",
    }


def mirror_dir() -> Path:
    """Directory holding the ``%TEMP%`` copies handed to the backend."""
    return Path(tempfile.gettempdir()) / "acestep_bridge_assets"


def mirror_for_backend(settings: Settings, meta: dict[str, Any]) -> Path | None:
    """Copy an asset into the system temp dir and return the path to hand upstream.

    Upstream rejects absolute paths that live outside the temp dir, so the bridge
    keeps its own copy under ``%TEMP%/acestep_bridge_assets`` and submits that.

    Args:
        settings: Runtime settings providing the assets directory.
        meta: Asset metadata as returned by :func:`load_asset`.

    Returns:
        Absolute temp path, or ``None`` when the stored file is gone.
    """
    asset_id = str(meta.get("id") or "")
    source = settings.assets_dir / f"{asset_id}.{normalize_format(meta.get('format'))}"
    if not source.is_file():
        return None
    target_dir = mirror_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / source.name
    try:
        # 用 copyfile 而不是 copy2：不要保留源文件的 mtime，
        # 否则临时副本的 mtime 是「素材上传时间」，cleanup_mirrors 会提前/延后清理
        shutil.copyfile(source, target)
    except OSError as exc:
        logger.error("复制素材到临时目录失败 %s：%s", source, exc)
        return None
    return target


def cleanup_mirrors(ttl_seconds: int = MIRROR_TTL_SECONDS) -> int:
    """Delete stale temp mirrors and return how many files were removed.

    Args:
        ttl_seconds: Files older than this are removed.

    Returns:
        Number of removed files.
    """
    directory = mirror_dir()
    if not directory.is_dir():
        return 0
    deadline = time.time() - ttl_seconds
    removed = 0
    for entry in directory.iterdir():
        try:
            if entry.is_file() and entry.stat().st_mtime < deadline:
                entry.unlink()
                removed += 1
        except OSError:
            continue
    return removed


def cleanup_assets(settings: Settings, ttl_seconds: int = ASSET_TTL_SECONDS) -> int:
    """Delete assets uploaded longer than ``ttl_seconds`` ago; returns the count.

    素材只在创作时用一次，但用户可能过几天才回来接着改，所以给一个较长的保留期，
    过期由启动时的清理兜底，避免 ``data/assets`` 无限增长。

    Args:
        settings: Runtime settings providing the assets directory.
        ttl_seconds: Retention period for uploaded assets.

    Returns:
        Number of assets removed.
    """
    directory = settings.assets_dir
    if not directory.is_dir():
        return 0
    deadline = int((time.time() - ttl_seconds) * 1000)
    removed = 0
    for meta_path in directory.glob("*.json"):
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            created_at = int(meta.get("created_at") or 0) if isinstance(meta, dict) else 0
        except (OSError, ValueError, TypeError):
            # 手工改坏/截断的 sidecar 不该让整个清理流程崩掉
            continue
        if created_at > deadline:
            continue
        if delete_asset(settings, str(meta.get("id") or "")):
            removed += 1
    return removed

