"""``webui.tasks`` 的单元测试：能力边界与 payload 组装（不联网、不占显存）。"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from webui import assets, models, stems, tasks
from webui.schemas import GenerateRequest


class _Settings:
    """tasks 依赖的最小配置替身。"""

    def __init__(self, root: Path) -> None:
        self.data_dir = root
        self.assets_dir = root / "assets"
        self.audio_dir = root / "audio"
        self.db_path = root / "library.db"
        self.max_duration = 480
        self.max_batch = 2


class _Base(unittest.TestCase):
    """搭好临时素材目录，并把上游临时镜像改到测试目录里。"""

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

    def make_asset(self, duration: float | None = 12.5) -> str:
        """存一段假音频素材，返回它的 id。"""
        meta = assets.save_asset(self.settings, b"ID3fake", "source.mp3", "mp3", duration)
        return meta["id"]

    def make_request(self, **kwargs) -> GenerateRequest:
        """构造一个带描述的生成请求，字段可覆盖。"""
        base = {"caption": "warm lofi piano", "lyrics": "[instrumental]"}
        base.update(kwargs)
        return GenerateRequest(**base)


class TestCapability(_Base):
    """哪些任务能在本机跑。"""

    def test_text2music_is_supported(self) -> None:
        """纯文本生成不需要任何素材。"""
        payload = tasks.build_payload(self.make_request(), self.settings)
        self.assertEqual(payload["task_type"], "text2music")
        self.assertNotIn("src_audio_path", payload)

    def test_base_only_tasks_default_to_base(self) -> None:
        """P5-b 起：分轨/加层/续写默认自动选 base，不再一律拒绝。"""
        for task_type in ("lego", "extract", "complete"):
            with self.assertRaises(tasks.TaskError) as ctx:
                tasks.build_payload(self.make_request(task_type=task_type), self.settings)
            # 没传源音频，报的是素材缺失；模型选择本身已经通过能力校验
            self.assertIn("源音频", str(ctx.exception))

    def test_unknown_task_type_rejected(self) -> None:
        """未知类型给出中文提示，不落成上游错误。"""
        # Literal 会先拦一层，这里绕过它模拟「上游多出我们不认识的值」
        body = self.make_request()
        object.__setattr__(body, "task_type", "mashup")
        with self.assertRaises(tasks.TaskError) as ctx:
            tasks.build_payload(body, self.settings)
        self.assertIn("不支持", str(ctx.exception))


class TestCover(_Base):
    """翻唱参数。"""

    def test_cover_requires_source(self) -> None:
        """没传源音频时明确提示。"""
        with self.assertRaises(tasks.TaskError) as ctx:
            tasks.build_payload(self.make_request(task_type="cover", mode="cover"), self.settings)
        self.assertIn("源音频", str(ctx.exception))

    def test_cover_builds_upstream_payload(self) -> None:
        """源音频进 payload，且路径落在临时目录（上游只收临时目录内的绝对路径）。"""
        asset_id = self.make_asset(duration=12.5)
        payload = tasks.build_payload(
            self.make_request(task_type="cover", mode="cover", src_asset_id=asset_id,
                              audio_cover_strength=0.35),
            self.settings,
        )
        self.assertEqual(payload["task_type"], "cover")
        self.assertEqual(payload["audio_cover_strength"], 0.35)
        self.assertEqual(payload["batch_size"], 1)
        self.assertEqual(payload["audio_duration"], 12.5)
        src = Path(payload["src_audio_path"])
        self.assertTrue(src.is_absolute())
        self.assertEqual(src.parent, self.mirror_root)
        self.assertTrue(src.is_file())

    def test_cover_clamps_strength(self) -> None:
        """强度越界时夹到 0–1，而不是抛错（schema 已拦一层，这里兜底）。"""
        asset_id = self.make_asset()
        body = self.make_request(task_type="cover", mode="cover", src_asset_id=asset_id)
        object.__setattr__(body, "audio_cover_strength", 3.0)
        payload = tasks.build_payload(body, self.settings)
        self.assertEqual(payload["audio_cover_strength"], 1.0)

    def test_missing_asset_file_is_reported(self) -> None:
        """素材记录还在但文件被删：报「文件已丢失」，不要提交注定失败的任务。"""
        asset_id = self.make_asset()
        (self.settings.assets_dir / f"{asset_id}.mp3").unlink()
        with self.assertRaises(tasks.TaskError) as ctx:
            tasks.build_payload(
                self.make_request(task_type="cover", mode="cover", src_asset_id=asset_id),
                self.settings,
            )
        self.assertIn("丢失", str(ctx.exception))


class TestRepaint(_Base):
    """局部重绘参数。"""

    def setUp(self) -> None:
        super().setUp()
        self.asset_id = self.make_asset(duration=10.0)

    def build(self, **kwargs) -> dict:
        """用固定源音频组装一次重绘 payload。"""
        base = {"task_type": "repaint", "mode": "repaint", "src_asset_id": self.asset_id}
        base.update(kwargs)
        return tasks.build_payload(self.make_request(**base), self.settings)

    def test_repaint_requires_region(self) -> None:
        """没选区间时明确提示。"""
        with self.assertRaises(tasks.TaskError) as ctx:
            self.build()
        self.assertIn("区间", str(ctx.exception))

    def test_repaint_rejects_inverted_region(self) -> None:
        """终点早于起点 / 区间过短都拒绝。"""
        with self.assertRaises(tasks.TaskError):
            self.build(repainting_start=6.0, repainting_end=4.0)
        with self.assertRaises(tasks.TaskError):
            self.build(repainting_start=2.0, repainting_end=2.1)

    def test_repaint_rejects_region_beyond_duration(self) -> None:
        """区间超出音频长度时给出带实际时长的提示。"""
        with self.assertRaises(tasks.TaskError) as ctx:
            self.build(repainting_start=8.0, repainting_end=30.0)
        self.assertIn("10.0", str(ctx.exception))

    def test_repaint_uses_explicit_mask(self) -> None:
        """必须显式掩码，否则等于整首重写。"""
        payload = self.build(repainting_start=2.0, repainting_end=6.0, repaint_strength=0.8)
        self.assertEqual(payload["chunk_mask_mode"], "explicit")
        self.assertEqual(payload["repaint_mode"], "balanced")
        self.assertEqual(payload["repainting_start"], 2.0)
        self.assertEqual(payload["repainting_end"], 6.0)
        self.assertEqual(payload["repaint_strength"], 0.8)
        self.assertEqual(payload["batch_size"], 1)


class TestReference(_Base):
    """参考音频（风格参考，不复制内容）。"""

    def test_reference_added_to_text2music(self) -> None:
        """纯文本生成也能带参考音频。"""
        asset_id = self.make_asset()
        payload = tasks.build_payload(
            self.make_request(reference_asset_id=asset_id), self.settings
        )
        self.assertEqual(payload["task_type"], "text2music")
        self.assertTrue(Path(payload["reference_audio_path"]).is_file())

    def test_reference_and_source_are_separate(self) -> None:
        """翻唱可以同时带参考音频：两个字段各自独立。"""
        src_id = self.make_asset()
        ref_id = self.make_asset()
        payload = tasks.build_payload(
            self.make_request(
                task_type="cover", mode="cover", src_asset_id=src_id,
                reference_asset_id=ref_id, audio_cover_strength=0.5,
            ),
            self.settings,
        )
        self.assertNotEqual(payload["src_audio_path"], payload["reference_audio_path"])

    def test_invalid_asset_id_rejected(self) -> None:
        """素材 id 不合规时按「已失效」处理，不做路径拼接。"""
        with self.assertRaises(tasks.TaskError):
            tasks.build_payload(
                self.make_request(reference_asset_id="../../etc/passwd"), self.settings
            )


class TestBaseTasks(_Base):
    """分轨 / 加层 / 续写：需要 base 模型，payload 要带音轨名与模型名。"""

    def setUp(self) -> None:
        super().setUp()
        self.asset_id = self.make_asset(duration=10.0)

    def build(self, **kwargs) -> dict:
        """用固定源音频组装一次 base 任务 payload。"""
        base = {"src_asset_id": self.asset_id}
        base.update(kwargs)
        return tasks.build_payload(self.make_request(**base), self.settings)

    def test_lego_defaults_to_base_with_track_name(self) -> None:
        """加层默认走 base，并把音轨名带给上游。"""
        payload = self.build(task_type="lego", mode="lego", track_name="bass")
        self.assertEqual(payload["model"], models.BASE_MODEL)
        self.assertEqual(payload["track_name"], "bass")
        self.assertEqual(payload["batch_size"], 1)

    def test_lego_requires_track_name(self) -> None:
        """没选音轨时明确提示，而不是让上游瞎猜。"""
        with self.assertRaises(tasks.TaskError) as ctx:
            self.build(task_type="lego", mode="lego")
        self.assertIn("音轨", str(ctx.exception))

    def test_complete_without_classes(self) -> None:
        """续写不指定音轨类别也能提交。"""
        payload = self.build(task_type="complete", mode="complete")
        self.assertEqual(payload["model"], models.BASE_MODEL)
        self.assertNotIn("track_classes", payload)

    def test_complete_passes_track_classes(self) -> None:
        """指定类别时只保留合法音轨名。"""
        payload = self.build(
            task_type="complete", mode="complete", track_classes=["vocals", "nope"]
        )
        self.assertEqual(payload["track_classes"], ["vocals"])

    def test_explicit_turbo_rejects_base_task(self) -> None:
        """用户硬选 turbo 做分轨时要说明原因，而不是静默换成 base。"""
        with self.assertRaises(tasks.TaskError) as ctx:
            self.build(task_type="extract", mode="extract", track_name="drums",
                       model=models.TURBO_MODEL)
        self.assertIn("base", str(ctx.exception))

    def test_unknown_model_rejected(self) -> None:
        """未知模型名直接拒绝。"""
        with self.assertRaises(tasks.TaskError):
            self.build(task_type="text2music", model="acestep-v15-xl")

    def test_stem_payloads_share_source_mirror(self) -> None:
        """一次提多条：每条一个 payload，但源音频只镜像一份。"""
        body = self.make_request(task_type="extract", mode="extract", src_asset_id=self.asset_id)
        payloads = tasks.build_stem_payloads(body, self.settings, ["drums", "bass"])
        self.assertEqual([name for name, _ in payloads], ["drums", "bass"])
        self.assertEqual({item["model"] for _, item in payloads}, {models.BASE_MODEL})
        self.assertEqual(
            len({item["src_audio_path"] for _, item in payloads}), 1, "源音频应只镜像一次"
        )
        self.assertEqual(
            [item["track_name"] for _, item in payloads], ["drums", "bass"]
        )
        self.assertEqual({item["audio_duration"] for _, item in payloads}, {10.0})

    def test_stem_payloads_validate_names_and_count(self) -> None:
        """音轨名非法 / 一个没选 / 超过上限都要拒绝。"""
        body = self.make_request(task_type="extract", mode="extract", src_asset_id=self.asset_id)
        with self.assertRaises(tasks.TaskError):
            tasks.build_stem_payloads(body, self.settings, [])
        with self.assertRaises(tasks.TaskError):
            tasks.build_stem_payloads(body, self.settings, ["drums", "kazoo"])
        too_many = ["drums"] * (stems.MAX_STEMS_PER_REQUEST + 1)
        with self.assertRaises(tasks.TaskError):
            tasks.build_stem_payloads(body, self.settings, too_many)

    def test_stem_payloads_require_source(self) -> None:
        """没上传源音频时提示清楚。"""
        body = self.make_request(task_type="extract", mode="extract")
        with self.assertRaises(tasks.TaskError) as ctx:
            tasks.build_stem_payloads(body, self.settings, ["drums"])
        self.assertIn("源音频", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
