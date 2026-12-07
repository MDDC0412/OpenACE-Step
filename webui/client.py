"""Thin async client for the upstream ACE-Step API.

Only the endpoints the bridge needs are wrapped: health, model listing, task
submission, task polling and audio download. Errors are translated into
``BackendError`` so the HTTP layer can return a readable Chinese message.
"""

from __future__ import annotations

import json
from typing import Any

import httpx

from webui.config import Settings


class BackendError(RuntimeError):
    """Raised when the upstream backend refuses a request or is unreachable."""


class AceStepClient:
    """Async wrapper around the local ACE-Step REST API."""

    def __init__(self, settings: Settings) -> None:
        """Create a client bound to ``settings.backend_base``."""
        self._settings = settings
        headers = {}
        if settings.api_key:
            headers["Authorization"] = f"Bearer {settings.api_key}"
        self._client = httpx.AsyncClient(
            base_url=settings.backend_base,
            headers=headers,
            timeout=httpx.Timeout(60.0, connect=10.0),
        )

    async def aclose(self) -> None:
        """Close the underlying HTTP connection pool."""
        await self._client.aclose()

    async def _request(self, method: str, path: str, payload: dict | None = None) -> Any:
        """Send one request and return the ``data`` field of the envelope."""
        try:
            response = await self._client.request(method, path, json=payload)
        except httpx.HTTPError as exc:
            raise BackendError(f"无法连接推理后端（{self._settings.backend_base}）：{exc}") from exc
        if response.status_code >= 400:
            raise BackendError(f"推理后端返回 {response.status_code}：{response.text[:300]}")
        try:
            body = response.json()
        except ValueError as exc:
            raise BackendError(f"推理后端返回了非 JSON 内容：{response.text[:200]}") from exc
        if isinstance(body, dict) and body.get("code") not in (None, 200):
            raise BackendError(f"推理后端错误：{body.get('error') or body}")
        return body.get("data") if isinstance(body, dict) else body

    async def health(self) -> dict:
        """Return the backend health payload."""
        return await self._request("GET", "/health")

    async def models(self) -> list[dict]:
        """Return the models currently loaded by the backend."""
        data = await self._request("GET", "/v1/models")
        if isinstance(data, dict):
            return list(data.get("models") or [])
        return list(data or [])

    async def model_inventory(self) -> dict:
        """Return the backend model inventory (loaded flags + supported task types)."""
        data = await self._request("GET", "/v1/model_inventory")
        return data if isinstance(data, dict) else {"models": []}

    async def init_model(self, model: str) -> dict:
        """Switch the resident DiT model (upstream ``/v1/init``), blocking until loaded.

        Loading takes ~10s on this machine; the client timeout is raised for exactly
        this call so a cold switch is not reported as "backend unreachable".
        """
        try:
            response = await self._client.post(
                "/v1/init",
                json={"model": model, "init_llm": False},
                timeout=httpx.Timeout(300.0, connect=10.0),
            )
        except httpx.HTTPError as exc:
            raise BackendError(f"切换模型失败（{model}）：{exc}") from exc
        if response.status_code >= 400:
            raise BackendError(f"切换模型返回 {response.status_code}：{response.text[:300]}")
        try:
            body = response.json()
        except ValueError as exc:
            raise BackendError(f"切换模型返回了非 JSON 内容：{response.text[:200]}") from exc
        if isinstance(body, dict) and body.get("code") not in (None, 200):
            raise BackendError(f"切换模型失败：{body.get('error') or body}")
        data = body.get("data") if isinstance(body, dict) else None
        return data if isinstance(data, dict) else {}

    async def release_task(self, payload: dict) -> str:
        """Submit a generation task and return its task id."""
        data = await self._request("POST", "/release_task", payload)
        task_id = (data or {}).get("task_id")
        if not task_id:
            raise BackendError(f"提交任务失败，未返回 task_id：{data}")
        return str(task_id)

    async def query_result(self, task_id: str) -> dict:
        """Return the status record for one task."""
        data = await self._request("POST", "/query_result", {"task_id_list": [task_id]})
        if not isinstance(data, list) or not data:
            raise BackendError(f"查询任务返回格式异常：{data}")
        return data[0]

    async def download(self, file_path: str) -> bytes:
        """Download a generated audio file by its backend-relative path.

        Absolute URLs are fetched with a throwaway client so the backend API key
        is never sent to a third-party host.
        """
        if not file_path or not (file_path.startswith("/") or file_path.startswith("http")):
            raise BackendError(f"后端未返回可用的音频路径：{file_path!r}")
        try:
            if file_path.startswith("http"):
                async with httpx.AsyncClient(timeout=120.0, follow_redirects=True) as external:
                    response = await external.get(file_path)
            else:
                response = await self._client.get(f"{self._settings.backend_base}{file_path}")
        except httpx.HTTPError as exc:
            raise BackendError(f"下载音频失败：{exc}") from exc
        if response.status_code >= 400:
            raise BackendError(f"下载音频返回 {response.status_code}")
        return response.content


def parse_result_files(record: dict) -> list[dict]:
    """Parse the JSON-encoded ``result`` field of a finished task."""
    raw = record.get("result") or "[]"
    try:
        parsed = json.loads(raw) if isinstance(raw, str) else raw
    except ValueError:
        return []
    if not isinstance(parsed, list):
        return []
    return [item for item in parsed if isinstance(item, dict)]
