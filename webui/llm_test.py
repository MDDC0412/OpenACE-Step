"""webui.llm 的离线单测：只测解析/清洗与 mock 请求，不发真实网络请求。"""

from __future__ import annotations

import asyncio
import json
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import httpx

from webui.config import Settings
from webui.llm import LlmError, _extract_json, _normalize, polish

BASE: dict[str, Any] = {
    "host": "127.0.0.1", "port": 8187, "backend_base": "http://127.0.0.1:8001", "api_key": "",
    "data_dir": Path("data"), "audio_dir": Path("data/audio"), "db_path": Path("data/library.db"),
    "poll_interval": 1.0, "task_timeout": 900, "max_duration": 480, "max_batch": 1,
    "llm_base_url": "https://llm.local/v1", "llm_api_key": "sk-test", "llm_model": "gpt-4o-mini",
    "llm_timeout": 10.0,
}


def _settings(**overrides: object) -> Settings:
    """构造测试用配置，默认 LLM 已配置。"""
    return Settings(**{**BASE, **overrides})


class _Response:
    """httpx.Response 的最小替身。"""

    def __init__(self, status_code: int, payload: Any = None, text: str = "") -> None:
        self.status_code = status_code
        self.text = text or json.dumps(payload, ensure_ascii=False)
        self._payload = payload

    def json(self) -> Any:
        """返回预设 JSON；未设置时抛 ``ValueError``（模拟非 JSON 响应）。"""
        if self._payload is None:
            raise ValueError("not json")
        return self._payload


def _chat(payload: dict) -> _Response:
    """构造一次成功的 chat completions 响应，正文是 ``payload`` 的 JSON。"""
    content = json.dumps(payload, ensure_ascii=False)
    return _Response(200, {"choices": [{"message": {"content": content}}]})


def _patch_clients(*items: Any) -> Any:
    """mock 掉 ``httpx.AsyncClient``，让它按顺序返回给定的响应/异常替身。"""
    queue = list(items)

    async def post(*args: object, **kwargs: object) -> Any:
        result = queue.pop(0)
        if isinstance(result, Exception):
            raise result
        return result

    client = MagicMock()
    client.__aenter__ = AsyncMock(return_value=client)
    client.__aexit__ = AsyncMock(return_value=None)
    client.post = AsyncMock(side_effect=post)
    return patch("webui.llm.httpx.AsyncClient", return_value=client)


class TestExtractJson(unittest.TestCase):
    """模型输出的 JSON 抽取三种情况 + 垃圾文本兜底。"""

    def test_bare_json(self) -> None:
        """裸 JSON 直接解析。"""
        self.assertEqual(_extract_json('{"bpm": 95}'), {"bpm": 95})

    def test_fenced_json(self) -> None:
        """带 ```json 围栏的内容可解析。"""
        self.assertEqual(_extract_json('```json\n{"caption": "lofi"}\n```'), {"caption": "lofi"})

    def test_json_inside_prose(self) -> None:
        """前后有解释文字时用正则兜底。"""
        text = '好的，结果如下：{"bpm": 120, "key_scale": "D minor"} 希望有帮助'
        self.assertEqual(_extract_json(text), {"bpm": 120, "key_scale": "D minor"})

    def test_garbage_raises(self) -> None:
        """垃圾文本抛 LlmError。"""
        with self.assertRaises(LlmError):
            _extract_json("抱歉，我无法完成这个请求")


class TestNormalize(unittest.TestCase):
    """字段清洗：越界 clamp、非法值丢弃、缺失字段给默认值。"""

    def test_clamps_and_defaults(self) -> None:
        """bpm 越界 → None；拍号非法 → ""；时长 clamp 到 10..max_duration；缺字段给默认值。"""
        result = _normalize({"bpm": 999, "time_signature": "5/4", "duration": 9999}, _settings())
        self.assertIsNone(result["bpm"])
        self.assertEqual(result["time_signature"], "")
        self.assertEqual(result["duration"], 480.0)
        self.assertEqual((result["lyrics"], result["caption"]), ("[instrumental]", ""))
        self.assertEqual((result["key_scale"], result["language"]), ("", ""))
        self.assertEqual(_normalize({"bpm": 5, "duration": 1}, _settings())["duration"], 10.0)

    def test_keeps_valid_values(self) -> None:
        """合法值去空白后原样保留；bpm 30/300 通过，29 置 None，字符串数字可解析。"""
        result = _normalize(
            {"caption": "  city pop  ", "lyrics": "  [Verse] hi  ", "key_scale": " D minor ",
             "time_signature": "6/8", "bpm": 30}, _settings())
        self.assertEqual((result["caption"], result["lyrics"], result["key_scale"]),
                         ("city pop", "[Verse] hi", "D minor"))
        self.assertEqual((result["time_signature"], result["bpm"]), ("6/8", 30))
        self.assertEqual(_normalize({"bpm": 300}, _settings())["bpm"], 300)
        self.assertIsNone(_normalize({"bpm": 29}, _settings())["bpm"])
        self.assertEqual(_normalize({"bpm": "95 BPM"}, _settings())["bpm"], 95)


class TestPolish(unittest.TestCase):
    """polish() 的配置检查、成功路径与重试策略（httpx 全部 mock）。"""

    def test_not_configured_raises(self) -> None:
        """占位配置（example.com）视为未配置，抛 LlmError 且提示「未配置」。"""
        settings = _settings(llm_base_url="https://api.example.com/v1")
        with self.assertRaises(LlmError) as ctx:
            asyncio.run(polish(settings, "随便写一句"))
        self.assertIn("未配置", str(ctx.exception))

    def test_success_path(self) -> None:
        """成功时返回规范化结果并带 model 字段。"""
        body = {"caption": "  lofi piano  ", "lyrics": "", "bpm": 95, "key_scale": "D minor",
                "time_signature": "4/4", "duration": 45, "language": "中文"}
        with _patch_clients(_chat(body)):
            result = asyncio.run(polish(_settings(), "公路旅行合唱曲", 60))
        self.assertEqual((result["caption"], result["lyrics"], result["bpm"]),
                         ("lofi piano", "[instrumental]", 95))
        self.assertEqual((result["duration"], result["model"]), (45.0, "gpt-4o-mini"))

    def test_retries_once_on_network_error(self) -> None:
        """首次网络错误时重试 1 次并成功。"""
        with _patch_clients(httpx.ConnectError("boom"), _chat({"caption": "x"})):
            result = asyncio.run(polish(_settings(), "灵感"))
        self.assertEqual(result["caption"], "x")

    def test_4xx_fails_without_retry(self) -> None:
        """4xx 直接报错不重试：只给一个替身，若重试会因队列为空而失败。"""
        with _patch_clients(_Response(401, text="unauthorized")):
            with self.assertRaises(LlmError):
                asyncio.run(polish(_settings(), "灵感"))
