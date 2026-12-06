"""End-to-end smoke test for the headless ACE-Step backend.

Usage:
    python selftest.py                 # full test: health -> models -> generate -> download
    python selftest.py --quick         # health + models only

Only the standard library is used, so it works with any Python 3.11+.
The generated audio is saved under data/selftest/.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BASE = os.getenv("ACESTEP_API_BASE", "http://127.0.0.1:8001").rstrip("/")
API_KEY = os.getenv("ACESTEP_API_KEY", "").strip()
OUT_DIR = ROOT / "data" / "selftest"


def _read_max_wait() -> int:
    """Read ``SELFTEST_MAX_WAIT`` with a readable error instead of a bare traceback."""
    raw = os.getenv("SELFTEST_MAX_WAIT", "900")
    try:
        return int(raw)
    except ValueError:
        print(f"[FAIL] SELFTEST_MAX_WAIT must be an integer, got {raw!r}")
        raise SystemExit(2) from None


MAX_WAIT_SECONDS = _read_max_wait()


def _auth_headers() -> dict[str, str]:
    """Return request headers, including bearer auth when ACESTEP_API_KEY is set."""
    headers = {"Content-Type": "application/json"}
    if API_KEY:
        headers["Authorization"] = f"Bearer {API_KEY}"
    return headers


def _request(method: str, path: str, payload: dict | None = None, timeout: int = 60):
    """Send a JSON request and return the decoded response body."""
    url = f"{BASE}{path}"
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=_auth_headers(), method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def step_health() -> None:
    """Check that the API process is alive."""
    body = _request("GET", "/health")
    if body.get("code") != 200:
        raise RuntimeError(f"unexpected health response: {body}")
    print("[ok] health:", body.get("data"))


def step_models() -> list[str]:
    """List the DiT models known to the backend.

    The upstream server answers in OpenAI style (``{"object": "list", "data": [...]}``),
    while the docs describe a ``{"models": [...]}`` envelope, so both shapes are accepted.
    """
    body = _request("GET", "/v1/models")
    data = body.get("data")
    if isinstance(data, dict):
        entries = data.get("models") or []
    else:
        entries = data or []
    names = [str(m.get("id") or m.get("name") or m) for m in entries]
    print("[ok] models:", ", ".join(names) if names else "(none loaded yet)")
    return names


def step_submit(duration: int, caption: str) -> str:
    """Submit a text2music task and return its task id."""
    payload = {
        "prompt": caption,
        "lyrics": "[instrumental]",
        "thinking": False,
        "sample_mode": False,
        "use_format": False,
        "use_cot_caption": False,
        "use_cot_language": False,
        "audio_duration": duration,
        "inference_steps": 8,
        "batch_size": 1,
        "audio_format": "mp3",
        "task_type": "text2music",
    }
    body = _request("POST", "/release_task", payload)
    task_id = body["data"]["task_id"]
    print("[ok] submitted task:", task_id)
    return task_id


def step_wait(task_id: str) -> list[dict]:
    """Poll /query_result until the task finishes, then return its results."""
    started = time.time()
    while True:
        body = _request("POST", "/query_result", {"task_id_list": [task_id]})
        data = body.get("data") or []
        if not data or not isinstance(data[0], dict):
            raise RuntimeError(f"unexpected query_result response: {body}")
        item = data[0]
        status = item.get("status")
        elapsed = time.time() - started
        if status == 1:
            results = json.loads(item.get("result") or "[]")
            print(f"[ok] finished in {elapsed:.1f}s, files: {len(results)}")
            return results
        if status == 2:
            raise RuntimeError(f"generation failed: {item}")
        if elapsed > MAX_WAIT_SECONDS:
            raise TimeoutError(f"task {task_id} not finished after {MAX_WAIT_SECONDS}s")
        print(f"     ... status={status} elapsed={elapsed:.0f}s")
        time.sleep(3)


def step_download(results: list[dict]) -> list[Path]:
    """Download every generated file into data/selftest/."""
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    saved: list[Path] = []
    for index, item in enumerate(results):
        rel = item.get("file") or ""
        if not rel:
            continue
        url = f"{BASE}{rel}" if rel.startswith("/") else rel
        suffix = Path(urllib.parse.urlparse(url).path).suffix or ".mp3"
        target = OUT_DIR / f"selftest_{index}{suffix}"
        req = urllib.request.Request(url, headers=_auth_headers())
        with urllib.request.urlopen(req, timeout=120) as resp, target.open("wb") as fh:
            fh.write(resp.read())
        size_kb = target.stat().st_size / 1024
        print(f"[ok] saved {target} ({size_kb:.1f} KB)")
        saved.append(target)
    return saved


def main(argv: list[str] | None = None) -> int:
    """Run the smoke test and return a process exit code."""
    parser = argparse.ArgumentParser(description="ACE-Step headless smoke test")
    parser.add_argument("--quick", action="store_true", help="health + models only")
    parser.add_argument("--duration", type=int, default=30, help="audio seconds (default 30)")
    args = parser.parse_args(argv)

    print(f"target: {BASE}")
    try:
        step_health()
        step_models()
        if args.quick:
            print("quick mode: done")
            return 0
        task_id = step_submit(args.duration, "calm solo piano, warm and intimate, slow tempo")
        files = step_download(step_wait(task_id))
        if not files:
            print("[FAIL] no audio file returned")
            return 1
        print("PASS")
        return 0
    except (
        urllib.error.URLError,
        RuntimeError,
        TimeoutError,
        ValueError,
        OSError,
        AssertionError,
        KeyError,
        IndexError,
        TypeError,
    ) as exc:
        print(f"[FAIL] {type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
