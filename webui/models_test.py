"""``webui.models`` 的单元测试：清单归一化、能力表、切换与状态。"""

from __future__ import annotations

import asyncio
import unittest
from unittest.mock import AsyncMock, MagicMock

from webui import models


class TestNormalize(unittest.TestCase):
    """上游清单 → 桥接层形状。"""

    def tearDown(self) -> None:
        models._cache.update(at=float("-inf"), data=None)

    def test_normalize_reads_loaded_and_tasks(self) -> None:
        """is_loaded / supported_task_types 都要带出来。"""
        raw = {
            "default_model": "acestep-v15-turbo",
            "models": [
                {"name": "acestep-v15-base", "is_loaded": False,
                 "supported_task_types": ["text2music", "extract"]},
                {"name": "acestep-v15-turbo", "is_loaded": True,
                 "supported_task_types": ["text2music", "cover"]},
            ],
        }
        data = models.normalize(raw)
        self.assertEqual(data["loaded"], "acestep-v15-turbo")
        self.assertEqual(data["default"], "acestep-v15-turbo")
        self.assertEqual(len(data["models"]), 2)
        self.assertTrue(data["models"][1]["loaded"])
        self.assertIn("cover", data["models"][1]["tasks"])

    def test_normalize_survives_missing_task_list(self) -> None:
        """上游没给 supported_task_types 时退回静态表，而不是给个空能力。"""
        data = models.normalize({"models": [{"name": "acestep-v15-base", "is_loaded": False}]})
        self.assertIn("extract", data["models"][0]["tasks"])


class TestCapabilities(unittest.TestCase):
    """能力查询：先看缓存，再看静态兜底。"""

    def tearDown(self) -> None:
        models._cache.update(at=float("-inf"), data=None)

    def test_fallback_when_cache_empty(self) -> None:
        """没有缓存时用静态表：turbo 不能 extract，base 可以。"""
        self.assertNotIn("extract", models.supported_tasks(models.TURBO_MODEL))
        self.assertIn("extract", models.supported_tasks(models.BASE_MODEL))

    def test_cache_wins_over_fallback(self) -> None:
        """缓存里上游说 turbo 能 extract，就以上游为准。"""
        models._cache.update(
            at=1e18,
            data=models.normalize({"models": [{"name": models.TURBO_MODEL,
                                               "is_loaded": True,
                                               "supported_task_types": ["extract"]}]}),
        )
        self.assertIn("extract", models.supported_tasks(models.TURBO_MODEL))

    def test_unknown_model_has_no_tasks(self) -> None:
        """未知模型不做任何假设。"""
        self.assertEqual(models.supported_tasks("acestep-v15-nope"), set())


class TestWarm(unittest.TestCase):
    """切换模型：串行、失败留痕、成功后清缓存。"""

    def tearDown(self) -> None:
        models._cache.update(at=float("-inf"), data=None)

    def test_warm_calls_backend_and_invalidates(self) -> None:
        """切换成功要调用 /v1/init，并把旧清单缓存作废。"""
        client = MagicMock()
        client.init_model = AsyncMock(return_value={"loaded_model": models.BASE_MODEL})
        models._cache.update(at=1e18, data={"models": [], "loaded": None, "default": None})

        result = asyncio.run(models.warm(client, models.BASE_MODEL))

        client.init_model.assert_awaited_once_with(models.BASE_MODEL)
        self.assertEqual(result["loaded_model"], models.BASE_MODEL)
        # 缓存只被「标记过期」，旧值留作接口失败时的兜底
        self.assertEqual(models._cache["at"], float("-inf"))
        self.assertIsNone(models.is_warming())

    def test_warm_records_error(self) -> None:
        """切换失败要把错误留给界面，且不残留 warming 状态。"""
        from webui.client import BackendError

        client = MagicMock()
        client.init_model = AsyncMock(side_effect=BackendError("显存不够"))
        with self.assertRaises(BackendError):
            asyncio.run(models.warm(client, models.BASE_MODEL))
        self.assertEqual(models.last_error(), "显存不够")
        self.assertIsNone(models.is_warming())


if __name__ == "__main__":
    unittest.main()
