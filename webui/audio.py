"""Audio storage and HTTP range support for the bridge.

Generated audio arrives as bytes from the upstream API and is stored under
``data/audio/YYYY-MM-DD/``. Browsers need ``Range`` support to seek, so the
service answers partial requests itself instead of relying on StaticFiles.
"""

from __future__ import annotations

import datetime as _dt
from pathlib import Path

from fastapi.responses import FileResponse, Response, StreamingResponse

from webui.config import Settings

CHUNK_SIZE = 256 * 1024
ALLOWED_FORMATS = {"mp3", "flac", "wav", "wav32", "aac", "opus"}
#: 格式 → 浏览器认的 MIME
MEDIA_TYPES = {
    "mp3": "audio/mpeg",
    "flac": "audio/flac",
    "wav": "audio/wav",
    "wav32": "audio/wav",
    "aac": "audio/aac",
    "opus": "audio/opus",
}


def normalize_format(audio_format: str | None) -> str:
    """Return a whitelisted audio format, defaulting to ``mp3``."""
    suffix = (audio_format or "").strip().lower().lstrip(".")
    return suffix if suffix in ALLOWED_FORMATS else "mp3"


def save_audio(settings: Settings, track_id: str, payload: bytes, audio_format: str) -> Path:
    """Persist generated audio bytes and return the stored path.

    Args:
        settings: Runtime settings providing the audio directory.
        track_id: Track identifier used as the file name.
        payload: Raw audio bytes.
        audio_format: Format hint; invalid values fall back to ``mp3``.

    Returns:
        Absolute path of the written file.
    """
    suffix = normalize_format(audio_format)
    day_dir = settings.audio_dir / _dt.date.today().isoformat()
    day_dir.mkdir(parents=True, exist_ok=True)
    target = day_dir / f"{track_id}.{suffix}"
    target.write_bytes(payload)
    return target


def parse_range(header: str | None, file_size: int) -> tuple[int, int] | None:
    """Parse an HTTP ``Range`` header into inclusive ``(start, end)`` bytes.

    Args:
        header: Raw header value, e.g. ``bytes=0-1023``.
        file_size: Total size of the file.

    Returns:
        ``(start, end)`` inclusive, or ``None`` when the whole file should be sent.
    """
    if not header or not header.startswith("bytes=") or "," in header:
        return None
    spec = header[len("bytes="):].strip()
    start_text, _, end_text = spec.partition("-")
    try:
        if start_text:
            start = int(start_text)
            end = int(end_text) if end_text else file_size - 1
        else:
            length = int(end_text)
            start = max(file_size - length, 0)
            end = file_size - 1
    except ValueError:
        return None
    if start < 0 or end < start or start >= file_size:
        raise ValueError(f"unsatisfiable range {header!r} for size {file_size}")
    return start, min(end, file_size - 1)


def iter_file_range(path: Path, start: int, end: int):
    """Return a generator over ``path[start:end]`` with the file opened eagerly.

    Opening here (instead of inside the generator) guarantees the file handle is
    valid before the response headers are sent, so a missing file cannot surface
    as a truncated ``206`` after the status line is already on the wire.
    """
    handle = path.open("rb")
    handle.seek(start)
    remaining = end - start + 1

    def _generate():
        try:
            nonlocal remaining
            while remaining > 0:
                chunk = handle.read(min(CHUNK_SIZE, remaining))
                if not chunk:
                    break
                remaining -= len(chunk)
                yield chunk
        finally:
            handle.close()

    return _generate()


def serve_media(path: Path, range_header: str | None, media_type: str):
    """Build a 200/206/416 response for a local media file, honouring ``Range``.

    Args:
        path: File to serve.
        range_header: Raw ``Range`` request header (may be ``None``).
        media_type: MIME type to report.

    Returns:
        ``FileResponse`` for the whole file, ``StreamingResponse`` with status 206
        for a partial request, or an empty 416 when the range is unsatisfiable.
    """
    size = path.stat().st_size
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


def resolve_audio_path(settings: Settings, audio_path: str | None) -> Path | None:
    """Resolve a stored audio path, refusing anything outside the audio dir."""
    if not audio_path:
        return None
    candidate = Path(audio_path)
    if not candidate.is_absolute():
        candidate = settings.data_dir / candidate
    resolved = candidate.resolve()
    try:
        resolved.relative_to(settings.audio_dir.resolve())
    except ValueError:
        return None
    return resolved if resolved.is_file() else None
