"""LRC 与「导出 zip」接口的单元测试（不联网、不打真实音频）。"""

from __future__ import annotations

import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from webui import store
from webui.routes_export import router

FAKE_MP3 = b"ID3" + b"\x00" * 1024
LRC = "[00:00.00]hello\n[00:02.50]world"


class _Settings:
    """导出功能依赖的最小配置替身。"""

    def __init__(self, root: Path) -> None:
        self.data_dir = root
        self.assets_dir = root / "assets"
        self.audio_dir = root / "audio"
        self.db_path = root / "library.db"


class TestExport(unittest.TestCase):
    """HTTP 契约：LRC 纯文本 + 按勾选项打 zip。"""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        root = Path(self._tmp.name)
        self.settings = _Settings(root)
        self.settings.audio_dir.mkdir(parents=True, exist_ok=True)
        store.init_db(self.settings.db_path)
        app = FastAPI()
        app.state.settings = self.settings
        app.include_router(router)
        self.client = TestClient(app)

    def make_track(self, *, lrc: str | None = LRC, group_id: str | None = None,
                   stem: str | None = None, title: str = "测试歌曲") -> str:
        """建一条带真实音频文件的作品行。"""
        track_id = store.new_track_id()
        audio = self.settings.audio_dir / f"{track_id}.mp3"
        audio.write_bytes(FAKE_MP3)
        store.insert_track(
            self.settings.db_path,
            {
                "id": track_id,
                "status": store.STATUS_SUCCEEDED,
                "task_type": "text2music",
                "mode": "custom",
                "title": title,
                "caption": "温暖民谣",
                "lyrics": "[Verse]\nhello world",
                "duration": 12.0,
                "audio_path": str(audio),
                "audio_format": "mp3",
                "params_json": json.dumps({"prompt": "温暖民谣"}),
                "lrc_text": lrc,
                "group_id": group_id,
                "stem_name": stem,
            },
        )
        return track_id

    def zip_names(self, payload: bytes) -> list[str]:
        """读 zip 里的文件名列表。"""
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            return sorted(archive.namelist())

    # ---------------------------------------------------------------- LRC

    def test_lrc_returns_plain_text(self) -> None:
        """有 LRC 时按 text/plain 返回原文。"""
        track_id = self.make_track()
        response = self.client.get(f"/api/tracks/{track_id}/lrc")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.text, LRC)
        self.assertTrue(response.headers["content-type"].startswith("text/plain"))

    def test_lrc_missing_when_instrumental(self) -> None:
        """没有 LRC 时 404 并解释原因。"""
        track_id = self.make_track(lrc=None)
        response = self.client.get(f"/api/tracks/{track_id}/lrc")
        self.assertEqual(response.status_code, 404)
        self.assertIn("歌词时间轴", response.json()["detail"])

    def test_lrc_unknown_track(self) -> None:
        """不存在的作品 404。"""
        self.assertEqual(self.client.get("/api/tracks/nope/lrc").status_code, 404)

    # ------------------------------------------------------------- export

    def test_export_default_bundle(self) -> None:
        """默认导出：音频 + 歌曲信息 + LRC，不含参数文件。"""
        track_id = self.make_track()
        response = self.client.get(f"/api/tracks/{track_id}/export", headers={"accept": "application/zip"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["content-type"], "application/zip")
        names = self.zip_names(response.content)
        self.assertEqual(len(names), 3, names)
        self.assertTrue(any(name.endswith(".mp3") for name in names))
        self.assertTrue(any(name.endswith(".info.json") for name in names))
        self.assertTrue(any(name.endswith(".lrc") for name in names))

        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            info_name = next(name for name in names if name.endswith(".info.json"))
            info = json.loads(archive.read(info_name).decode("utf-8"))
            self.assertEqual(info["title"], "测试歌曲")
            self.assertTrue(info["has_lrc"])

    def test_export_with_params_only(self) -> None:
        """只勾参数文件时，zip 里就只有参数文件。"""
        track_id = self.make_track()
        response = self.client.get(
            f"/api/tracks/{track_id}/export?audio=0&info=0&lrc=0&params=1"
        )
        self.assertEqual(response.status_code, 200)
        names = self.zip_names(response.content)
        self.assertEqual(len(names), 1, names)
        self.assertTrue(names[0].endswith(".params.json"))

    def test_export_without_any_selection_is_400(self) -> None:
        """一项都不勾 → 400 中文提示。"""
        track_id = self.make_track()
        response = self.client.get(f"/api/tracks/{track_id}/export?audio=0&info=0&lrc=0&params=0")
        self.assertEqual(response.status_code, 400)
        self.assertIn("至少选择", response.json()["detail"])

    def test_export_group_bundles_every_stem(self) -> None:
        """分轨组导出：每条音轨一个文件 + 各自的 LRC。"""
        group = "g" * 32
        self.make_track(group_id=group, stem="drums", title="分轨 · 鼓")
        self.make_track(group_id=group, stem="bass", title="分轨 · 贝斯")
        response = self.client.get(f"/api/groups/{group}/export")
        self.assertEqual(response.status_code, 200)
        names = self.zip_names(response.content)
        # 同毫秒创建时按音轨名排序，所以只断言两条都在，不锁定编号
        self.assertTrue(any(name.endswith("鼓.mp3") for name in names), names)
        self.assertTrue(any(name.endswith("贝斯.mp3") for name in names), names)
        self.assertEqual(sum(1 for name in names if name.endswith(".lrc")), 2)

    def test_export_group_unknown(self) -> None:
        """不存在的分轨组 404。"""
        self.assertEqual(self.client.get("/api/groups/nope/export").status_code, 404)


if __name__ == "__main__":
    unittest.main()
