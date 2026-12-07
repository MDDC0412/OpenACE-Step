"""上传音频的分析：时长 / 节拍（BPM）/ 调性。

用 librosa 在 CPU 上算，只截前 60 秒（足够判断节拍与调性，长曲子不必全量解码）。
librosa 是可选依赖：没装或解码失败时返回空值并记日志，**不影响上传本身**。
"""

from __future__ import annotations

import io
import logging
from typing import Any

logger = logging.getLogger("webui.analysis")

# 只分析开头这么多秒：够判断节拍/调性，避免长曲子解码几十秒
ANALYSIS_SECONDS = 60.0
SAMPLE_RATE = 22050
# 节拍合理区间；超出就按倍频折回来（librosa 常把 70 BPM 报成 140）
BPM_RANGE = (40.0, 220.0)

# Krumhansl-Schmuckler 调性轮廓
_MAJOR_PROFILE = (6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88)
_MINOR_PROFILE = (6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17)
_KEY_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")

EMPTY_RESULT: dict[str, Any] = {"bpm": None, "key_scale": "", "duration": None}


def probe_duration(data: bytes) -> float | None:
    """用 soundfile 读真实时长（mp3 也能读）；失败返回 ``None``。"""
    try:
        import soundfile as sf
    except (ImportError, OSError) as exc:  # 没装 soundfile 或缺 libsndfile 动态库
        logger.warning("soundfile 不可用，跳过时长读取：%s", exc)
        return None
    try:
        info = sf.info(io.BytesIO(data))
        return round(float(info.duration), 2) if info.duration else None
    except Exception as exc:  # noqa: BLE001 - 读不出时长不算错误（如 m4a/aac 容器）
        logger.warning("读取音频时长失败：%s", exc)
        return None


def _estimate_tempo(y: Any, sr: int) -> int | None:
    """估计 BPM：librosa 的节拍跟踪 + 倍频折回合理区间。"""
    import librosa

    tempo, _ = librosa.beat.beat_track(y=y, sr=sr)
    value = float(tempo[0]) if hasattr(tempo, "__len__") else float(tempo)
    if value <= 0:
        return None
    low, high = BPM_RANGE
    while value < low:
        value *= 2
    while value > high:
        value /= 2
    return int(round(value))


def _estimate_key(y: Any, sr: int) -> str:
    """估计调性：chroma 均值与 Krumhansl 轮廓做相关，返回如 ``D minor``。"""
    import librosa
    import numpy as np

    chroma = librosa.feature.chroma_cqt(y=y, sr=sr)
    profile = chroma.mean(axis=1)
    best_score = -1.0
    best_name = ""
    for index in range(12):
        for label, reference in (("major", _MAJOR_PROFILE), ("minor", _MINOR_PROFILE)):
            score = float(np.corrcoef(profile, np.roll(np.asarray(reference), index))[0, 1])
            if score > best_score:
                best_score = score
                best_name = f"{_KEY_NAMES[index]} {label}"
    return best_name


def analyze_audio(data: bytes) -> dict[str, Any]:
    """分析音频，返回 ``{"bpm", "key_scale", "duration"}``；失败返回空值。"""
    result = dict(EMPTY_RESULT)
    result["duration"] = probe_duration(data)
    try:
        import librosa
    except (ImportError, OSError) as exc:  # 缺 librosa 或它依赖的动态库
        logger.warning("librosa 不可用，跳过节拍/调性分析：%s", exc)
        return result
    try:
        y, sr = librosa.load(io.BytesIO(data), sr=SAMPLE_RATE, mono=True, duration=ANALYSIS_SECONDS)
    except Exception as exc:  # noqa: BLE001 - 解码失败时保留时长结论
        logger.warning("音频解码失败，跳过分析：%s", exc)
        return result
    if getattr(y, "size", 0) == 0:
        return result
    try:
        result["bpm"] = _estimate_tempo(y, sr)
        result["key_scale"] = _estimate_key(y, sr)
    except Exception as exc:  # noqa: BLE001 - 分析失败不影响上传
        logger.warning("节拍/调性分析失败：%s", exc)
    return result
