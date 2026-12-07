"""本机显卡信息探测：只读型号与显存总量，不初始化 CUDA 上下文。

为什么不用 ``torch.cuda``：初始化 CUDA 上下文会占显存、拖慢启动，而这里的用途只是
给界面展示「当前显卡 / 显存」以及让前端文案跟着机器走。``nvidia-smi`` 是只读查询，
不改变后端状态；取不到时（非 NVIDIA、驱动缺失、精简系统）返回 ``available=False``，
界面退回中性文案，绝不编造硬件参数。

探测结果缓存 30 秒，避免健康检查被频繁调用时反复起进程。
"""

from __future__ import annotations

import subprocess
import time
from dataclasses import dataclass
from typing import Optional

# 查询超时（秒）：nvidia-smi 正常在 100ms 内返回，3 秒足够兜底驱动卡死
SMI_TIMEOUT_SECONDS = 3.0
# 缓存时长（秒）
CACHE_SECONDS = 30.0
_QUERY = "name,memory.total"
_SMI_ARGS = ["nvidia-smi", f"--query-gpu={_QUERY}", "--format=csv,noheader,nounits"]


@dataclass(frozen=True)
class GpuInfo:
    """一张显卡的只读描述。"""

    available: bool
    name: Optional[str] = None
    memory_gb: Optional[float] = None
    source: str = "unavailable"

    def as_dict(self) -> dict:
        """转成可直接 JSON 化的 dict。"""
        return {
            "available": self.available,
            "name": self.name,
            "memory_gb": self.memory_gb,
            "source": self.source,
        }


def _unavailable() -> GpuInfo:
    """探测不可用时的统一返回值。"""
    return GpuInfo(available=False)


def _parse_line(line: str) -> GpuInfo:
    """解析 ``nvidia-smi`` 的一行 ``名称, 显存(MiB)``。"""
    parts = [part.strip() for part in line.split(",")]
    name = parts[0] if parts and parts[0] else None
    memory_gb: Optional[float] = None
    if len(parts) > 1:
        raw = parts[1]
        # nounits 下是纯数字（MiB）；显式校验，避免把告警文本当数字
        if raw.isdigit():
            memory_gb = round(int(raw) / 1024, 1)
    if name is None and memory_gb is None:
        return _unavailable()
    return GpuInfo(available=True, name=name, memory_gb=memory_gb, source="nvidia-smi")


def _query() -> GpuInfo:
    """执行一次 ``nvidia-smi`` 查询；任何失败都返回不可用。"""
    try:
        proc = subprocess.run(
            _SMI_ARGS,
            capture_output=True,
            text=True,
            timeout=SMI_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return _unavailable()
    if proc.returncode != 0:
        return _unavailable()
    line = next((item for item in proc.stdout.splitlines() if item.strip()), "")
    return _parse_line(line) if line else _unavailable()


_cache: Optional[tuple[float, GpuInfo]] = None


def read_gpu(now: Optional[float] = None) -> GpuInfo:
    """读取本机第一张显卡信息（带 30 秒缓存）。

    Args:
        now: 仅测试用，注入单调时钟当前值；正常调用不传。

    Returns:
        ``GpuInfo``；探测失败时 ``available=False``，不抛异常。
    """
    global _cache
    current = time.monotonic() if now is None else now
    if _cache is not None and current - _cache[0] < CACHE_SECONDS:
        return _cache[1]
    info = _query()
    _cache = (current, info)
    return info


def reset_cache() -> None:
    """清空缓存（测试用）。"""
    global _cache
    _cache = None
