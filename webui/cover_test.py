"""webui.cover / webui.routes_cover 的离线单测：httpx 全部 mock，不发真实网络请求。"""

from __future__ import annotations

import asyncio
import base64
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
from fastapi import FastAPI
from fastapi.testclient import TestClient

from webui import store
from webui.cover import (
    MAX_COVER_BYTES,
    CoverError,
    cover_file,
    remove_cover,
    request_cover,
    resolve_cover_path,
    save_cover,
)
from webui.routes_cover import build_prompt, decode_cover, detect_image_ext, router
from webui.schemas import serialize_track

# 1x1 透明 PNG（文件头合法，可被 detect_image_ext 识别）
PNG_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEh"
    "QGAhKmMIQAAAABJRU5ErkJggg=="
)
PNG_BYTES = base64.b64decode(PNG_B64)
JPEG_BYTES = b"\xff\xd8\xff\xe0" + b"\x00" * 16


class _Settings:
    """只带封面功能所依赖字段的配置替身。"""

    def __init__(self, root: Path, *, ready: bool = True) -> None:
        self.data_dir = root
        self.db_path = root / "library.db"
        self.image_base_url = "https://img.local/v1"
        self.image_api_key = "sk-test"
        self.image_model = "gpt-image-2.6"
        self.image_path = "/images/generations"
        self.image_timeout = 30.0
        self._ready = ready

    def image_ready(self) -> bool:
        """图片模型是否已配置。"""
        return self._ready


class _Response:
    """httpx.Response 的最小替身。"""

    def __init__(self, status_code: int = 200, payload: Any = None, content: bytes = b"") -> None:
        self.status_code = status_code
        self.content = content
        self.text = "" if payload is None else json.dumps(payload, ensure_ascii=False)
        self._payload = payload

    def json(self) -> Any:
        """返回预设 JSON；未设置时抛 ``ValueError``（模拟非 JSON 响应）。"""
        if self._payload is None:
            raise ValueError("not json")
        return self._payload


def _patch_httpx(*, post: Any = None, get: Any = None) -> Any:
    """mock 掉 ``webui.cover.httpx.AsyncClient``，post/get 按预设返回或抛异常。"""

    async def _result(value: Any) -> Any:
        if isinstance(value, Exception):
            raise value
        return value

    async def _post(*args: Any, **kwargs: Any) -> Any:
        del args, kwargs
        return await _result(post)

    async def _get(*args: Any, **kwargs: Any) -> Any:
        del args, kwargs
        return await _result(get)

    client = MagicMock()
    client.__aenter__ = AsyncMock(return_value=client)
    client.__aexit__ = AsyncMock(return_value=None)
    client.post = AsyncMock(side_effect=_post)
    client.get = AsyncMock(side_effect=_get)
    return patch("webui.cover.httpx.AsyncClient", return_value=client)


def _columns(db_path: Path) -> set[str]:
    """返回 ``tracks`` 表当前的全部列名。"""
    conn = sqlite3.connect(db_path)
    try:
        return {row[1] for row in conn.execute("PRAGMA table_info(tracks)")}
    finally:
        conn.close()


class _TempCase(unittest.TestCase):
    """带临时目录与配置替身的公共基类。"""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.settings = _Settings(self.root)


class TestStoreMigration(_TempCase):
    """老库升级：``init_db`` 幂等补 ``cover_path`` 列。"""

    def test_init_db_migrates_old_library_twice(self) -> None:
        """旧库（无 cover_path）连跑两次 init_db 不报错，列存在。"""
        db_path = self.root / "old.db"
        conn = sqlite3.connect(db_path)
        conn.execute(
            "CREATE TABLE tracks (id TEXT PRIMARY KEY, status TEXT NOT NULL, "
            "created_at INTEGER NOT NULL)"
        )
        conn.commit()
        conn.close()
        store.init_db(db_path)
        store.init_db(db_path)
        self.assertIn("cover_path", _columns(db_path))

    def test_new_library_persists_cover_path(self) -> None:
        """新库直接带 cover_path，且 FIELDS/update_track 能写入读出。"""
        store.init_db(self.settings.db_path)
        self.assertIn("cover_path", _columns(self.settings.db_path))
        self.assertIn("cover_path", store.FIELDS)
        track_id = store.insert_track(self.settings.db_path, {"status": store.STATUS_SUCCEEDED})
        store.update_track(self.settings.db_path, track_id, cover_path="covers/x.png")
        track = store.get_track(self.settings.db_path, track_id)
        self.assertEqual(track["cover_path"], "covers/x.png")


class TestUploadValidation(unittest.TestCase):
    """上传校验：合法图通过，超 8MB / 非法 MIME / 非法 base64 拒绝。"""

    def test_valid_png_accepted(self) -> None:
        """合法 PNG 小图通过并得到 png 扩展名。"""
        payload, extension = decode_cover(base64.b64encode(PNG_BYTES).decode(), "image/png")
        self.assertEqual(payload, PNG_BYTES)
        self.assertEqual(extension, "png")

    def test_other_whitelisted_mimes(self) -> None:
        """JPEG/WebP 的 MIME（含参数、裸名）归一化到白名单扩展名。"""
        encoded = base64.b64encode(JPEG_BYTES).decode()
        self.assertEqual(decode_cover(encoded, "image/jpeg")[1], "jpg")
        self.assertEqual(decode_cover(encoded, "image/webp; charset=binary")[1], "webp")
        self.assertEqual(decode_cover(encoded, "png")[1], "png")

    def test_oversized_rejected(self) -> None:
        """解码后超过 8MB 拒绝。"""
        data = base64.b64encode(b"\x89PNG" + b"\x00" * MAX_COVER_BYTES).decode()
        with self.assertRaises(CoverError) as ctx:
            decode_cover(data, "image/png")
        self.assertIn("8MB", str(ctx.exception))

    def test_unknown_mime_rejected(self) -> None:
        """不在白名单的 MIME 拒绝。"""
        with self.assertRaises(CoverError) as ctx:
            decode_cover(base64.b64encode(PNG_BYTES).decode(), "image/gif")
        self.assertIn("只支持", str(ctx.exception))

    def test_invalid_base64_rejected(self) -> None:
        """非法 base64 拒绝。"""
        with self.assertRaises(CoverError) as ctx:
            decode_cover("这不是 base64!!!", "image/png")
        self.assertIn("base64", str(ctx.exception))


class TestCoverFiles(_TempCase):
    """落盘：换封面覆盖旧扩展名、删除、路径安全。"""

    def test_save_overwrites_old_extension(self) -> None:
        """同一作品换封面时旧扩展名文件被清掉，只留新文件。"""
        jpeg_path = save_cover(self.settings, "track1", JPEG_BYTES, "jpg")
        png_path = save_cover(self.settings, "track1", PNG_BYTES, "png")
        self.assertEqual((jpeg_path, png_path), ("covers/track1.jpg", "covers/track1.png"))
        saved = sorted(path.name for path in (self.root / "covers").iterdir())
        self.assertEqual(saved, ["track1.png"])
        self.assertEqual((self.root / "covers" / "track1.png").read_bytes(), PNG_BYTES)

    def test_remove_cover_deletes_file(self) -> None:
        """删除封面文件；空记录不报错。"""
        save_cover(self.settings, "track2", PNG_BYTES, "png")
        remove_cover(self.settings, {"id": "track2", "cover_path": "covers/track2.png"})
        self.assertFalse((self.root / "covers" / "track2.png").exists())
        remove_cover(self.settings, None)

    def test_path_traversal_rejected(self) -> None:
        """恶意 track_id / 扩展名 / DB 路径不会写到 covers 目录之外。"""
        for evil_id in ("../../evil", "a/../../evil.png"):
            with self.assertRaises(CoverError):
                save_cover(self.settings, evil_id, PNG_BYTES, "png")
            with self.assertRaises(CoverError):
                cover_file(self.settings, evil_id, "png")
        self.assertEqual(cover_file(self.settings, "abc123", "../../evil.png").name, "abc123.png")
        self.assertIsNone(resolve_cover_path(self.settings, "../evil.png"))
        tricky = str(self.root / "covers" / ".." / "evil.png")
        self.assertIsNone(resolve_cover_path(self.settings, tricky))
        outside = [path for path in self.root.iterdir() if path.name != "covers"]
        self.assertEqual(outside, [])


class TestRequestCover(_TempCase):
    """图片模型两种返回形态的解析（httpx 全部 mock）。"""

    def test_b64_json_shape(self) -> None:
        """``data[0].b64_json`` 直接解码为图片字节。"""
        body = {"data": [{"b64_json": base64.b64encode(PNG_BYTES).decode()}]}
        with _patch_httpx(post=_Response(200, body)):
            self.assertEqual(asyncio.run(request_cover(self.settings, "cover")), PNG_BYTES)

    def test_url_shape_downloads_image(self) -> None:
        """``data[0].url`` 用临时 client 下载图片。"""
        body = {"data": [{"url": "https://cdn.local/cover.png"}]}
        with _patch_httpx(post=_Response(200, body), get=_Response(200, content=PNG_BYTES)):
            self.assertEqual(asyncio.run(request_cover(self.settings, "cover")), PNG_BYTES)

    def test_missing_both_shapes_raises_chinese_error(self) -> None:
        """既无 b64_json 也无 url 时抛中文错误。"""
        with _patch_httpx(post=_Response(200, {"data": [{}]})):
            with self.assertRaises(CoverError) as ctx:
                asyncio.run(request_cover(self.settings, "cover"))
        self.assertIn("未返回", str(ctx.exception))

    def test_upstream_error_does_not_leak_key(self) -> None:
        """上游 4xx/5xx 转中文错误，且不含本机 Key。"""
        with _patch_httpx(post=_Response(503, {"error": "boom"})):
            with self.assertRaises(CoverError) as ctx:
                asyncio.run(request_cover(self.settings, "cover"))
        self.assertIn("503", str(ctx.exception))
        self.assertNotIn("sk-test", str(ctx.exception))

    def test_timeout_raises_chinese_error(self) -> None:
        """超时转中文错误。"""
        with _patch_httpx(post=httpx.TimeoutException("slow")):
            with self.assertRaises(CoverError) as ctx:
                asyncio.run(request_cover(self.settings, "cover"))
        self.assertIn("超时", str(ctx.exception))


class TestPromptAndDetect(unittest.TestCase):
    """默认提示词与图片格式识别。"""

    def test_default_prompt_uses_caption(self) -> None:
        """空提示词时用 caption 拼默认提示词；显式提示词优先。"""
        prompt = build_prompt("city pop, female vocal", "")
        self.assertIn("city pop, female vocal", prompt)
        self.assertIn("no text", prompt)
        self.assertEqual(build_prompt("x", "  neon cover  "), "neon cover")
        self.assertIn("instrumental music", build_prompt("", None))

    def test_detect_image_ext(self) -> None:
        """按文件头识别 png/jpg/webp，未知格式返回 None。"""
        self.assertEqual(detect_image_ext(PNG_BYTES), "png")
        self.assertEqual(detect_image_ext(JPEG_BYTES), "jpg")
        self.assertEqual(detect_image_ext(b"RIFF\x00\x00\x00\x00WEBP"), "webp")
        self.assertIsNone(detect_image_ext(b"GIF89a"))
        self.assertEqual(base64.b64decode(base64.b64encode(PNG_BYTES)), PNG_BYTES)


class TestSerializeCoverUrl(unittest.TestCase):
    """``serialize_track`` 的 cover_url：无封面为 None，有封面带版本号。"""

    def test_cover_url_versioning(self) -> None:
        """优先 updated_at，缺失时退回 created_at。"""
        track = {
            "id": "t1",
            "status": store.STATUS_SUCCEEDED,
            "cover_path": "covers/t1.png",
            "created_at": 100,
            "updated_at": 200,
        }
        self.assertEqual(serialize_track(track)["cover_url"], "/api/tracks/t1/cover?v=200")
        del track["updated_at"]
        self.assertEqual(serialize_track(track)["cover_url"], "/api/tracks/t1/cover?v=100")
        plain = {"id": "t2", "status": store.STATUS_SUCCEEDED}
        self.assertIsNone(serialize_track(plain)["cover_url"])


class TestCoverRoutes(_TempCase):
    """HTTP 契约：上传 / 输出 / 生成 / 删除（TestClient）。"""

    def setUp(self) -> None:
        super().setUp()
        store.init_db(self.settings.db_path)
        self.track_id = store.insert_track(
            self.settings.db_path, {"status": store.STATUS_SUCCEEDED, "caption": "lofi piano"}
        )
        app = FastAPI()
        app.include_router(router)
        self.client = TestClient(app)
        patcher = patch("webui.routes_cover.get_settings", return_value=self.settings)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_upload_get_delete_roundtrip(self) -> None:
        """上传 → 输出（含缓存头）→ 删除，cover_url 为空。"""
        body = {"data": base64.b64encode(PNG_BYTES).decode(), "mime": "image/png"}
        uploaded = self.client.post(f"/api/tracks/{self.track_id}/cover", json=body)
        self.assertEqual(uploaded.status_code, 200)
        cover_url = uploaded.json()["cover_url"]
        self.assertRegex(cover_url, rf"^/api/tracks/{self.track_id}/cover\?v=\d+$")
        image = self.client.get(cover_url)
        self.assertEqual((image.status_code, image.headers["content-type"]), (200, "image/png"))
        self.assertEqual(image.headers["cache-control"], "private, max-age=86400")
        self.assertEqual(image.content, PNG_BYTES)
        removed = self.client.delete(f"/api/tracks/{self.track_id}/cover")
        self.assertEqual(removed.status_code, 200)
        self.assertIsNone(removed.json()["cover_url"])
        self.assertEqual(self.client.get(f"/api/tracks/{self.track_id}/cover").status_code, 404)

    def test_upload_rejects_bad_payload(self) -> None:
        """非法 MIME 返回 400 中文。"""
        response = self.client.post(
            f"/api/tracks/{self.track_id}/cover",
            json={"data": base64.b64encode(PNG_BYTES).decode(), "mime": "image/gif"},
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["detail"], "封面只支持 PNG、JPEG、WebP 格式")

    def test_missing_cover_returns_404(self) -> None:
        """没有封面时 GET 返回 404「封面不存在」。"""
        response = self.client.get(f"/api/tracks/{self.track_id}/cover")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["detail"], "封面不存在")

    def test_generate_not_configured_returns_503(self) -> None:
        """图片模型未配置时生成返回 503 中文提示。"""
        unconfigured = _Settings(self.root, ready=False)
        with patch("webui.routes_cover.get_settings", return_value=unconfigured):
            response = self.client.post(f"/api/tracks/{self.track_id}/cover/generate", json={})
        self.assertEqual(response.status_code, 503)
        self.assertIn("图片模型未配置", response.json()["detail"])

    def test_generate_success_saves_file(self) -> None:
        """生成成功时落盘并返回新的 cover_url。"""
        with patch("webui.routes_cover.request_cover", new=AsyncMock(return_value=PNG_BYTES)):
            response = self.client.post(
                f"/api/tracks/{self.track_id}/cover/generate", json={"prompt": "city pop"}
            )
        self.assertEqual(response.status_code, 200)
        self.assertIsNotNone(response.json()["cover_url"])
        self.assertTrue((self.root / "covers" / f"{self.track_id}.png").exists())


if __name__ == "__main__":
    unittest.main()
