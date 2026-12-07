"""Headless ACE-Step backend launcher with low-VRAM defaults.

Why this exists
---------------
The upstream API server (``acestep.api_server``) never passes ``quantization`` to
``initialize_service``. The Gradio UI does, and the official GPU tier table says
6-8GB cards need INT8 quantization plus CPU offloading. Without quantization the
2B DiT does not fit next to the VAE on this machine: DiT offload between steps
crashes in ``c10.dll`` and keeping it resident leaves no VRAM for VAE decoding.

This launcher only *injects a default*: it wraps ``initialize_service`` so that a
quantization mode is supplied when the caller did not provide that argument in
any form. Explicit ``quantization=None`` (used by ``/v1/reinitialize`` to disable
quantization) is preserved. All other behaviour is untouched upstream code.

Environment variables
---------------------
ACESTEP_QUANTIZATION
    Quantization mode, default ``int8_weight_only``. Accepts the upstream CLI
    names (``int8_weight_only`` / ``fp8_weight_only`` / ``w8a8_dynamic``) and
    the disable aliases (``none`` / ``null`` / empty). An invalid value aborts
    startup with a clear message instead of failing mid-generation.
"""

from __future__ import annotations

import argparse
import functools
import inspect
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _load_project_env() -> None:
    """Load ``.env`` from the project root before reading launcher settings.

    The upstream API server loads ``.env`` as a side effect of importing
    ``acestep.api_server``, which happens *after* this module reads
    ``ACESTEP_QUANTIZATION``. Loading it explicitly keeps ``.env`` authoritative
    for the launcher too (``override=False``, same as upstream).
    """
    try:
        from dotenv import load_dotenv
    except ImportError:  # pragma: no cover - dotenv ships with requirements
        return
    env_path = PROJECT_ROOT / ".env"
    if env_path.exists():
        load_dotenv(env_path, override=False)


def _tier_wants_quantization() -> bool:
    """按本机显存档位判断上游是否默认需要量化。

    上游的 ``gpu_config`` 会用 ``torch.cuda.get_device_properties`` 读真实显存并给出档位，
    低显存档位 ``quantization_default=True``（不量化放不下），大显存档位为 ``False``。
    探测失败时保守返回 True（宁可按低显存处理，也不要 OOM）。

    Returns:
        True 表示应注入 INT8 作为默认量化方式。
    """
    try:
        from acestep.gpu_config import get_gpu_config

        return bool(getattr(get_gpu_config(), "quantization_default", True))
    except Exception:  # noqa: BLE001 - 探测链路上的任何异常都不该阻止后端启动
        return True


def _read_quantization_default() -> str | None:
    """Validate ``ACESTEP_QUANTIZATION`` once, at startup.

    未显式设置（或留空）时跟随本机显存档位自动决定：低显存 → INT8，
    大显存 → 不量化。显式写值仍然优先，方便手动覆盖。

    Returns:
        Canonical quantization mode, or ``None`` when disabled.

    Raises:
        SystemExit: If the environment value is not a supported mode.
    """
    from acestep.cli_args import parse_quantization_arg

    raw = os.getenv("ACESTEP_QUANTIZATION")
    if raw is None or raw.strip() == "":
        mode = "int8_weight_only" if _tier_wants_quantization() else None
        print(f"[launcher] ACESTEP_QUANTIZATION 未设置，按本机显存档位自动选择：{mode or '不量化'}")
        return mode
    try:
        return parse_quantization_arg(raw)
    except argparse.ArgumentTypeError as exc:
        raise SystemExit(f"[launcher] invalid ACESTEP_QUANTIZATION={raw!r}: {exc}") from exc


def _install_quantization_default(quantization: str | None) -> None:
    """Patch ``initialize_service`` to supply a default quantization mode.

    Args:
        quantization: Canonical mode to inject, or ``None`` to leave upstream
            behaviour untouched.
    """
    if quantization is None:
        print("[launcher] quantization injection disabled")
        return

    from acestep.core.generation.handler.init_service_orchestrator import (
        InitServiceOrchestratorMixin,
    )

    original = InitServiceOrchestratorMixin.initialize_service
    signature = inspect.signature(original)

    @functools.wraps(original)
    def patched(self, *args, **kwargs):
        bound = signature.bind_partial(self, *args, **kwargs)
        if "quantization" not in bound.arguments:
            kwargs["quantization"] = quantization
            print(f"[launcher] quantization default applied: {quantization}")
        return original(self, *args, **kwargs)

    InitServiceOrchestratorMixin.initialize_service = patched


def main() -> None:
    """Install the patch, then start the upstream API server."""
    os.chdir(PROJECT_ROOT)
    if str(PROJECT_ROOT) not in sys.path:
        sys.path.insert(0, str(PROJECT_ROOT))
    _load_project_env()
    _install_quantization_default(_read_quantization_default())
    # 生成时顺便产出 LRC 歌词时间戳（同样只是补丁，不改上游源码）
    from webui import lrc_support

    lrc_support.install()
    from acestep.api_server import main as api_main

    api_main()


if __name__ == "__main__":
    main()
