"""``POST /api/upload`` 与音频分析的单元测试（不联网；分析部分用真实小 WAV）。"""

from __future__ import annotations

import base64
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from webui import store
from webui.analysis import analyze_audio, probe_duration
from webui.routes_upload import (
    MAX_UPLOAD_BYTES,
    _build_caption,
    _decode,
    _resolve_format,
    router,
)


class _Settings:
    """上传功能依赖的最小配置替身。"""

    def __init__(self, root: Path) -> None:
        self.data_dir = root
        self.db_path = root / "library.db"
        self.audio_dir = root / "audio"


def _make_wav(seconds: float = 2.0, bpm: int = 120, sample_rate: int = 22050) -> bytes:
    """生成一段「有音高的节拍脉冲」WAV（能被 librosa 正确识别出节拍与调性）。"""
    import numpy as np
    import soundfile as sf

    count = int(seconds * sample_rate)
    timeline = np.arange(count) / sample_rate
    beat = 60.0 / bpm
    envelope = np.exp(-np.mod(timeline, beat) * 18.0)  # 每拍一个衰减包络
    tone = (
        0.6 * np.sin(2 * np.pi * 220.0 * timeline)
        + 0.3 * np.sin(2 * np.pi * 330.0 * timeline)
        + 0.2 * np.sin(2 * np.pi * 440.0 * timeline)
    )
    signal = (tone * envelope * 0.5).astype("float32")
    buffer = io.BytesIO()
    sf.write(buffer, signal, sample_rate, format="WAV")
    return buffer.getvalue()


class TestHelpers(unittest.TestCase):
    """base64 / 格式 / 描述文案。"""

    def test_decode_accepts_plain_and_data_url(self) -> None:
        """裸 base64 与 data URL 都能解。"""
        raw = b"ID3fake-mp3-bytes"
        encoded = base64.b64encode(raw).decode()
        self.assertEqual(_decode(encoded), raw)
        self.assertEqual(_decode(f"data:audio/mpeg;base64,{encoded}"), raw)

    def test_decode_rejects_bad_payload(self) -> None:
        """非法 base64 / 空内容 / 超限都抛 400 中文。"""
        for payload in ("not-base64!!", ""):
            with self.assertRaises(HTTPException) as ctx:
                _decode(payload)
            self.assertEqual(ctx.exception.status_code, 400)
        big = base64.b64encode(b"a" * (MAX_UPLOAD_BYTES + 1)).decode()
        with self.assertRaises(HTTPException) as ctx:
            _decode(big)
        self.assertIn("不能超过", ctx.exception.detail)

    def test_resolve_format(self) -> None:
        """MIME 优先，其次扩展名；不认识就 400。"""
        self.assertEqual(_resolve_format("audio/mpeg", ""), "mp3")
        self.assertEqual(_resolve_format("", "我的歌.FLAC"), "flac")
        self.assertEqual(_resolve_format("audio/x-m4a", "x.m4a"), "aac")
        with self.assertRaises(HTTPException) as ctx:
            _resolve_format("audio/midi", "x.mid")
        self.assertEqual(ctx.exception.status_code, 400)

    def test_build_caption(self) -> None:
        """有节拍/调性时拼成「上传音频 · N BPM · X · Y」。"""
        self.assertEqual(_build_caption(120, "D minor", "4/4"), "上传音频 · 120 BPM · D minor · 4/4")
        self.assertEqual(_build_caption(None, "", ""), "上传音频 · 未识别出节拍/调性")


class TestAnalysis(unittest.TestCase):
    """真实音频分析（librosa 未安装时跳过）。"""

    def test_probe_duration(self) -> None:
        """soundfile 能读出 WAV 时长。"""
        seconds = probe_duration(_make_wav(seconds=1.5))
        self.assertIsNotNone(seconds)
        self.assertAlmostEqual(float(seconds), 1.5, delta=0.1)

    def test_probe_duration_handles_garbage(self) -> None:
        """垃圾数据返回 None 而不是抛异常。"""
        self.assertIsNone(probe_duration(b"not-audio"))

    def test_analyze_detects_tempo(self) -> None:
        """120 BPM 的谐波脉冲应当被识别到 110–130 之间，并给出调性。"""
        try:
            import librosa  # noqa: F401
        except ImportError:  # pragma: no cover
            self.skipTest("librosa 未安装")
        result = analyze_audio(_make_wav(seconds=8.0, bpm=120))
        self.assertIsNotNone(result["bpm"])
        self.assertTrue(110 <= int(result["bpm"]) <= 130, result["bpm"])
        self.assertTrue(result["key_scale"].endswith(("major", "minor")), result["key_scale"])


class TestUploadRoute(unittest.TestCase):
    """HTTP 契约：上传 → 入库 → 列表可见。"""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        root = Path(self._tmp.name)
        (root / "audio").mkdir(parents=True, exist_ok=True)
        self.settings = _Settings(root)
        store.init_db(self.settings.db_path)
        app = FastAPI()
        app.include_router(router)
        self.client = TestClient(app)
        patcher = patch("webui.routes_upload.get_settings", return_value=self.settings)
        patcher.start()
        self.addCleanup(patcher.stop)
        analysis_patcher = patch(
            "webui.routes_upload.analyze_audio",
            return_value={"bpm": 95, "key_scale": "D minor", "duration": 143.0},
        )
        analysis_patcher.start()
        self.addCleanup(analysis_patcher.stop)

    def test_upload_creates_track(self) -> None:
        """上传成功后：返回记录、文件落盘、库里能查到。"""
        audio = _make_wav(seconds=1.0)
        response = self.client.post(
            "/api/upload",
            json={
                "data": base64.b64encode(audio).decode(),
                "filename": "夏日 海边.wav",
                "mime": "audio/wav",
            },
        )
        self.assertEqual(response.status_code, 200, response.text)
        track = response.json()
        self.assertEqual(track["status"], "succeeded")
        self.assertEqual(track["source"], "upload")
        self.assertEqual(track["bpm"], 95)
        self.assertEqual(track["key_scale"], "D minor")
        self.assertIn("上传音频", track["caption"])
        self.assertTrue(track["audio_url"])
        self.assertEqual(track["title"], "夏日 海边")

        stored = store.list_tracks(self.settings.db_path)
        self.assertEqual(len(stored), 1)
        audio_path = Path(stored[0]["audio_path"])
        self.assertTrue(audio_path.is_file())
        self.assertEqual(audio_path.read_bytes(), audio)

    def test_upload_rejects_unsupported_format(self) -> None:
        """不支持的格式返回 400 中文提示。"""
        response = self.client.post(
            "/api/upload",
            json={"data": base64.b64encode(b"x").decode(), "filename": "a.mid", "mime": ""},
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("只支持", response.json()["detail"])

    def test_upload_keeps_file_out_of_db_on_failure(self) -> None:
        """写库失败时不留下孤儿文件。"""
        with patch("webui.routes_upload.store.insert_track", side_effect=RuntimeError("boom")):
            response = self.client.post(
                "/api/upload",
                json={
                    "data": base64.b64encode(_make_wav(seconds=0.5)).decode(),
                    "filename": "a.wav",
                    "mime": "audio/wav",
                },
            )
        self.assertEqual(response.status_code, 500)
        leftovers = list((self.settings.audio_dir).rglob("*.*"))
        self.assertEqual(leftovers, [])


if __name__ == "__main__":
    unittest.main()
