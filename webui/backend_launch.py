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


def _read_quantization_default() -> str | None:
    """Validate ``ACESTEP_QUANTIZATION`` once, at startup.

    Returns:
        Canonical quantization mode, or ``None`` when disabled.

    Raises:
        SystemExit: If the environment value is not a supported mode.
    """
    from acestep.cli_args import parse_quantization_arg

    raw = os.getenv("ACESTEP_QUANTIZATION", "int8_weight_only")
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
