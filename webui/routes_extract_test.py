"""``/api/extract`` 的单元测试：多音轨一组、行落库、异常分支（不联网、不占显存）。"""

from __future__ import annotations

import base64
import tempfile
import unittest
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from webui import assets, store
from webui.routes_extract import router

FAKE_MP3 = b"ID3" + b"\x00" * 2048


class _Settings:
    """素材/数据库依赖的最小配置替身。"""

    def __init__(self, root: Path) -> None:
        self.data_dir = root
        self.assets_dir = root / "assets"
        self.audio_dir = root / "audio"
        self.db_path = root / "library.db"
        self.max_duration = 480
        self.max_batch = 1


class _Jobs:
    """记录每次提交的替身 JobManager。"""

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []

    async def submit(self, track_id: str, payload: dict) -> str:
        self.calls.append((track_id, payload))
        return f"task-{len(self.calls)}"


class TestExtractRoute(unittest.TestCase):
    """HTTP 契约：一次请求 → 多条作品行 → 共享 group_id。"""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        root = Path(self._tmp.name)
        self.settings = _Settings(root)
        self.settings.assets_dir.mkdir(parents=True, exist_ok=True)
        store.init_db(self.settings.db_path)
        self.jobs = _Jobs()
        app = FastAPI()
        app.state.settings = self.settings
        app.state.jobs = self.jobs
        app.include_router(router)
        self.client = TestClient(app)
        self.asset = assets.save_asset(self.settings, FAKE_MP3, "song.mp3", "mp3", 10.0)

    def post(self, **overrides):
        """发一次分轨请求，默认两条音轨。"""
        body = {
            "caption": "城市民谣",
            "src_asset_id": self.asset["id"],
            "stem_names": ["drums", "bass"],
            "inference_steps": 8,
        }
        body.update(overrides)
        return self.client.post("/api/extract", json=body)

    def test_creates_one_group_with_rows(self) -> None:
        """返回 2 条作品、共享 group_id，库里也都带 group_id 与音轨名。"""
        response = self.post()
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertEqual(len(data["tracks"]), 2)
        self.assertEqual({item["group_id"] for item in data["tracks"]}, {data["group_id"]})
        self.assertEqual({item["stem_name"] for item in data["tracks"]}, {"drums", "bass"})

        stored = store.list_tracks(self.settings.db_path)
        self.assertEqual(len(stored), 2)
        self.assertEqual({row["group_id"] for row in stored}, {data["group_id"]})
        self.assertEqual({row["task_type"] for row in stored}, {"extract"})
        self.assertEqual(len(self.jobs.calls), 2, "每条音轨各提交一次")
        self.assertEqual(
            [payload["track_name"] for _, payload in self.jobs.calls], ["drums", "bass"]
        )

    def test_rejects_empty_stems(self) -> None:
        """一条音轨都没选 → 422（schema 层就拦住）。"""
        self.assertEqual(self.post(stem_names=[]).status_code, 422)

    def test_rejects_unknown_stem(self) -> None:
        """音轨名不在上游词表里 → 400 中文。"""
        response = self.post(stem_names=["drums", "kazoo"])
        self.assertEqual(response.status_code, 400)
        self.assertIn("音轨名", response.json()["detail"])

    def test_rejects_missing_asset(self) -> None:
        """素材不存在 → 400，明确说重新上传。"""
        response = self.post(src_asset_id="0" * 32)
        self.assertEqual(response.status_code, 400)
        self.assertIn("失效", response.json()["detail"])

    def test_rejects_empty_caption(self) -> None:
        """描述为空 → 400。"""
        response = self.post(caption="  ")
        self.assertEqual(response.status_code, 400)
        self.assertIn("描述", response.json()["detail"])

    def test_submit_failure_marks_row_failed(self) -> None:
        """某一条提交失败只影响它自己，其它照常提交。"""
        from webui.client import BackendError

        original = self.jobs.submit
        state = {"n": 0}

        async def flaky(track_id: str, payload: dict) -> str:
            state["n"] += 1
            if state["n"] == 1:
                raise BackendError("后端忙")
            return await original(track_id, payload)

        self.jobs.submit = flaky  # type: ignore[method-assign]
        response = self.post()
        self.assertEqual(response.status_code, 200)
        statuses = [item["status"] for item in response.json()["tracks"]]
        # 第一条提交失败被标 failed；第二条仍处于待提交/进行中（替身不会改状态）
        self.assertEqual(statuses.count("failed"), 1)
        self.assertEqual(len(statuses), 2)


if __name__ == "__main__":
    unittest.main()
