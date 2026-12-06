"""End-to-end smoke test for the bridge service.

Usage:
    python -m webui.selftest_bridge            # full flow (submits a 10s clip)
    python -m webui.selftest_bridge --quick    # health + library only

The test talks to the bridge over HTTP, so the bridge and the backend must both
be running.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request

BASE = os.getenv("STUDIO_BASE", "http://127.0.0.1:8187").rstrip("/")
MAX_WAIT = int(os.getenv("SELFTEST_MAX_WAIT", "900"))


def _request(method: str, path: str, payload: dict | None = None, headers: dict | None = None):
    """Send a request and return ``(status, headers, body_bytes)``."""
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    merged = {"Content-Type": "application/json"}
    merged.update(headers or {})
    req = urllib.request.Request(f"{BASE}{path}", data=data, headers=merged, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers or {}), exc.read()


def _json(method: str, path: str, payload: dict | None = None) -> dict:
    """Send a request and decode the JSON body, failing on HTTP errors."""
    status, _, body = _request(method, path, payload)
    if status >= 400:
        raise RuntimeError(f"{method} {path} -> {status}: {body[:200]!r}")
    return json.loads(body.decode("utf-8"))


def step_health() -> None:
    """Check that the bridge can reach the inference backend."""
    health = _json("GET", "/api/health")
    backend = health.get("backend") or {}
    if backend.get("status") != "ok":
        raise RuntimeError(f"backend not healthy: {backend}")
    print("[ok] health: bridge ok, backend ok")


def step_generate() -> str:
    """Submit a short instrumental track and return its id."""
    track = _json(
        "POST",
        "/api/generate",
        {"caption": "calm ambient pad, soft and warm", "lyrics": "[instrumental]", "duration": 10},
    )
    print("[ok] submitted track:", track["id"], "status:", track["status"])
    return track["id"]


def step_wait(track_id: str) -> dict:
    """Poll the track until it reaches a terminal state."""
    started = time.time()
    while True:
        track = _json("GET", f"/api/tracks/{track_id}")
        status = track["status"]
        if status in {"succeeded", "failed"}:
            elapsed = time.time() - started
            if status != "succeeded":
                raise RuntimeError(f"track failed: {track.get('error')}")
            print(f"[ok] succeeded in {elapsed:.1f}s")
            return track
        if time.time() - started > MAX_WAIT:
            raise TimeoutError(f"track {track_id} not finished after {MAX_WAIT}s")
        time.sleep(3)


def step_audio(track: dict) -> None:
    """Verify full download and byte-range delivery of the audio file."""
    url = track["audio_url"]
    status, headers, body = _request("GET", url)
    if status != 200 or not body:
        raise RuntimeError(f"full audio failed: status={status} size={len(body)}")
    content_type = headers.get("Content-Type") or headers.get("content-type")
    print(f"[ok] full audio: {len(body)} bytes, {content_type}")
    status, headers, body = _request("GET", url, headers={"Range": "bytes=0-1023"})
    if status != 206 or len(body) != 1024:
        raise RuntimeError(f"range audio failed: status={status} size={len(body)}")
    content_range = headers.get("Content-Range") or headers.get("content-range")
    print("[ok] range audio:", status, content_range)


def step_library(track_id: str) -> None:
    """Check that the finished track shows up in the library listing."""
    items = _json("GET", "/api/library?limit=10").get("items") or []
    if not any(item["id"] == track_id for item in items):
        raise RuntimeError("finished track missing from library")
    print("[ok] library lists the track")


def step_cleanup(track_id: str) -> None:
    """Delete the test track so repeated runs stay clean."""
    _json("DELETE", f"/api/tracks/{track_id}")
    print("[ok] cleaned up:", track_id)


def main(argv: list[str] | None = None) -> int:
    """Run the bridge smoke test and return an exit code."""
    parser = argparse.ArgumentParser(description="bridge smoke test")
    parser.add_argument("--quick", action="store_true", help="health + library only")
    parser.add_argument("--keep", action="store_true", help="keep the generated track")
    args = parser.parse_args(argv)
    print("target:", BASE)
    track_id: str | None = None
    try:
        step_health()
        _json("GET", "/api/library?limit=1")
        if args.quick:
            print("quick mode: done")
            return 0
        track_id = step_generate()
        track = step_wait(track_id)
        step_audio(track)
        step_library(track_id)
        print("PASS")
        return 0
    except (RuntimeError, ValueError, OSError, KeyError) as exc:
        print(f"[FAIL] {type(exc).__name__}: {exc}")
        return 1
    finally:
        if track_id and not args.keep:
            try:
                step_cleanup(track_id)
            except (RuntimeError, OSError):
                print("[warn] cleanup failed, track left in library:", track_id)


if __name__ == "__main__":
    sys.exit(main())
