"""让上游 API 在生成时顺便产出 LRC 歌词时间戳（不改 acestep 源码）。

背景：ACE-Step 自带 ``handler.get_lyric_timestamp``（DiT 交叉注意力对齐，**不依赖 5Hz LM**），
但只有 Gradio 用了它；HTTP API 的成功响应和 ``/query_result`` 都没有 LRC 字段。
本模块用「启动器 monkeypatch」的手法补上（和 ``backend_launch.py`` 注入 INT8 是同一套思路）：

1. 包 ``select_generation_handler``：记下当前 handler（对齐要用它）；
2. 包 ``build_generation_success_response``：生成成功时算 LRC，塞进 payload 的 ``lrc_list``；
3. 包 ``query_result_service._build_store_result_payload``：把 ``lrc_list[i]`` 透到每个结果项。

任何一步失败都只是「没有 LRC」，绝不影响出歌。
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any

logger = logging.getLogger("webui.lrc")

#: 对齐要用的张量（生成结果的 extra_outputs 里）
REQUIRED_TENSORS = (
    "pred_latents",
    "encoder_hidden_states",
    "encoder_attention_mask",
    "context_latents",
    "lyric_token_idss",
)
#: 潜变量帧率：25Hz（duration 缺省时用它换算秒数）
LATENT_FPS = 25.0
#: 纯器乐的歌词约定；这类不需要 LRC
INSTRUMENTAL_MARKERS = {"[instrumental]", "[inst]", ""}
#: 对齐采样的种子：退化时换几个再试（每次约 2 秒）
LRC_SEEDS = (42, 7, 123)
#: LRC 时间戳行
_STAMP = re.compile(r"^\[(\d{2}):(\d{2}(?:\.\d+)?)\]")

_handler_box: dict[str, Any] = {"handler": None}


def install() -> None:
    """Install all three patches. Safe to call twice (idempotent by marker)."""
    global _installed
    if _installed:
        return
    _patch_handler_capture()
    _patch_success_payload()
    _patch_query_result()
    _installed = True
    logger.info("LRC 支持已安装（生成时自动算歌词时间戳）")


_installed = False


def _patch_handler_capture() -> None:
    """记录生成时实际使用的 handler（对齐要靠它）。"""
    import acestep.api.job_model_selection as selection

    original = selection.select_generation_handler

    def patched(**kwargs):
        handler, name = original(**kwargs)
        _handler_box["handler"] = handler
        return handler, name

    patched._lrc_patched = True  # type: ignore[attr-defined]
    selection.select_generation_handler = patched


def _patch_success_payload() -> None:
    """生成成功时算 LRC，写进 payload（失败只记日志）。"""
    import acestep.api.job_blocking_generation as blocking

    original = blocking.build_generation_success_response

    def patched(**kwargs):
        payload = original(**kwargs)
        try:
            texts = _build_lrc_list(kwargs.get("result"), kwargs.get("params"), kwargs.get("audio_duration"))
            if any(texts):
                payload["lrc_list"] = texts
        except Exception:  # noqa: BLE001 - LRC 是增强功能，绝不能影响出歌
            logger.warning("LRC 计算失败，已跳过", exc_info=True)
        return payload

    patched._lrc_patched = True  # type: ignore[attr-defined]
    blocking.build_generation_success_response = patched


def _patch_query_result() -> None:
    """把 payload 里的 lrc_list 透到 /query_result 的每个结果项上。"""
    import acestep.api.http.query_result_service as service

    original = service._build_store_result_payload  # noqa: SLF001 - 上游私有函数，补丁层只能这么接

    def patched(task_id: str, record: Any, map_status, get_log_last_message):
        out = original(task_id, record, map_status, get_log_last_message)
        try:
            lrc_list = (getattr(record, "result", None) or {}).get("lrc_list") or []
            if not lrc_list:
                return out
            items = json.loads(out.get("result") or "[]")
            if not isinstance(items, list):
                return out
            for index, item in enumerate(items):
                if isinstance(item, dict) and index < len(lrc_list) and lrc_list[index]:
                    item["lrc"] = lrc_list[index]
            out["result"] = json.dumps(items, ensure_ascii=False)
        except Exception:  # noqa: BLE001 - 响应整形失败就退回原样
            logger.warning("query_result 附加 LRC 失败，已跳过", exc_info=True)
        return out

    patched._lrc_patched = True  # type: ignore[attr-defined]
    service._build_store_result_payload = patched  # noqa: SLF001


def _build_lrc_list(result: Any, params: Any, audio_duration: Any) -> list[str]:
    """Return one LRC text per generated sample (empty string when not applicable)."""
    audios = list(getattr(result, "audios", []) or [])
    count = max(1, len(audios))
    lyrics = (getattr(params, "lyrics", "") or "").strip()
    if not lyrics or lyrics.lower() in INSTRUMENTAL_MARKERS:
        return [""] * count
    extra = getattr(result, "extra_outputs", {}) or {}
    if any(extra.get(name) is None for name in REQUIRED_TENSORS):
        logger.info("生成结果里没有对齐所需的张量（可能开了 ACESTEP_SAVE_MEMORY），跳过 LRC")
        return [""] * count
    handler = _handler_box.get("handler")
    if handler is None:
        logger.info("还没拿到 DiT handler，跳过 LRC")
        return [""] * count

    latent_frames = int(extra["pred_latents"].shape[1])
    duration = float(audio_duration) if isinstance(audio_duration, (int, float)) and audio_duration > 0 else latent_frames / LATENT_FPS
    steps = int(getattr(params, "inference_steps", 8) or 8)
    language = (getattr(params, "vocal_language", "") or "en").strip() or "en"

    texts: list[str] = []
    for index in range(count):
        texts.append(_align_one(handler, extra, index, duration, language, steps))
    return texts


def _align_one(
    handler: Any,
    extra: dict[str, Any],
    index: int,
    duration: float,
    language: str,
    steps: int,
) -> str:
    """Align one sample, trying several seeds and keeping the best-looking result.

    对齐质量本身不稳定（模型没把歌词唱清楚时会退化），所以多试几个采样种子，
    按「不同时间戳数量 + 是否递增 + 覆盖跨度」挑最好的；全都不像样就不出 LRC。
    """
    best_text = ""
    best_score = (0, 0, 0.0)
    for seed in LRC_SEEDS:
        try:
            outcome = handler.get_lyric_timestamp(
                pred_latent=extra["pred_latents"][index:index + 1],
                encoder_hidden_states=extra["encoder_hidden_states"][index:index + 1],
                encoder_attention_mask=extra["encoder_attention_mask"][index:index + 1],
                context_latents=extra["context_latents"][index:index + 1],
                lyric_token_ids=extra["lyric_token_idss"][index:index + 1],
                total_duration_seconds=duration,
                vocal_language=language,
                inference_steps=steps,
                seed=seed,
            )
            text = ((outcome or {}).get("lrc_text") or "").strip()
            if not text:
                continue
            score = _lrc_score(text)
            if score > best_score:
                best_text, best_score = text, score
            # 明显可用就不必再试更多种子（省 2–4 秒）
            if not looks_degenerate(text) and score[0] >= 3:
                logger.info("LRC 已生成（seed=%s，%d 行）", seed, text.count("\n") + 1)
                return text
        except Exception:  # noqa: BLE001 - 单次失败不影响其它尝试
            logger.warning("第 %d 条样本 LRC 第 %s 次尝试失败", index + 1, seed, exc_info=True)

    if best_text and not looks_degenerate(best_text):
        logger.info("LRC 已生成（多个种子里取最好的，%d 行）", best_text.count("\n") + 1)
        return best_text
    logger.warning("第 %d 条样本的对齐一直不准，这次不出 LRC", index + 1)
    return ""


def _lrc_score(lrc_text: str) -> tuple[int, int, float]:
    """Quality proxy: ``(distinct_timestamp_count, monotonic, time_span)``."""
    stamps = _stamps(lrc_text)
    if not stamps:
        return (0, 0, 0.0)
    monotonic = int(all(later >= earlier for earlier, later in zip(stamps, stamps[1:])))
    return (len(set(stamps)), monotonic, max(stamps) - min(stamps))


def _stamps(lrc_text: str) -> list[float]:
    """Parse the timestamps (seconds) out of an LRC text."""
    stamps: list[float] = []
    for line in lrc_text.splitlines():
        match = _STAMP.match(line.strip())
        if match:
            stamps.append(int(match.group(1)) * 60 + float(match.group(2)))
    return stamps


def looks_degenerate(lrc_text: str) -> bool:
    """Heuristic: a usable LRC should have several distinct, increasing timestamps.

    模型没把歌词唱清楚时，对齐会把整首歌词压到同一个时刻（例如全 0:00 或全在结尾），
    这种结果对用户没用，宁可不给，也不要把假时间轴塞进导出文件。

    Args:
        lrc_text: 上游返回的 LRC 文本。

    Returns:
        ``True`` 表示明显退化（只有一个时刻，或时间戳不递增）。
    """
    stamps = _stamps(lrc_text)
    if len(stamps) < 2:
        return True
    if len(set(stamps)) <= max(1, len(stamps) // 2):
        return True
    return any(later < earlier for earlier, later in zip(stamps, stamps[1:]))
