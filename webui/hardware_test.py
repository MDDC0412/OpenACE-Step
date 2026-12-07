"""``webui.hardware`` 的单元测试：只测解析与失败降级，不依赖真实显卡。"""

from __future__ import annotations

import unittest
from unittest.mock import patch

from webui import hardware


class ReadGpuTest(unittest.TestCase):
    """nvidia-smi 探测的解析、缓存与失败降级。"""

    def setUp(self) -> None:
        hardware.reset_cache()

    def tearDown(self) -> None:
        hardware.reset_cache()

    def test_parses_name_and_memory(self) -> None:
        """正常输出 → 型号 + 显存（MiB 换算成 GB）。"""
        out = "NVIDIA GeForce RTX 3060 Laptop GPU, 6144\n"
        with patch.object(hardware.subprocess, "run", return_value=_done(out)):
            info = hardware.read_gpu()
        self.assertTrue(info.available)
        self.assertEqual(info.name, "NVIDIA GeForce RTX 3060 Laptop GPU")
        self.assertEqual(info.memory_gb, 6.0)
        self.assertEqual(info.source, "nvidia-smi")

    def test_missing_binary_falls_back(self) -> None:
        """没装驱动 / 非 NVIDIA → 不可用，不抛异常。"""
        with patch.object(hardware.subprocess, "run", side_effect=FileNotFoundError):
            info = hardware.read_gpu()
        self.assertFalse(info.available)
        self.assertIsNone(info.name)

    def test_nonzero_exit_falls_back(self) -> None:
        """nvidia-smi 返回非 0（例如驱动异常）→ 不可用。"""
        with patch.object(hardware.subprocess, "run", return_value=_done("", code=9)):
            info = hardware.read_gpu()
        self.assertFalse(info.available)

    def test_weird_memory_field_is_ignored(self) -> None:
        """显存字段不是纯数字（告警文本）→ 只保留型号。"""
        out = "NVIDIA GeForce RTX 4090, N/A\n"
        with patch.object(hardware.subprocess, "run", return_value=_done(out)):
            info = hardware.read_gpu()
        self.assertTrue(info.available)
        self.assertIsNone(info.memory_gb)

    def test_cache_avoids_repeated_probes(self) -> None:
        """30 秒内重复调用只探测一次。"""
        with patch.object(hardware.subprocess, "run", return_value=_done("GPU X, 8192\n")) as mocked:
            hardware.read_gpu()
            hardware.read_gpu()
        self.assertEqual(mocked.call_count, 1)

    def test_cache_expires(self) -> None:
        """超过缓存时长后重新探测。"""
        with patch.object(hardware.subprocess, "run", return_value=_done("GPU X, 8192\n")) as mocked:
            hardware.read_gpu(now=100.0)
            hardware.read_gpu(now=100.0 + hardware.CACHE_SECONDS + 1)
        self.assertEqual(mocked.call_count, 2)


def _done(stdout: str, code: int = 0):
    """构造 subprocess.CompletedProcess 替身。"""

    class _Result:
        returncode = code

        def __init__(self) -> None:
            self.stdout = stdout

    return _Result()


if __name__ == "__main__":
    unittest.main()
