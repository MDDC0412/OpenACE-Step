"""webui.settings_store / webui.config 的离线单测：不联网，全部走临时目录与 mock。"""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

from fastapi import HTTPException

from webui import config
from webui.config import Settings
from webui.routes_settings import _build_patch, _checked_value
from webui.settings_store import load_raw, masked_view, save_patch, settings_path

BASE: dict[str, Any] = {
    "host": "127.0.0.1", "port": 8187, "backend_base": "http://127.0.0.1:8001", "api_key": "",
    "data_dir": Path("data"), "audio_dir": Path("data/audio"), "db_path": Path("data/library.db"),
    "poll_interval": 1.0, "task_timeout": 900, "max_duration": 480, "max_batch": 1,
    "llm_base_url": "https://llm.local/v1", "llm_api_key": "sk-1234567890abcd",
    "llm_model": "m1", "llm_timeout": 10.0, "image_base_url": "https://img.local/v1",
    "image_api_key": "sk-img-5678", "image_model": "img-model",
    "image_path": "/images/generations", "image_timeout": 60.0,
}


def _settings(**overrides: object) -> Settings:
    """构造测试用配置（默认 LLM / 图片均已配置）。"""
    return Settings(**{**BASE, **overrides})


class _TempDirCase(unittest.TestCase):
    """每个用例一个临时 data 目录。"""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)


class TestSavePatch(_TempDirCase):
    """save_patch：None 不改、"" 清空、新值覆盖、未知字段忽略、原子写。"""

    def test_none_keeps_new_value_overwrites(self) -> None:
        """None 保持原值，新值覆盖旧值，返回值即合并后的完整配置。"""
        save_patch(self.data_dir, {"llm_api_key": "sk-keep", "llm_model": "old"})
        merged = save_patch(
            self.data_dir, {"llm_api_key": None, "llm_model": "new", "image_timeout": 90}
        )
        self.assertEqual((merged["llm_api_key"], merged["llm_model"]), ("sk-keep", "new"))
        self.assertEqual(load_raw(self.data_dir)["llm_model"], "new")

    def test_empty_string_clears(self) -> None:
        """空字符串表示清空并落盘（之后覆盖 .env）。"""
        save_patch(self.data_dir, {"llm_api_key": "sk-x", "image_base_url": "https://i/v1"})
        merged = save_patch(self.data_dir, {"llm_api_key": "", "image_base_url": ""})
        self.assertEqual((merged["llm_api_key"], merged["image_base_url"]), ("", ""))
        self.assertEqual(load_raw(self.data_dir)["llm_api_key"], "")

    def test_unknown_fields_ignored(self) -> None:
        """未知字段与目录类字段不会写进 settings.json。"""
        merged = save_patch(self.data_dir, {"data_dir": "D:/evil", "llm_nope": 1})
        self.assertNotIn("data_dir", merged)
        self.assertNotIn("llm_nope", merged)
        self.assertEqual(merged, {})

    def test_atomic_utf8_indented_write(self) -> None:
        """落盘为 UTF-8 + 2 空格缩进，且不留 .tmp 残留文件。"""
        save_patch(self.data_dir, {"image_model": "中文-模型"})
        path = settings_path(self.data_dir)
        text = path.read_text(encoding="utf-8")
        self.assertIn("中文-模型", text)
        self.assertIn('\n  "image_model"', text)
        self.assertFalse(path.with_name(path.name + ".tmp").exists())


class TestLoadRaw(_TempDirCase):
    """load_raw：缺文件/损坏/顶层非对象都返回 {} 且不抛异常。"""

    def test_missing_returns_empty(self) -> None:
        """文件不存在 → {}。"""
        self.assertEqual(load_raw(self.data_dir), {})

    def test_corrupt_json_returns_empty_with_warning(self) -> None:
        """非 JSON 内容 → {} 并记 warning。"""
        settings_path(self.data_dir).write_text("{not json", encoding="utf-8")
        with self.assertLogs("webui.settings", level="WARNING"):
            self.assertEqual(load_raw(self.data_dir), {})

    def test_non_object_returns_empty(self) -> None:
        """顶层是列表 → {} 并记 warning。"""
        settings_path(self.data_dir).write_text("[1, 2]", encoding="utf-8")
        with self.assertLogs("webui.settings", level="WARNING"):
            self.assertEqual(load_raw(self.data_dir), {})


class TestMaskedView(unittest.TestCase):
    """masked_view：密钥只露后 4 位、has_key 与 ready 正确。"""

    def test_hint_and_ready(self) -> None:
        """视图含服务字段与 ready；完整密钥不出现在视图里。"""
        view = masked_view(_settings())
        self.assertEqual(view["llm"]["hint"], "sk-…abcd")
        self.assertEqual(view["image"]["hint"], "sk-…5678")
        self.assertEqual(
            (view["llm"]["base_url"], view["llm"]["model"]), ("https://llm.local/v1", "m1")
        )
        self.assertEqual(view["image"]["path"], "/images/generations")
        self.assertTrue(view["llm"]["ready"] and view["image"]["ready"])
        self.assertTrue(view["llm"]["has_key"] and view["image"]["has_key"])
        dumped = json.dumps(view, ensure_ascii=False)
        self.assertNotIn("sk-1234567890abcd", dumped)
        self.assertNotIn("sk-img-5678", dumped)

    def test_empty_key_and_placeholder_not_ready(self) -> None:
        """空 key / example.com 占位地址 → ready 为 False，hint 为空串。"""
        settings = _settings(
            llm_api_key="", image_base_url="https://api.example.com/v1", image_api_key=""
        )
        view = masked_view(settings)
        self.assertFalse(view["llm"]["has_key"])
        self.assertEqual(view["llm"]["hint"], "")
        self.assertFalse(view["llm"]["ready"])
        self.assertFalse(view["image"]["ready"])


class TestMergePriority(unittest.TestCase):
    """合并顺序：默认值 ← .env ← data/settings.json；目录类字段只认 .env。"""

    def tearDown(self) -> None:
        """清掉测试期间的缓存，恢复真实 .env 配置。"""
        config.reload_settings()

    def test_json_overrides_env_and_caches_reload(self) -> None:
        """JSON 覆盖 .env；reload 后新值立即生效。"""
        with tempfile.TemporaryDirectory() as tmp:
            path = settings_path(Path(tmp))
            path.write_text(
                json.dumps(
                    {"llm_base_url": "https://page.llm/v1", "llm_model": "page-model",
                     "image_timeout": 240, "data_dir": "D:/evil"},
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            env = {
                "DATA_DIR": tmp, "LLM_BASE_URL": "https://env.llm/v1", "LLM_API_KEY": "sk-env",
                "LLM_MODEL": "env-model", "IMG_BASE_URL": "https://env.img/v1",
                "IMG_API_KEY": "sk-img-env", "IMG_MODEL": "env-image",
            }
            with patch.dict(os.environ, env):
                settings = Settings.load()
                self.assertEqual(settings.llm_base_url, "https://page.llm/v1")
                self.assertEqual(settings.llm_model, "page-model")
                self.assertEqual(settings.llm_api_key, "sk-env")
                self.assertEqual(settings.image_base_url, "https://env.img/v1")
                self.assertEqual(settings.image_timeout, 240.0)
                self.assertEqual(settings.data_dir, Path(tmp).resolve())
                self.assertEqual(config.reload_settings().llm_model, "page-model")
                path.write_text('{"llm_model": "page-model-2"}', encoding="utf-8")
                self.assertEqual(config.get_settings().llm_model, "page-model")
                self.assertEqual(config.reload_settings().llm_model, "page-model-2")
                self.assertEqual(config.get_settings().llm_model, "page-model-2")

    def test_corrupt_json_falls_back_to_env(self) -> None:
        """settings.json 损坏时按 .env 加载，服务不崩。"""
        with tempfile.TemporaryDirectory() as tmp:
            settings_path(Path(tmp)).write_text("broken", encoding="utf-8")
            with patch.dict(os.environ, {"DATA_DIR": tmp, "LLM_BASE_URL": "https://env.llm/v1",
                                         "LLM_API_KEY": "sk-env"}):
                with self.assertLogs("webui.settings", level="WARNING"):
                    settings = Settings.load()
            self.assertEqual(settings.llm_base_url, "https://env.llm/v1")
            self.assertTrue(settings.llm_ready())


class TestPatchValidation(unittest.TestCase):
    """PUT 的字段校验与补丁整理（不联网）。"""

    def test_rejects_invalid_values(self) -> None:
        """非法 URL scheme、越界超时、非法请求路径、非字符串 key 都返回 400。"""
        bad = [("llm_base_url", "ftp://x"), ("llm_timeout", 1), ("image_timeout", 601),
               ("image_path", "images"), ("llm_api_key", 5)]
        for field, value in bad:
            with self.assertRaises(HTTPException, msg=field):
                _checked_value(field, value)

    def test_empty_model_clears_instead_of_error(self) -> None:
        """模型名留空 = 清空该服务配置（页面删空输入框就是这个意图），不应报错。"""
        self.assertEqual(_checked_value("llm_model", "  "), "")
        self.assertEqual(_checked_value("image_model", ""), "")

    def test_normalizes_and_builds_patch(self) -> None:
        """URL 去尾斜杠、key 可清空、None 跳过、嵌套分组映射成扁平字段。"""
        self.assertEqual(_checked_value("llm_base_url", "https://api.x/v1/"), "https://api.x/v1")
        self.assertEqual(_checked_value("llm_api_key", ""), "")
        self.assertIsNone(_checked_value("llm_api_key", None))
        self.assertEqual(_checked_value("image_timeout", 300), 300.0)
        patch = _build_patch({"llm": {"model": "m2", "api_key": None}, "image": {"timeout": 90}})
        self.assertEqual(patch, {"llm_model": "m2", "image_timeout": 90.0})
