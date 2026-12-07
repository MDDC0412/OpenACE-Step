"""task_type 能力校验与上游 payload 组装。

把「这次请求到底能不能在本机跑、要用哪个模型」的判断集中在这里，路由层只负责 HTTP 语义。

本机 6GB 显存只能常驻一个 DiT：
- turbo：``text2music / cover / repaint``
- base：上面三种 + ``extract / lego / complete``

能力边界优先采用上游 ``/v1/model_inventory`` 里的 ``supported_task_types``（``webui/models.py`` 缓存），
接口不可用时退回与 ``acestep/constants.py`` 一致的静态表。请求里带上 ``model`` 后，
上游会按需切换常驻模型（``ACESTEP_ON_DEMAND_MODEL_LOAD=true``）。
"""

from __future__ import annotations

import logging
from typing import Any

from webui import assets, models, stems
from webui.config import Settings
from webui.schemas import GenerateRequest

logger = logging.getLogger("webui.tasks")

#: 需要源音频的任务类型
SOURCE_REQUIRED = {"cover", "repaint", "extract", "lego", "complete"}
#: 只有 base 模型能做、用于给出诚实提示的中文名
BASE_ONLY_LABELS = {"extract": "分轨", "lego": "加层", "complete": "续写"}
#: 重绘选区的最小长度，太短模型没法有效重绘
MIN_REGION_SECONDS = 0.5
#: 重绘区间允许比源音频长一点点（浮点误差/末帧对齐）
REGION_END_SLACK = 0.5


class TaskError(ValueError):
    """请求在不支持的模型上不可执行。消息是可直接展示给用户的中文。"""


def resolve_model(task_type: str, requested: str | None) -> str:
    """Decide which DiT model this request targets.

    Args:
        task_type: Upstream task type.
        requested: Explicit model from the request (may be empty).

    Returns:
        ``"acestep-v15-turbo"`` or ``"acestep-v15-base"``.

    Raises:
        TaskError: When an unknown model name is requested.
    """
    name = (requested or "").strip()
    if name in (models.TURBO_MODEL, models.BASE_MODEL):
        return name
    if name:
        raise TaskError(f"未知模型：{name}")
    # 没指定时按任务类型选：分轨/加层/续写必须 base，其余默认 turbo
    return models.BASE_MODEL if task_type in models.BASE_ONLY_TASKS else models.TURBO_MODEL


def _check_capability(task_type: str, model: str) -> None:
    """Raise with a readable reason when ``model`` cannot run ``task_type``."""
    if task_type in models.supported_tasks(model):
        return
    label = BASE_ONLY_LABELS.get(task_type, task_type)
    if task_type in models.BASE_ONLY_TASKS:
        raise TaskError(f"「{label}」需要 base 模型，当前选的是 {model}；切到 base 后再试")
    raise TaskError(f"模型 {model} 不支持「{label}」")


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


def _source_duration(meta: dict[str, Any]) -> float | None:
    """Read a usable duration from asset metadata."""
    duration = meta.get("duration")
    return float(duration) if isinstance(duration, (int, float)) and duration > 0 else None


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


def _apply_stem(payload: dict[str, Any], body: GenerateRequest) -> None:
    """分轨 / 加层：必须指定音轨名（上游靠它决定提取或生成哪一层）。"""
    track_name = stems.normalize_name(body.track_name)
    if track_name is None:
        raise TaskError("请选择音轨（人声 / 鼓 / 贝斯 / 吉他 …）")
    payload["track_name"] = track_name
    payload["batch_size"] = 1


def _apply_complete(payload: dict[str, Any], body: GenerateRequest) -> None:
    """续写：可选指定要补的音轨类别，不指定就让模型自己判断。"""
    classes = [stems.normalize_name(name) for name in (body.track_classes or [])]
    classes = [name for name in classes if name]
    if classes:
        payload["track_classes"] = classes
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
    model = resolve_model(task_type, body.model)
    _check_capability(task_type, model)

    payload = body.to_backend_payload(settings)
    # 显式带上模型名：上游据此按需切换常驻模型（切一次约 9 秒，前端会提前预热）
    payload["model"] = model

    if body.reference_asset_id:
        reference = _asset(settings, body.reference_asset_id, "参考音频")
        payload["reference_audio_path"] = _mirror(settings, reference, "参考音频")

    if task_type not in SOURCE_REQUIRED:
        return payload

    source = _asset(settings, body.src_asset_id, "源音频")
    payload["src_audio_path"] = _mirror(settings, source, "源音频")
    duration = _source_duration(source)
    if duration:
        # 上游会把输出时长锁定到源音频，这里同步一下，落库与进度提示才准确
        payload["audio_duration"] = duration

    if task_type == "cover":
        _apply_cover(payload, body)
    elif task_type == "repaint":
        _apply_repaint(payload, body, duration)
    elif task_type in ("extract", "lego"):
        _apply_stem(payload, body)
    elif task_type == "complete":
        _apply_complete(payload, body)

    logger.info(
        "组装任务：task_type=%s model=%s 源音频=%s 时长=%s 音轨=%s 区间=%s-%s",
        task_type,
        model,
        payload["src_audio_path"],
        payload.get("audio_duration"),
        payload.get("track_name"),
        payload.get("repainting_start"),
        payload.get("repainting_end"),
    )
    return payload


def build_stem_payloads(
    body: GenerateRequest, settings: Settings, stem_names: list[str]
) -> list[tuple[str, dict[str, Any]]]:
    """Build one payload per requested stem for a single ``/api/extract`` request.

    源音频只镜像一次（N 条轨道共用一个临时路径），避免为同一条音频复制 N 份。

    Args:
        body: 基准请求（``task_type=extract``，音轨名由 ``stem_names`` 覆盖）。
        settings: 运行时配置。
        stem_names: 要提取的音轨名列表。

    Returns:
        ``[(stem_name, payload), ...]``，顺序与 ``stem_names`` 一致。

    Raises:
        TaskError: 音轨名非法、数量越界、缺源音频或能力不满足。
    """
    if not stem_names:
        raise TaskError("至少选择一条音轨")
    if len(stem_names) > stems.MAX_STEMS_PER_REQUEST:
        raise TaskError(f"一次最多提取 {stems.MAX_STEMS_PER_REQUEST} 条音轨")
    normalized = [stems.normalize_name(name) for name in stem_names]
    if any(name is None for name in normalized):
        raise TaskError("音轨名不合法")
    model = resolve_model("extract", body.model)
    _check_capability("extract", model)

    source = _asset(settings, body.src_asset_id, "源音频")
    src_path = _mirror(settings, source, "源音频")
    duration = _source_duration(source)

    result: list[tuple[str, dict[str, Any]]] = []
    for name in normalized:
        payload = body.to_backend_payload(settings)
        payload["model"] = model
        payload["src_audio_path"] = src_path
        payload["track_name"] = name
        payload["batch_size"] = 1
        if duration:
            payload["audio_duration"] = duration
        result.append((str(name), payload))
    logger.info("组装分轨任务：%s → %s（model=%s）", len(result), [n for n, _ in result], model)
    return result
