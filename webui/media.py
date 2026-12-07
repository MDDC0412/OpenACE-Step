"""上传类请求的共用处理：base64 解码与音频格式白名单。

`/api/upload`（进作品库）与 `/api/assets`（翻唱/重绘的输入素材）走同一套规则，
所以放在这里，避免两处各写一份、改一边忘一边。
"""

from __future__ import annotations

import base64
import binascii
from pathlib import Path

MAX_UPLOAD_BYTES = 40 * 1024 * 1024

# 扩展名 → 归一化格式名（与 audio.ALLOWED_FORMATS 对齐）
EXT_BY_SUFFIX = {
    "mp3": "mp3",
    "flac": "flac",
    "wav": "wav",
    "aac": "aac",
    "m4a": "aac",
    "opus": "opus",
    "ogg": "opus",
}
EXT_BY_MIME = {
    "audio/mpeg": "mp3",
    "audio/mp3": "mp3",
    "audio/flac": "flac",
    "audio/x-flac": "flac",
    "audio/wav": "wav",
    "audio/x-wav": "wav",
    "audio/aac": "aac",
    "audio/mp4": "aac",
    "audio/x-m4a": "aac",
    "audio/opus": "opus",
    "audio/ogg": "opus",
}


class MediaError(ValueError):
    """上传内容不合法（非 base64、过大、格式不在白名单）。消息面向用户，是中文。"""


def decode_base64_audio(data: str) -> bytes:
    """把 base64（可带 data URL 前缀）解成字节，并校验大小。

    Args:
        data: 前端传来的 base64 文本，允许 ``data:audio/mpeg;base64,...`` 形式。

    Returns:
        解码后的原始字节。

    Raises:
        MediaError: 内容为空、不是合法 base64 或超过 :data:`MAX_UPLOAD_BYTES`。
    """
    payload = data.split(",", 1)[1] if data.startswith("data:") and "," in data else data
    # 先按字符串长度粗判，避免为了校验大小先解出一大坨内存
    if len(payload) * 3 // 4 > MAX_UPLOAD_BYTES + 4:
        raise MediaError(f"音频不能超过 {MAX_UPLOAD_BYTES // (1024 * 1024)}MB")
    try:
        raw = base64.b64decode(payload, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise MediaError("音频数据不是合法的 base64") from exc
    if not raw:
        raise MediaError("音频内容为空")
    if len(raw) > MAX_UPLOAD_BYTES:
        raise MediaError(f"音频不能超过 {MAX_UPLOAD_BYTES // (1024 * 1024)}MB")
    return raw


def resolve_format(mime: str, filename: str) -> str:
    """根据 MIME 或扩展名确定音频格式。

    Args:
        mime: 客户端声明的 MIME，可含 ``; charset=...``，可留空。
        filename: 原始文件名，用于兜底判断扩展名。

    Returns:
        归一化格式名，取值在 ``{"mp3","flac","wav","aac","opus"}`` 内。

    Raises:
        MediaError: MIME 与扩展名都不在白名单里。
    """
    normalized = (mime or "").split(";")[0].strip().lower()
    if normalized in EXT_BY_MIME:
        return EXT_BY_MIME[normalized]
    suffix = Path(filename or "").suffix.lower().lstrip(".")
    if suffix in EXT_BY_SUFFIX:
        return EXT_BY_SUFFIX[suffix]
    raise MediaError("只支持 mp3 / flac / wav / m4a / aac / ogg / opus 格式的音频")
