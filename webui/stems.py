"""分轨/加层可用的音轨名（上游 ``acestep/constants.py:TRACK_NAMES`` 的中文对照）。

上游的「音轨」是模型认识的固定词表，不能自由填写：extract 与 lego 都靠它决定
「要提取/生成哪一层」。这里只做词表与中文名，不掺业务逻辑。
"""

from __future__ import annotations

#: 上游词表顺序（与 acestep/constants.py:TRACK_NAMES 一致）
TRACK_NAMES: tuple[str, ...] = (
    "woodwinds",
    "brass",
    "fx",
    "synth",
    "strings",
    "percussion",
    "keyboard",
    "guitar",
    "bass",
    "drums",
    "backing_vocals",
    "vocals",
)

#: 英文词表 → 中文名（界面展示用）
TRACK_LABELS: dict[str, str] = {
    "woodwinds": "木管",
    "brass": "铜管",
    "fx": "音效",
    "synth": "合成器",
    "strings": "弦乐",
    "percussion": "打击乐",
    "keyboard": "键盘",
    "guitar": "吉他",
    "bass": "贝斯",
    "drums": "鼓",
    "backing_vocals": "和声",
    "vocals": "主唱",
}

#: 一次最多选几条（再多就等太久了：每条 ~10s，且后端是单队列）
MAX_STEMS_PER_REQUEST = 6


def normalize_name(name: str | None) -> str | None:
    """Return the upstream track name for ``name`` (trimmed/lowercased) or ``None``."""
    candidate = (name or "").strip().lower()
    return candidate if candidate in TRACK_LABELS else None


def label(name: str) -> str:
    """Chinese label for a track name, falling back to the raw name."""
    return TRACK_LABELS.get(name, name)
