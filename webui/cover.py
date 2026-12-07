"""封面文件存储、上传校验与图片模型调用（HTTP 路由见 ``webui.routes_cover``）。

封面文件存放在 ``{data_dir}/covers/{track_id}.{png|jpg|webp}``：文件名只由作品
ID 与白名单扩展名拼出，绝不接受客户端提供的文件名。
"""

from __future__ import annotations

import base64
import binascii
import logging
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx

from webui.config import Settings

logger = logging.getLogger("webui.cover")

MAX_COVER_BYTES = 8 * 1024 * 1024
IMAGE_EXTENSIONS = ("png", "jpg", "webp")
DEFAULT_IMAGE_PATH = "/images/generations"


class CoverError(RuntimeError):
    """封面校验、存储或图片模型调用失败（消息为可读中文）。"""


def _covers_dir(settings: Settings) -> Path:
    """返回并确保存在 ``{data_dir}/covers`` 目录。"""
    directory = settings.data_dir.resolve() / "covers"
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def cover_file(settings: Settings, track_id: str, extension: str) -> Path:
    """由 track_id 与白名单扩展名拼出封面路径，客户端文件名一律忽略。"""
    name = Path(track_id or "").name
    if not name or name != track_id or name.startswith("."):
        raise CoverError("作品 ID 非法")
    ext = extension if extension in IMAGE_EXTENSIONS else "png"
    return _covers_dir(settings) / f"{name}.{ext}"


def resolve_cover_path(settings: Settings, cover_path: str | None) -> Path | None:
    """解析数据库里的封面路径，拒绝 covers 目录之外或不存在的文件。"""
    if not cover_path:
        return None
    candidate = Path(cover_path)
    if not candidate.is_absolute():
        candidate = settings.data_dir / candidate
    resolved = candidate.resolve()
    try:
        resolved.relative_to(_covers_dir(settings).resolve())
    except ValueError:
        return None
    return resolved if resolved.is_file() else None


def _unlink(path: Path) -> None:
    """尽力删除文件；被占用时只记 warning（封面可以重新生成）。"""
    try:
        path.unlink(missing_ok=True)
    except OSError as exc:
        logger.warning("删除封面文件失败 %s：%s", path, exc)


def save_cover(settings: Settings, track_id: str, payload: bytes, extension: str) -> str:
    """写入封面并清掉同名的旧扩展名文件，返回相对 data_dir 的路径。"""
    if not payload:
        raise CoverError("封面图片内容为空")
    if len(payload) > MAX_COVER_BYTES:
        raise CoverError("封面不能超过 8MB")
    target = cover_file(settings, track_id, extension)
    for ext in IMAGE_EXTENSIONS:
        stale = target.with_name(f"{target.stem}.{ext}")
        if stale != target:
            _unlink(stale)
    target.write_bytes(payload)
    return target.relative_to(settings.data_dir.resolve()).as_posix()


def remove_cover(settings: Settings, track: dict[str, Any] | None) -> None:
    """删除作品的封面文件，失败只记 warning（数据库行由调用方处理）。"""
    path = resolve_cover_path(settings, (track or {}).get("cover_path"))
    if path is not None:
        _unlink(path)


def decode_base64_image(data: str) -> bytes:
    """解码 base64 图片（容忍 data URL 前缀），校验合法且不超过 8MB。"""
    text = (data or "").strip()
    if text[:5].lower() == "data:" and "," in text:
        text = text.split(",", 1)[1]
    compact = "".join(text.split())
    if not compact:
        raise CoverError("封面数据为空")
    if len(compact) * 3 // 4 > MAX_COVER_BYTES + 2:
        raise CoverError("封面不能超过 8MB")
    try:
        payload = base64.b64decode(compact, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise CoverError("封面数据不是合法的 base64") from exc
    if not payload or len(payload) > MAX_COVER_BYTES:
        raise CoverError("封面不能超过 8MB")
    return payload


async def _download_image(url: str) -> bytes:
    """用临时 client 下载模型返回的图片 URL（不带本机后端 Key）。

    只允许 http/https，且拒绝回环/内网地址——设置页里的服务地址是用户可改的，
    不能让桥接层被诱导去访问本机或内网（SSRF 防护）。
    """
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise CoverError("图片模型返回的下载地址不合法")
    host = parts.hostname.lower()
    if host in {"localhost", "127.0.0.1", "::1"} or host.startswith(("127.", "10.", "192.168.", "169.254.")):
        raise CoverError("图片模型返回的是内网地址，已拒绝下载")
    if host.startswith("172."):
        try:
            second = int(host.split(".")[1])
        except (IndexError, ValueError):
            second = 0
        if 16 <= second <= 31:
            raise CoverError("图片模型返回的是内网地址，已拒绝下载")
    try:
        async with httpx.AsyncClient(timeout=120.0, follow_redirects=True) as client:
            response = await client.get(url)
    except httpx.HTTPError as exc:
        raise CoverError(
            f"图片模型返回的是外链，下载失败（{exc}）；如该域名本机不可达，"
            "请在设置里换一个直接返回图片字节的服务"
        ) from exc
    if response.status_code >= 400:
        raise CoverError(f"下载生成的封面失败（HTTP {response.status_code}）")
    if not response.content or len(response.content) > MAX_COVER_BYTES:
        raise CoverError("图片模型返回的封面大小异常")
    return response.content


async def _post_image(settings: Settings, prompt: str) -> dict:
    """向图片模型发起一次生成请求，返回原始 JSON。

    优先要求 ``response_format=b64_json``（避免依赖外部图床）；
    个别兼容服务不认这个参数，400/422 时退回默认参数再试一次。
    """
    url = f"{settings.image_base_url.rstrip('/')}{settings.image_path or DEFAULT_IMAGE_PATH}"
    base = {"model": settings.image_model, "prompt": prompt, "n": 1, "size": "1024x1024"}
    headers = {"Authorization": f"Bearer {settings.image_api_key}"}
    try:
        async with httpx.AsyncClient(timeout=settings.image_timeout) as client:
            response = await client.post(url, json={**base, "response_format": "b64_json"}, headers=headers)
            if response.status_code in (400, 422):
                logger.info("图片服务不支持 response_format，退回默认参数重试")
                response = await client.post(url, json=base, headers=headers)
            if response.status_code >= 400:
                logger.warning("图片模型返回 %d：%s", response.status_code, response.text[:300])
                raise CoverError(f"图片模型返回 HTTP {response.status_code}，请检查配置或稍后重试")
            payload = response.json()
    except httpx.TimeoutException as exc:
        raise CoverError("图片模型请求超时，请稍后重试") from exc
    except httpx.HTTPError as exc:
        raise CoverError(f"无法连接图片模型：{exc}") from exc
    except ValueError as exc:
        raise CoverError("图片模型返回了无法解析的内容") from exc
    if not isinstance(payload, dict):
        raise CoverError("图片模型返回了无法解析的内容")
    return payload


async def request_cover(settings: Settings, prompt: str) -> bytes:
    """调用 OpenAI 兼容图片模型生成封面，返回图片字节；失败抛 ``CoverError``。"""
    payload = await _post_image(settings, prompt)
    items = payload.get("data")
    first = items[0] if isinstance(items, list) and items and isinstance(items[0], dict) else {}
    b64 = first.get("b64_json")
    if isinstance(b64, str) and b64.strip():
        return decode_base64_image(b64)
    link = first.get("url")
    if isinstance(link, str) and link.startswith("http"):
        return await _download_image(link)
    raise CoverError("图片模型未返回可用的封面数据")
