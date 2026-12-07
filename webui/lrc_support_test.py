"""``webui.lrc_support`` 的单元测试：只在条件满足时算 LRC，失败不抛。"""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock

import torch

from webui import lrc_support


def _params(lyrics: str = "hello world", language: str = "en") -> SimpleNamespace:
    """最小 GenerationParams 替身。"""
    return SimpleNamespace(lyrics=lyrics, vocal_language=language, inference_steps=8)


def _extra(frames: int = 500) -> dict:
    """构造 get_lyric_timestamp 需要的五个张量。"""
    return {
        "pred_latents": torch.zeros(1, frames, 64),
        "encoder_hidden_states": torch.zeros(1, 16, 64),
        "encoder_attention_mask": torch.zeros(1, 16, dtype=torch.long),
        "context_latents": torch.zeros(1, frames, 64),
        "lyric_token_idss": torch.zeros(1, 12, dtype=torch.long),
    }


GOOD_LRC = "[00:00.00]hello\n[00:02.50]world\n[00:05.00]again"


class TestLooksDegenerate(unittest.TestCase):
    """退化判定：宁可不出 LRC，也不要假时间轴。"""

    def test_good_lrc_passes(self) -> None:
        """时间戳递增且有多个不同值 → 可用。"""
        self.assertFalse(lrc_support.looks_degenerate(GOOD_LRC))

    def test_single_timestamp_is_degenerate(self) -> None:
        """全部挤在同一秒 → 退化。"""
        self.assertTrue(lrc_support.looks_degenerate("[00:00.00]a\n[00:00.00]b\n[00:00.00]c"))

    def test_out_of_order_is_degenerate(self) -> None:
        """时间戳不递增 → 退化。"""
        self.assertTrue(lrc_support.looks_degenerate("[00:05.00]a\n[00:02.00]b"))

    def test_too_few_lines_is_degenerate(self) -> None:
        """只有一行/空串没有时间轴可言。"""
        self.assertTrue(lrc_support.looks_degenerate(""))
        self.assertTrue(lrc_support.looks_degenerate("[00:01.00]only one"))


class TestBuildLrcList(unittest.TestCase):
    """LRC 生成的前置判断。"""

    def setUp(self) -> None:
        lrc_support._handler_box["handler"] = MagicMock()
        lrc_support._handler_box["handler"].get_lyric_timestamp = MagicMock(
            return_value={"success": True, "lrc_text": GOOD_LRC}
        )
        self.addCleanup(lambda: lrc_support._handler_box.update(handler=None))

    def test_skips_instrumental(self) -> None:
        """纯器乐不该浪费时间算时间轴。"""
        result = SimpleNamespace(audios=[{"path": "a.mp3"}], extra_outputs=_extra())
        self.assertEqual(lrc_support._build_lrc_list(result, _params("[instrumental]"), 12.0), [""])
        self.assertEqual(lrc_support._build_lrc_list(result, _params(""), 12.0), [""])

    def test_skips_when_tensors_missing(self) -> None:
        """开了 save-memory 或没有张量时直接返回空，不报错。"""
        result = SimpleNamespace(audios=[{"path": "a.mp3"}], extra_outputs={"time_costs": {}})
        self.assertEqual(lrc_support._build_lrc_list(result, _params(), 12.0), [""])

    def test_generates_lrc_when_inputs_ready(self) -> None:
        """条件齐全时调用上游对齐，并把文本带回来。"""
        result = SimpleNamespace(audios=[{"path": "a.mp3"}], extra_outputs=_extra())
        out = lrc_support._build_lrc_list(result, _params("hello world"), 12.0)
        self.assertEqual(out, [GOOD_LRC])
        handler = lrc_support._handler_box["handler"]
        handler.get_lyric_timestamp.assert_called_once()
        kwargs = handler.get_lyric_timestamp.call_args.kwargs
        self.assertEqual(kwargs["total_duration_seconds"], 12.0)
        self.assertEqual(kwargs["vocal_language"], "en")
        self.assertEqual(kwargs["inference_steps"], 8)

    def test_retries_another_seed_when_degenerate(self) -> None:
        """第一个种子算出退化结果时，换种子再试，直到拿到可用时间轴。"""
        handler = lrc_support._handler_box["handler"]
        handler.get_lyric_timestamp.side_effect = [
            {"success": True, "lrc_text": "[00:00.00]a\n[00:00.00]b"},
            {"success": True, "lrc_text": GOOD_LRC},
        ]
        result = SimpleNamespace(audios=[{"path": "a.mp3"}], extra_outputs=_extra())
        out = lrc_support._build_lrc_list(result, _params("hello world"), 12.0)
        self.assertEqual(out, [GOOD_LRC])
        self.assertEqual(handler.get_lyric_timestamp.call_count, 2)
        seeds = [call.kwargs["seed"] for call in handler.get_lyric_timestamp.call_args_list]
        self.assertEqual(seeds, list(lrc_support.LRC_SEEDS[:2]))

    def test_all_seeds_degenerate_yields_no_lrc(self) -> None:
        """一直退化就不出 LRC（宁缺毋滥）。"""
        handler = lrc_support._handler_box["handler"]
        handler.get_lyric_timestamp.return_value = {
            "success": True, "lrc_text": "[00:00.00]a\n[00:00.00]b",
        }
        result = SimpleNamespace(audios=[{"path": "a.mp3"}], extra_outputs=_extra())
        self.assertEqual(lrc_support._build_lrc_list(result, _params("hello world"), 12.0), [""])
        self.assertEqual(handler.get_lyric_timestamp.call_count, len(lrc_support.LRC_SEEDS))

    def test_duration_falls_back_to_latent_frames(self) -> None:
        """调用方没给时长时，用 25Hz 潜变量帧数换算。"""
        result = SimpleNamespace(audios=[{"path": "a.mp3"}], extra_outputs=_extra(frames=250))
        lrc_support._build_lrc_list(result, _params(), None)
        kwargs = lrc_support._handler_box["handler"].get_lyric_timestamp.call_args.kwargs
        self.assertEqual(kwargs["total_duration_seconds"], 10.0)

    def test_failure_is_swallowed(self) -> None:
        """对齐抛异常只记日志，返回空串。"""
        lrc_support._handler_box["handler"].get_lyric_timestamp.side_effect = RuntimeError("boom")
        result = SimpleNamespace(audios=[{"path": "a.mp3"}], extra_outputs=_extra())
        self.assertEqual(lrc_support._build_lrc_list(result, _params(), 12.0), [""])


if __name__ == "__main__":
    unittest.main()
