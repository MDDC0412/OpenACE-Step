"""task_type 能力校验与上游 payload 组装。

把「这次请求到底能不能在本机跑」的判断集中在这里，好处是：
路由层只负责 HTTP 语义，能力边界只有一处定义，前端拿到的错误也统一是中文。

本机只有 2B turbo 模型（6GB 显存），它能做的 task_type 见
``acestep/constants.py:TASK_TYPES_TURBO``；lego / extract / complete 必须换 base 模型，
这里直接拒绝，不生成任何「假可用」的请求。
"""

from __future__ import annotations

import logging
from typing import Any

from webui import assets
from webui.config import Settings
from webui.schemas import GenerateRequest

logger = logging.getLogger("webui.tasks")

#: 当前 turbo 模型真实支持的任务类型（与上游 TASK_TYPES_TURBO 对齐）
TURBO_TASKS = ("text2music", "cover", "repaint")
#: 需要 base 模型的任务类型 → 中文名（用于给出诚实的拒绝理由）
BASE_ONLY_TASKS = {"lego": "加层", "extract": "提取分轨", "complete": "续写"}

#: 重绘选区的最小长度，太短模型没法有效重绘
MIN_REGION_SECONDS = 0.5
#: 重绘区间允许比源音频长一点点（浮点误差/末帧对齐）
REGION_END_SLACK = 0.5


class TaskError(ValueError):
    """请求在当前模型上不可执行。消息是可直接展示给用户的中文。"""


def _asset(settings: Settings, asset_id: str | None, role: str) -> dict[str, Any]:
    """Load one asset or raise with a message naming ``role`` (源音频 / 参考音频)."""
    if not asset_id:
        raise TaskError(f"{role}不能为空，请先上传音频")
    meta = assets.load_asset(settings, asset_id)
    if meta is None:
        raise TaskError(f"{role}已失效，请重新上传")
    return meta


def _mirror(settings: Settings, meta: dict[str, Any], role: str) -> str:
    """Return the temp-dir path upstream accepts, or raise when the copy failed."""
    path = assets.mirror_for_backend(settings, meta)
    if path is None:
        raise TaskError(f"{role}文件已丢失，请重新上传")
    return str(path)


def _clamp(value: float, low: float, high: float) -> float:
    """Clamp ``value`` into ``[low, high]``."""
    return max(low, min(high, float(value)))


def _apply_cover(payload: dict[str, Any], body: GenerateRequest) -> None:
    """翻唱：源音频 + 「还原强度」（越高越接近原曲）。"""
    payload["audio_cover_strength"] = round(_clamp(body.audio_cover_strength, 0.0, 1.0), 2)
    # 源音频固定一条，批量只会得到重复的翻唱，没意义
    payload["batch_size"] = 1


def _apply_repaint(
    payload: dict[str, Any], body: GenerateRequest, duration: float | None
) -> None:
    """局部重绘：必须给区间；显式掩码才真的只改这一段。"""
    start = body.repainting_start
    end = body.repainting_end
    if start is None or end is None:
        raise TaskError("请先在波形上选择要重绘的区间")
    if start < 0:
        raise TaskError("重绘起点不能小于 0")
    if end - start < MIN_REGION_SECONDS:
        raise TaskError(f"重绘区间至少 {MIN_REGION_SECONDS:g} 秒")
    if duration and end > duration + REGION_END_SLACK:
        raise TaskError(f"重绘区间超出音频长度（音频共 {duration:.1f} 秒）")
    payload["repainting_start"] = round(float(start), 2)
    payload["repainting_end"] = round(float(end), 2)
    # explicit = 用选区生成 0/1 掩码；auto 会让模型自己决定改哪里，等于没选区
    payload["chunk_mask_mode"] = "explicit"
    payload["repaint_mode"] = "balanced"
    # strength 越高改动越大（0=尽量保留原曲，1=纯扩散）
    payload["repaint_strength"] = round(_clamp(body.repaint_strength, 0.0, 1.0), 2)
    payload["batch_size"] = 1


def build_payload(body: GenerateRequest, settings: Settings) -> dict[str, Any]:
    """校验能力边界并组装上游 ``/release_task`` 的 payload。

    Args:
        body: 前端提交的生成请求。
        settings: 运行时配置（提供素材目录）。

    Returns:
        可直接 POST 给上游的 payload 字典。

    Raises:
        TaskError: 任务类型不支持、缺素材、区间非法或素材文件已丢失。
    """
    task_type = body.task_type
    if task_type in BASE_ONLY_TASKS:
        label = BASE_ONLY_TASKS[task_type]
        raise TaskError(
            f"「{label}」需要 base 模型（2B），本机当前只有 turbo 模型；"
            "下载 base 并切换模型后才能用"
        )
    if task_type not in TURBO_TASKS:
        raise TaskError(f"不支持的创作类型：{task_type}")

    payload = body.to_backend_payload(settings)

    if body.reference_asset_id:
        reference = _asset(settings, body.reference_asset_id, "参考音频")
        payload["reference_audio_path"] = _mirror(settings, reference, "参考音频")

    if task_type == "text2music":
        # 纯文本生成：时长由用户决定，不加任何 src_audio
        return payload

    source = _asset(settings, body.src_asset_id, "源音频")
    payload["src_audio_path"] = _mirror(settings, source, "源音频")
    source_duration = source.get("duration")
    if isinstance(source_duration, (int, float)) and source_duration > 0:
        # 上游会把输出时长锁定到源音频，这里同步一下，落库与进度提示才准确
        payload["audio_duration"] = float(source_duration)

    if task_type == "cover":
        _apply_cover(payload, body)
    else:
        _apply_repaint(
            payload,
            body,
            source_duration if isinstance(source_duration, (int, float)) else None,
        )
    logger.info(
        "组装高级编辑任务：task_type=%s 源音频=%s 时长=%s 区间=%s-%s",
        task_type,
        payload["src_audio_path"],
        payload.get("audio_duration"),
        payload.get("repainting_start"),
        payload.get("repainting_end"),
    )
    return payload
