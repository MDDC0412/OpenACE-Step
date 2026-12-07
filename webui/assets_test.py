"""``webui.assets`` 与 ``/api/assets`` 的单元测试（不联网）。"""

from __future__ import annotations

import base64
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from webui import assets
from webui.routes_assets import router

FAKE_MP3 = b"ID3" + b"\x00" * 2048


class _Settings:
    """assets 依赖的最小配置替身。"""

    def __init__(self, root: Path) -> None:
        self.data_dir = root
        self.assets_dir = root / "assets"
        self.audio_dir = root / "audio"
        self.db_path = root / "library.db"


class _Base(unittest.TestCase):
    """临时目录 + 把上游临时镜像改到测试目录。"""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.settings = _Settings(self.root)
        self.settings.assets_dir.mkdir(parents=True, exist_ok=True)
        self.mirror_root = self.root / "mirrors"
        patcher = patch("webui.assets.mirror_dir", return_value=self.mirror_root)
        patcher.start()
        self.addCleanup(patcher.stop)


class TestAssetStore(_Base):
    """落盘 / 读取 / 删除 / 临时镜像。"""

    def test_save_and_load_roundtrip(self) -> None:
        """保存后能按 id 读回元数据，音频字节一致。"""
        meta = assets.save_asset(self.settings, FAKE_MP3, "我的歌.mp3", "mp3", 12.5)
        self.assertTrue(assets.is_valid_asset_id(meta["id"]))
        self.assertEqual(assets.load_asset(self.settings, meta["id"])["filename"], "我的歌.mp3")
        stored = assets.asset_file(self.settings, meta["id"])
        self.assertIsNotNone(stored)
        self.assertEqual(stored.read_bytes(), FAKE_MP3)

    def test_public_shape(self) -> None:
        """对外的 JSON 只暴露前端需要的字段。"""
        meta = assets.save_asset(self.settings, FAKE_MP3, "a.mp3", "mp3", None)
        public = assets.public_asset(meta)
        self.assertEqual(public["url"], f"/api/assets/{meta['id']}")
        self.assertEqual(public["duration"], None)
        self.assertNotIn("path", public)

    def test_invalid_ids_are_rejected(self) -> None:
        """路径穿越 / 长度不对 / 大写的 id 一律不认。"""
        for bad in ("../../etc/passwd", "abc", "A" * 32, "", None):
            self.assertFalse(assets.is_valid_asset_id(bad))
            self.assertIsNone(assets.load_asset(self.settings, bad))
            self.assertIsNone(assets.asset_file(self.settings, bad or ""))

    def test_delete_removes_audio_and_meta(self) -> None:
        """删除后音频、元数据都不在，重复删除返回 False。"""
        meta = assets.save_asset(self.settings, FAKE_MP3, "a.mp3", "mp3", 3.0)
        self.assertTrue(assets.delete_asset(self.settings, meta["id"]))
        self.assertIsNone(assets.load_asset(self.settings, meta["id"]))
        self.assertFalse(assets.delete_asset(self.settings, meta["id"]))

    def test_delete_keeps_meta_when_audio_is_locked(self) -> None:
        """音频删不掉时保留元数据，否则会留下既查不到、也删不掉的孤儿文件。"""
        meta = assets.save_asset(self.settings, FAKE_MP3, "a.mp3", "mp3", 3.0)
        audio_path = assets.asset_file(self.settings, meta["id"])
        real_unlink = Path.unlink

        def fake_unlink(target, *args, **kwargs):
            if target == audio_path:
                raise OSError("file in use")
            return real_unlink(target, *args, **kwargs)

        with patch.object(Path, "unlink", fake_unlink):
            self.assertFalse(assets.delete_asset(self.settings, meta["id"]))
        self.assertIsNotNone(assets.load_asset(self.settings, meta["id"]))
        self.assertTrue(audio_path.is_file())

    def test_mirror_copies_into_temp_dir(self) -> None:
        """镜像写到临时目录，内容一致（上游只接受临时目录内的绝对路径）。"""
        meta = assets.save_asset(self.settings, FAKE_MP3, "a.mp3", "mp3", 3.0)
        mirrored = assets.mirror_for_backend(self.settings, meta)
        self.assertIsNotNone(mirrored)
        self.assertEqual(mirrored.parent, self.mirror_root)
        self.assertEqual(mirrored.read_bytes(), FAKE_MP3)

    def test_mirror_returns_none_when_file_missing(self) -> None:
        """素材文件被删后镜像失败并返回 None，而不是抛异常。"""
        meta = assets.save_asset(self.settings, FAKE_MP3, "a.mp3", "mp3", 3.0)
        (self.settings.assets_dir / f"{meta['id']}.mp3").unlink()
        self.assertIsNone(assets.mirror_for_backend(self.settings, meta))

    def test_cleanup_removes_only_stale_mirrors(self) -> None:
        """过期镜像清掉，新镜像保留。"""
        self.mirror_root.mkdir(parents=True, exist_ok=True)
        old = self.mirror_root / "old.mp3"
        fresh = self.mirror_root / "fresh.mp3"
        old.write_bytes(b"x")
        fresh.write_bytes(b"y")
        past = time.time() - 10 * 3600
        os.utime(old, (past, past))
        self.assertEqual(assets.cleanup_mirrors(), 1)
        self.assertFalse(old.exists())
        self.assertTrue(fresh.exists())

    def test_cleanup_removes_only_expired_assets(self) -> None:
        """素材过了保留期才清，刚上传的不动。"""
        stale = assets.save_asset(self.settings, FAKE_MP3, "old.mp3", "mp3", 3.0)
        fresh = assets.save_asset(self.settings, FAKE_MP3, "new.mp3", "mp3", 3.0)
        stale_meta = self.settings.assets_dir / f"{stale['id']}.json"
        payload = json.loads(stale_meta.read_text(encoding="utf-8"))
        payload["created_at"] = int((time.time() - 8 * 24 * 3600) * 1000)
        stale_meta.write_text(json.dumps(payload), encoding="utf-8")

        self.assertEqual(assets.cleanup_assets(self.settings), 1)
        self.assertIsNone(assets.load_asset(self.settings, stale["id"]))
        self.assertIsNotNone(assets.load_asset(self.settings, fresh["id"]))


class TestAssetRoutes(_Base):
    """HTTP 契约：上传 → 读音频（含 Range）→ 取元数据 → 删除。"""

    def setUp(self) -> None:
        super().setUp()
        app = FastAPI()
        app.state.settings = self.settings
        app.include_router(router)
        self.client = TestClient(app)

    def _upload(self, filename: str = "源曲.mp3", mime: str = "audio/mpeg") -> dict:
        """上传一段素材，返回接口响应体。"""
        response = self.client.post(
            "/api/assets",
            json={
                "data": base64.b64encode(FAKE_MP3).decode(),
                "filename": filename,
                "mime": mime,
            },
        )
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_upload_returns_asset(self) -> None:
        """上传返回 id / 文件名 / 时长 / 流地址。"""
        asset = self._upload()
        self.assertTrue(assets.is_valid_asset_id(asset["id"]))
        self.assertEqual(asset["filename"], "源曲.mp3")
        self.assertEqual(asset["format"], "mp3")
        self.assertEqual(asset["url"], f"/api/assets/{asset['id']}")

    def test_upload_rejects_bad_format(self) -> None:
        """不支持的格式回 400 中文。"""
        response = self.client.post(
            "/api/assets",
            json={"data": base64.b64encode(b"x").decode(), "filename": "a.mid", "mime": ""},
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("只支持", response.json()["detail"])

    def test_stream_supports_range(self) -> None:
        """波形组件靠 Range 拖进度，必须回 206。"""
        asset = self._upload()
        whole = self.client.get(asset["url"])
        self.assertEqual(whole.status_code, 200)
        self.assertEqual(whole.content, FAKE_MP3)
        partial = self.client.get(asset["url"], headers={"Range": "bytes=0-511"})
        self.assertEqual(partial.status_code, 206)
        self.assertEqual(len(partial.content), 512)
        self.assertEqual(partial.headers["content-range"], f"bytes 0-511/{len(FAKE_MP3)}")

    def test_meta_route(self) -> None:
        """元数据接口给刷新页面后的恢复用。"""
        asset = self._upload()
        response = self.client.get(f"{asset['url']}/meta")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["id"], asset["id"])

    def test_delete_then_missing(self) -> None:
        """删除后音频与元数据都 404。"""
        asset = self._upload()
        self.assertEqual(self.client.delete(asset["url"]).status_code, 200)
        self.assertEqual(self.client.get(asset["url"]).status_code, 404)
        self.assertEqual(self.client.get(f"{asset['url']}/meta").status_code, 404)
        self.assertEqual(self.client.delete(asset["url"]).status_code, 404)

    def test_unknown_asset_is_404(self) -> None:
        """不存在的 id 直接 404，不泄露文件系统信息。"""
        self.assertEqual(self.client.get(f"/api/assets/{'0' * 32}").status_code, 404)


if __name__ == "__main__":
    unittest.main()
