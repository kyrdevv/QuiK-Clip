"""Tests for Live Production Dashboard API, SSE stream, static hosting, sidecar, and cross-process cancellation."""

from __future__ import annotations

import asyncio
import errno
import http.client
import json
import os
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Iterator

import pytest

import dropzone_clipper.mcp_server as mcp_mod
import dropzone_clipper.ui_server as ui_mod
from dropzone_clipper.config import Config, PathsConfig, QueueConfig
from dropzone_clipper.queue import JobQueue
from dropzone_clipper.ui_server import create_ui_server, shutdown_ui_server


def _fake_health(_cfg: Config) -> dict[str, Any]:
    return {
        "ok": True,
        "gpu": "NVIDIA GeForce GTX 1660 SUPER",
        "hardware": {
            "best_encoder": "h264_nvenc",
            "available_encoders": ["h264_nvenc", "libx264"],
        },
        "tools": {
            "ffmpeg": {"ok": True, "version": "ffmpeg 7.1"},
        },
    }


@contextmanager
def _running_live_studio(
    cfg: Config,
    monkeypatch: pytest.MonkeyPatch,
    processor=None,
) -> Iterator[tuple[str, int, JobQueue, ui_mod.StudioHTTPServer]]:
    monkeypatch.setattr(ui_mod, "check_environment", _fake_health)
    q = JobQueue(
        cfg,
        processor=processor or (lambda _p: {"ok": True, "clips": []}),
        recover_orphans=False,
    )
    server = create_ui_server(cfg, host="127.0.0.1", port=0, queue=q)
    port = int(server.server_address[1])
    base = f"http://127.0.0.1:{port}"
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    thread.start()
    try:
        yield base, port, q, server
    finally:
        shutdown_ui_server(server)
        thread.join(timeout=2.0)
        q.shutdown(wait=True)


def _insert_job_row(
    db_path: Path,
    *,
    job_id: str,
    user_id: str = "default",
    source: str,
    status: str,
    stage: str,
    progress: float,
    eta_sec: float | None = None,
    params: dict[str, Any] | None = None,
    owner_pid: int | None = None,
    result: dict[str, Any] | None = None,
    error: str | None = None,
    created_at: str,
    updated_at: str,
) -> None:
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute(
            """
            INSERT INTO jobs (
                job_id, user_id, source, status, stage, progress, eta_sec,
                params_json, owner_pid, result_json, error, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                job_id,
                user_id,
                source,
                status,
                stage,
                progress,
                eta_sec,
                json.dumps(params) if params is not None else None,
                owner_pid,
                json.dumps(result) if result is not None else None,
                error,
                created_at,
                updated_at,
            ),
        )
        conn.commit()
    finally:
        conn.close()


def test_api_live_snapshot_schema_origins_clips_and_summary(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    clip1 = out_dir / "vod_clip_01.mp4"
    clip1.write_bytes(b"mp4-1")
    cover1 = out_dir / "vod_clip_01.cover.jpg"
    cover1.write_bytes(b"jpg-1")
    srt1 = out_dir / "vod_clip_01.srt"
    srt1.write_text("1\n00:00:00,000 --> 00:00:01,000\nACE\n", encoding="utf-8")
    kit1 = out_dir / "vod_clip_01.kit.zip"
    kit1.write_bytes(b"zip-1")
    clip2 = out_dir / "stream_clip_02.mp4"
    clip2.write_bytes(b"mp4-2")

    cfg = Config(
        queue=QueueConfig(db_path=str(tmp_path / "live.db")),
        paths=PathsConfig(output_dir=str(out_dir)),
        root_dir=tmp_path,
    )

    with _running_live_studio(cfg, monkeypatch) as (base, _port, q, _srv):
        now = datetime.now(UTC)
        # Active MCP job owned by another (dead) PID -> origin='mcp', owner_alive=False
        # plus we test another active MCP job owned by an alive non-self PID (parent PID if != self)
        other_alive_pid = os.getppid()
        if other_alive_pid <= 1 or other_alive_pid == os.getpid():
            other_alive_pid = 999999  # fallback if container PID 1

        _insert_job_row(
            q.db_path,
            job_id="mcp_run_1",
            user_id="agent",
            source="https://twitch.tv/videos/123456789",
            status="running",
            stage="rendering",
            progress=0.65,
            eta_sec=18.5,
            params={"mode": "split", "max_clips": 5},
            owner_pid=other_alive_pid,
            result={
                "ok": True,
                "clips": [
                    {
                        "clip": str(clip1),
                        "hook": "INSANE ACE",
                        "score_breakdown": {"virality": 88.4},
                    }
                ],
            },
            created_at=(now - timedelta(seconds=42)).isoformat(),
            updated_at=(now - timedelta(seconds=2)).isoformat(),
        )

        # Completed Studio job owned by current PID with ui_meta -> origin='studio'
        _insert_job_row(
            q.db_path,
            job_id="studio_done_1",
            user_id="studio",
            source="/recordings/match_replay.mp4",
            status="completed",
            stage="completed",
            progress=1.0,
            eta_sec=0.0,
            params={"mode": "blur", "max_clips": 0, "overrides": {"_ui": {"cam_box": "10,10,200,150"}}},
            owner_pid=os.getpid(),
            result={
                "ok": True,
                "clips": [
                    {
                        "clip": str(clip2),
                        "hook": "CLUTCH 1V4",
                        "virality_score": 71.6,
                    }
                ],
            },
            created_at=(now - timedelta(seconds=120)).isoformat(),
            updated_at=(now - timedelta(seconds=60)).isoformat(),
        )

        # Queued MCP job with dead PID
        _insert_job_row(
            q.db_path,
            job_id="mcp_queue_1",
            user_id="agent",
            source="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            status="queued",
            stage="queued",
            progress=0.0,
            params={"mode": "track", "max_clips": 3},
            owner_pid=99999999,
            created_at=(now - timedelta(seconds=10)).isoformat(),
            updated_at=(now - timedelta(seconds=10)).isoformat(),
        )

        # Failed & cancelled jobs for summary counts
        _insert_job_row(
            q.db_path,
            job_id="job_fail_1",
            user_id="studio",
            source="/recordings/broken.mp4",
            status="failed",
            stage="analyzing",
            progress=0.30,
            owner_pid=os.getpid(),
            error="ffprobe failed",
            created_at=(now - timedelta(seconds=200)).isoformat(),
            updated_at=(now - timedelta(seconds=180)).isoformat(),
        )
        _insert_job_row(
            q.db_path,
            job_id="job_cancel_1",
            user_id="agent",
            source="/recordings/stopped.mp4",
            status="cancelled",
            stage="cancelled",
            progress=1.0,
            owner_pid=99999998,
            error="Cancelled by user",
            created_at=(now - timedelta(seconds=300)).isoformat(),
            updated_at=(now - timedelta(seconds=250)).isoformat(),
        )

        with urllib.request.urlopen(f"{base}/api/live", timeout=5) as resp:
            assert resp.status == 200
            data = json.loads(resp.read().decode("utf-8"))

        assert data["ok"] is True
        assert isinstance(data["server_time"], str) and data["server_time"]
        assert isinstance(data["version"], str) and data["version"]
        assert data["db_path"] == str(q.db_path)

        summary = data["summary"]
        assert summary["total_jobs"] == 5
        assert summary["active_count"] == 2
        assert summary["queued_count"] == 1
        assert summary["running_count"] == 1
        assert summary["completed_count"] == 1
        assert summary["failed_count"] == 1
        assert summary["cancelled_count"] == 1
        assert summary["total_clips_produced"] == 2
        assert summary["avg_virality"] == 80.0
        if other_alive_pid != 999999:
            assert summary["mcp_connected_count"] >= 1

        assert len(data["active_jobs"]) == 2
        assert len(data["recent_jobs"]) == 5

        by_id = {j["job_id"]: j for j in data["recent_jobs"]}
        mcp_job = by_id["mcp_run_1"]
        assert mcp_job["origin"] == "mcp"
        assert mcp_job["source_name"] == "123456789"
        assert mcp_job["stage"] == "rendering"
        assert mcp_job["stage_index"] == 5
        assert mcp_job["stages"] == [
            "queued",
            "probing",
            "ingesting",
            "analyzing",
            "reframing",
            "rendering",
            "packaging",
            "completed",
        ]
        assert mcp_job["elapsed_sec"] >= 40.0
        assert mcp_job["clips_done"] == 1
        assert mcp_job["clips"][0]["clip_name"] == "vod_clip_01.mp4"
        assert mcp_job["clips"][0]["file_url"].startswith("/api/file?path=")
        assert mcp_job["clips"][0]["cover_url"] is not None
        assert mcp_job["clips"][0]["cover_url"].startswith("/api/file?path=")
        assert mcp_job["clips"][0]["srt_url"] is not None
        assert mcp_job["clips"][0]["srt_url"].startswith("/api/file?path=")
        assert mcp_job["clips"][0]["kit_url"] is not None
        assert mcp_job["clips"][0]["kit_url"].startswith("/api/file?path=")
        assert mcp_job["clips"][0]["virality_score"] == 88.4

        studio_job = by_id["studio_done_1"]
        assert studio_job["origin"] == "studio"
        assert studio_job["owner_alive"] is True
        assert studio_job["source_name"] == "match_replay.mp4"
        assert studio_job["stage_index"] == 7
        assert 59.0 <= studio_job["elapsed_sec"] <= 61.0
        assert isinstance(studio_job["clips"][0]["file_url"], str)
        assert studio_job["clips"][0]["cover_url"] is None
        assert studio_job["clips"][0]["srt_url"] is None
        assert studio_job["clips"][0]["kit_url"] is None
        assert studio_job["clips"][0]["virality_score"] == 71.6

        assert by_id["mcp_queue_1"]["stage_index"] == 0
        assert by_id["job_fail_1"]["stage_index"] == 3
        assert by_id["job_fail_1"]["stage_index"] < 7
        assert by_id["job_cancel_1"]["stage_index"] == 0
        assert by_id["job_cancel_1"]["stage_index"] < 7

        assert len(data["clips_feed"]) == 2
        feed_by_name = {c["clip_name"]: c for c in data["clips_feed"]}
        assert feed_by_name["vod_clip_01.mp4"]["job_id"] == "mcp_run_1"
        assert feed_by_name["vod_clip_01.mp4"]["origin"] == "mcp"
        assert feed_by_name["vod_clip_01.mp4"]["job_status"] == "running"
        assert feed_by_name["stream_clip_02.mp4"]["job_id"] == "studio_done_1"
        assert feed_by_name["stream_clip_02.mp4"]["origin"] == "studio"

        assert data["health"] == {
            "ok": True,
            "gpu": "NVIDIA GeForce GTX 1660 SUPER",
            "nvenc": True,
            "ffmpeg": True,
        }


def test_api_events_sse_once_and_clean_shutdown(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cfg = Config(
        queue=QueueConfig(db_path=str(tmp_path / "sse.db")),
        paths=PathsConfig(output_dir=str(tmp_path / "out")),
        root_dir=tmp_path,
    )
    with _running_live_studio(cfg, monkeypatch) as (base, port, _q, srv):
        with urllib.request.urlopen(f"{base}/api/events?once=1", timeout=5) as resp:
            assert resp.status == 200
            assert resp.headers["Content-Type"] == "text/event-stream; charset=utf-8"
            assert resp.headers["Cache-Control"] == "no-cache"
            assert resp.headers["Connection"] == "close"
            assert resp.headers["X-Accel-Buffering"] == "no"
            body = resp.read().decode("utf-8")

        assert body.startswith("event: live\ndata: ")
        assert body.endswith("\n\n")
        data_line = [ln for ln in body.splitlines() if ln.startswith("data: ")][0]
        payload = json.loads(data_line[len("data: ") :])
        assert payload["ok"] is True
        assert "summary" in payload
        assert "active_jobs" in payload
        assert "health" in payload

        # Also verify a long-lived SSE connection exits promptly when server stops
        received_first = threading.Event()
        stream_done = threading.Event()

        def _consume_stream() -> None:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            try:
                conn.request("GET", "/api/events")
                r = conn.getresponse()
                assert r.status == 200
                line = r.readline()
                if line.startswith(b"event: live"):
                    received_first.set()
                # Read until EOF triggered by server shutdown
                r.read()
            except OSError:
                pass
            finally:
                conn.close()
                stream_done.set()

        t = threading.Thread(target=_consume_stream, daemon=True)
        t.start()
        assert received_first.wait(timeout=3.0)
        srv._stop_events.set()
        assert stream_done.wait(timeout=3.0)


def test_live_static_hosting_fallback_assets_and_traversal_block(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_bundle = tmp_path / "live_ui"
    monkeypatch.setattr(ui_mod, "_LIVE_UI_DIR", fake_bundle)

    cfg = Config(
        queue=QueueConfig(db_path=str(tmp_path / "static.db")),
        paths=PathsConfig(output_dir=str(tmp_path / "out")),
        root_dir=tmp_path,
    )
    with _running_live_studio(cfg, monkeypatch) as (base, port, _q, _srv):
        # Fallback HTML when bundle isn't built yet
        for route in ("/live", "/live/", "/dashboard"):
            with urllib.request.urlopen(f"{base}{route}", timeout=5) as resp:
                assert resp.status == 200
                assert resp.headers["Content-Type"].startswith("text/html")
                html = resp.read().decode("utf-8")
                assert "npm run build:live" in html
                assert 'href="/"' in html

        # Studio workbench preserves classic UI and adds Live Monitor link + auto refresh
        with urllib.request.urlopen(f"{base}/", timeout=5) as resp:
            studio_html = resp.read().decode("utf-8")
        assert "QuiK-Clip Studio" in studio_html
        assert 'href="/live"' in studio_html
        assert "setInterval(loadJobs, 3000)" in studio_html

        # Now materialize a built bundle + assets + outside secret file
        assets_dir = fake_bundle / "assets"
        assets_dir.mkdir(parents=True)
        (fake_bundle / "index.html").write_text("<!doctype html><html><body>LIVE_BUNDLE_OK</body></html>", encoding="utf-8")
        (assets_dir / "app.js").write_text("console.log('live');", encoding="utf-8")
        (assets_dir / "app.css").write_text("body{color:#fff}", encoding="utf-8")
        (tmp_path / "secret.txt").write_text("TOP_SECRET", encoding="utf-8")

        with urllib.request.urlopen(f"{base}/live", timeout=5) as resp:
            assert resp.status == 200
            assert "LIVE_BUNDLE_OK" in resp.read().decode("utf-8")

        with urllib.request.urlopen(f"{base}/live/assets/app.js", timeout=5) as resp:
            assert resp.status == 200
            assert resp.headers["Content-Type"] == "application/javascript; charset=utf-8"
            assert resp.read().decode("utf-8") == "console.log('live');"

        with urllib.request.urlopen(f"{base}/live/assets/app.css", timeout=5) as resp:
            assert resp.status == 200
            assert resp.headers["Content-Type"] == "text/css; charset=utf-8"
            assert resp.read().decode("utf-8") == "body{color:#fff}"

        # Missing asset -> 404
        with pytest.raises(urllib.error.HTTPError) as exc_404:
            urllib.request.urlopen(f"{base}/live/assets/does-not-exist.js", timeout=5)
        assert exc_404.value.code == 404

        # Raw path traversal ../ -> 403
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            conn.request("GET", "/live/assets/../../secret.txt")
            r1 = conn.getresponse()
            r1.read()
            assert r1.status in (403, 404)
            assert r1.status == 403

            conn.request("GET", "/live/assets/%2e%2e/%2e%2e/secret.txt")
            r2 = conn.getresponse()
            r2.read()
            assert r2.status == 403
        finally:
            conn.close()


def test_cross_process_cancellation_across_two_job_queues(tmp_path: Path) -> None:
    vid = tmp_path / "vod.mp4"
    vid.write_bytes(b"fake-video")
    db_path = tmp_path / "shared.db"
    cfg = Config(
        queue=QueueConfig(db_path=str(db_path), max_workers=1),
        root_dir=tmp_path,
    )

    started = threading.Event()
    saw_cancel = threading.Event()
    proc_holder: list[subprocess.Popen[bytes]] = []
    q_a_holder: list[JobQueue] = []

    def _long_worker(payload: dict[str, Any]) -> dict[str, Any]:
        job_id = str(payload["job_id"])
        q_a = q_a_holder[0]
        # Spawn a harmless sleeping child process to verify cross-process cancel terminates it
        proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        proc_holder.append(proc)
        q_a.register_process(job_id, proc)
        started.set()
        try:
            deadline = time.monotonic() + 5.0
            while time.monotonic() < deadline:
                if q_a.is_cancelled(job_id):
                    saw_cancel.set()
                    return {"ok": False, "status": "cancelled"}
                time.sleep(0.05)
            return {"ok": True, "clips": []}
        finally:
            q_a.unregister_process(job_id, proc)
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=2)

    q_a = JobQueue(cfg, processor=_long_worker, recover_orphans=False)
    q_a_holder.append(q_a)
    q_b = JobQueue(cfg, processor=lambda _p: {"ok": True}, recover_orphans=False)

    try:
        enq = q_a.enqueue(str(vid), user_id="mcp-agent")
        assert enq["ok"] is True
        job_id = enq["job_id"]
        assert started.wait(timeout=3.0)

        # Cancel from separate JobQueue instance (simulating ui_server cancelling an MCP job)
        cancel_res = q_b.cancel_job(job_id)
        assert cancel_res["ok"] is True
        assert cancel_res["status"] == "cancelled"
        # Cross-process cancel must not leak _cancel_events entries in the cancelling queue
        assert job_id not in q_b._cancel_events

        # Queue A detects SQLite cancellation within throttle window and terminates child proc
        assert saw_cancel.wait(timeout=3.0)
        assert proc_holder and proc_holder[0].poll() is not None
        final_st = q_a.get_status(job_id)
        assert final_st["status"] == "cancelled"
        assert final_st["stage"] != "cancelled"
        assert final_st["progress"] < 1.0
    finally:
        q_b.shutdown(wait=True)
        q_a.shutdown(wait=True)


def test_mcp_server_ui_port_sidecar_starts_and_logs_stderr_only(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    cfg_file = tmp_path / "config.json"
    cfg_file.write_text(
        json.dumps(
            {
                "queue": {"db_path": str(tmp_path / "mcp_sidecar.db")},
                "paths": {"output_dir": str(tmp_path / "out")},
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(ui_mod, "check_environment", _fake_health)

    captured_url: list[str] = []
    captured_dashboard_urls: list[str | None] = []

    def _fake_build_server(
        cfg: Config,
        queue: JobQueue | None = None,
        *,
        dashboard_url: str | None = None,
    ) -> Any:
        assert queue is not None
        captured_dashboard_urls.append(dashboard_url)

        class _DummyServer:
            def run(self, transport: str = "stdio", **_kwargs: Any) -> None:
                # Verify sidecar is live while MCP runs
                err_so_far = capsys.readouterr()
                assert err_so_far.out == ""
                assert "[mcp] Live Production Dashboard at http://127.0.0.1:" in err_so_far.err
                for token in err_so_far.err.split():
                    if token.startswith("http://127.0.0.1:"):
                        captured_url.append(token.rstrip("/"))
                        break
                assert captured_url
                base_url = captured_url[0].removesuffix("/live")
                with urllib.request.urlopen(f"{base_url}/api/live", timeout=5) as resp:
                    assert resp.status == 200
                    payload = json.loads(resp.read().decode("utf-8"))
                    assert payload["ok"] is True
                    assert payload["db_path"] == str(queue.db_path)

        return _DummyServer()

    monkeypatch.setattr(mcp_mod, "build_server", _fake_build_server)

    # Pick a free ephemeral port via socket bind
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        free_port = int(s.getsockname()[1])

    mcp_mod.main(["--config", str(cfg_file), "--transport", "stdio", "--ui-port", str(free_port)])
    assert captured_url == [f"http://127.0.0.1:{free_port}/live"]
    assert captured_dashboard_urls == [f"http://127.0.0.1:{free_port}/live"]
    # Verify sidecar shut down cleanly after main() returned
    with pytest.raises(OSError):
        urllib.request.urlopen(f"http://127.0.0.1:{free_port}/api/live", timeout=1)


def test_live_explicit_origin_sidecar_unique_mcp_pids_and_aborted_stages(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    vid = tmp_path / "sample.mp4"
    vid.write_bytes(b"fake-video")

    cfg = Config(
        queue=QueueConfig(db_path=str(tmp_path / "origin.db")),
        paths=PathsConfig(output_dir=str(out_dir)),
        root_dir=tmp_path,
    )

    fail_started = threading.Event()
    q_holder: list[JobQueue] = []

    def _failing_proc(payload: dict[str, Any]) -> dict[str, Any]:
        jid = str(payload["job_id"])
        q_holder[0].report_progress(jid, "reframing", 0.45, eta_sec=9.0)
        fail_started.set()
        return {"ok": False, "error": "nvenc error"}

    with _running_live_studio(cfg, monkeypatch, processor=_failing_proc) as (base, _port, q, _srv):
        q_holder.append(q)
        now = datetime.now(UTC)
        self_pid = os.getpid()

        # Three MCP jobs owned by the SAME alive PID (sidecar mode: owner_pid == os.getpid())
        for idx in range(3):
            _insert_job_row(
                q.db_path,
                job_id=f"sidecar_mcp_{idx}",
                user_id="agent",
                source=f"https://example.com/vod_{idx}",
                status="running" if idx == 0 else "completed",
                stage="rendering" if idx == 0 else "completed",
                progress=0.55 if idx == 0 else 1.0,
                params={"mode": "split", "max_clips": 2, "origin": "mcp"},
                owner_pid=self_pid,
                result={"ok": True, "clips": [{"hook": "NO_PATH_CLIP"}]} if idx == 1 else None,
                created_at=(now - timedelta(seconds=30 + idx)).isoformat(),
                updated_at=(now - timedelta(seconds=5)).isoformat(),
            )

        # Failed job executed through JobQueue must preserve last active stage & progress
        enq = q.enqueue(str(vid), user_id="studio", origin="studio")
        assert enq["ok"] is True
        fail_jid = enq["job_id"]
        assert fail_started.wait(timeout=3.0)
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline:
            if q.get_status(fail_jid)["status"] == "failed":
                break
            time.sleep(0.02)
        fail_st = q.get_status(fail_jid)
        assert fail_st["status"] == "failed"
        assert fail_st["stage"] == "reframing"
        assert fail_st["progress"] == pytest.approx(0.45)

        with urllib.request.urlopen(f"{base}/api/live", timeout=5) as resp:
            assert resp.status == 200
            data = json.loads(resp.read().decode("utf-8"))

        # 3 MCP jobs sharing 1 alive PID -> mcp_connected_count == 1 (not 3)
        assert data["summary"]["mcp_connected_count"] == 1

        by_id = {j["job_id"]: j for j in data["recent_jobs"]}
        for idx in range(3):
            assert by_id[f"sidecar_mcp_{idx}"]["origin"] == "mcp"
        # Missing clip path still guarantees file_url is "" (never None) and srt_url/kit_url are None
        no_path_clip = by_id["sidecar_mcp_1"]["clips"][0]
        assert no_path_clip["file_url"] == ""
        assert no_path_clip["srt_url"] is None
        assert no_path_clip["kit_url"] is None

        # Studio job failed at reframing keeps stage_index == 4 (< 7) and origin == "studio"
        assert by_id[fail_jid]["origin"] == "studio"
        assert by_id[fail_jid]["stage"] == "reframing"
        assert by_id[fail_jid]["stage_index"] == 4
        assert by_id[fail_jid]["stage_index"] < 7


def test_mcp_sidecar_bind_failure_shuts_down_job_queue(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cfg_file = tmp_path / "config.json"
    cfg_file.write_text(
        json.dumps({"queue": {"db_path": str(tmp_path / "bind_fail.db")}}),
        encoding="utf-8",
    )

    shutdown_called = threading.Event()
    orig_shutdown = JobQueue.shutdown

    def _tracked_shutdown(self: JobQueue, wait: bool = True) -> None:
        shutdown_called.set()
        orig_shutdown(self, wait=wait)

    monkeypatch.setattr(JobQueue, "shutdown", _tracked_shutdown)
    monkeypatch.setattr(
        ui_mod,
        "create_ui_server",
        lambda *a, **kw: (_ for _ in ()).throw(OSError(errno.EACCES, "Permission denied")),
    )

    with pytest.raises(OSError, match="Permission denied"):
        mcp_mod.main(["--config", str(cfg_file), "--transport", "stdio", "--ui-port", "19999"])
    assert shutdown_called.is_set()


def test_mcp_default_auto_launches_live_dashboard(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert mcp_mod.DEFAULT_UI_PORT == 3000

    cfg_file = tmp_path / "config.json"
    cfg_file.write_text(
        json.dumps(
            {
                "queue": {"db_path": str(tmp_path / "default_ui.db")},
                "paths": {"output_dir": str(tmp_path / "out")},
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.delenv("QUIK_CLIP_UI_PORT", raising=False)
    monkeypatch.delenv("DROPZONE_UI_PORT", raising=False)
    monkeypatch.setattr(ui_mod, "check_environment", _fake_health)

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        free_port = int(s.getsockname()[1])
    monkeypatch.setattr(mcp_mod, "DEFAULT_UI_PORT", free_port)

    seen_dashboard_url: list[str | None] = []
    expected_url = f"http://127.0.0.1:{free_port}/live"

    def _fake_build_server(
        cfg: Config,
        queue: JobQueue | None = None,
        *,
        dashboard_url: str | None = None,
    ) -> Any:
        assert queue is not None
        seen_dashboard_url.append(dashboard_url)

        class _DummyServer:
            def run(self, transport: str = "stdio", **_kwargs: Any) -> None:
                captured = capsys.readouterr()
                assert captured.out == ""
                assert f"[mcp] Live Production Dashboard at {expected_url}" in captured.err
                with urllib.request.urlopen(expected_url, timeout=5) as resp:
                    assert resp.status == 200

        return _DummyServer()

    monkeypatch.setattr(mcp_mod, "build_server", _fake_build_server)

    mcp_mod.main(["--config", str(cfg_file), "--transport", "stdio"])
    assert seen_dashboard_url == [expected_url]
    # Verify sidecar shut down cleanly after main() returned
    with pytest.raises(OSError):
        urllib.request.urlopen(expected_url, timeout=1)


@pytest.mark.parametrize(
    ("extra_args", "env_port"),
    [
        (["--no-ui"], None),
        (["--no-ui", "--ui-port", "19991"], "19992"),
        (["--ui-port", "0"], "19992"),
        ([], "0"),
    ],
)
def test_mcp_ui_opt_out_skips_sidecar(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    extra_args: list[str],
    env_port: str | None,
) -> None:
    cfg_file = tmp_path / "config.json"
    cfg_file.write_text(
        json.dumps({"queue": {"db_path": str(tmp_path / "opt_out.db")}}),
        encoding="utf-8",
    )
    monkeypatch.delenv("QUIK_CLIP_UI_PORT", raising=False)
    monkeypatch.delenv("DROPZONE_UI_PORT", raising=False)
    if env_port is not None:
        monkeypatch.setenv("QUIK_CLIP_UI_PORT", env_port)

    create_calls: list[Any] = []
    monkeypatch.setattr(ui_mod, "create_ui_server", lambda *a, **kw: create_calls.append((a, kw)))

    seen_dashboard_url: list[str | None] = []
    ran = threading.Event()

    def _fake_build_server(
        cfg: Config,
        queue: JobQueue | None = None,
        *,
        dashboard_url: str | None = None,
    ) -> Any:
        seen_dashboard_url.append(dashboard_url)

        class _DummyServer:
            def run(self, transport: str = "stdio", **_kwargs: Any) -> None:
                ran.set()

        return _DummyServer()

    monkeypatch.setattr(mcp_mod, "build_server", _fake_build_server)

    mcp_mod.main(["--config", str(cfg_file), "--transport", "stdio", *extra_args])
    assert ran.is_set()
    assert create_calls == []
    assert seen_dashboard_url == [None]


def test_mcp_sidecar_eaddrinuse_reuses_existing_dashboard(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    cfg_file = tmp_path / "config.json"
    cfg_file.write_text(
        json.dumps({"queue": {"db_path": str(tmp_path / "reuse.db")}}),
        encoding="utf-8",
    )

    shutdown_called = threading.Event()
    orig_shutdown = JobQueue.shutdown

    def _tracked_shutdown(self: JobQueue, wait: bool = True) -> None:
        shutdown_called.set()
        orig_shutdown(self, wait=wait)

    monkeypatch.setattr(JobQueue, "shutdown", _tracked_shutdown)
    monkeypatch.setattr(
        ui_mod,
        "create_ui_server",
        lambda *a, **kw: (_ for _ in ()).throw(OSError(errno.EADDRINUSE, "Address already in use")),
    )

    seen_dashboard_url: list[str | None] = []
    ran = threading.Event()

    def _fake_build_server(
        cfg: Config,
        queue: JobQueue | None = None,
        *,
        dashboard_url: str | None = None,
    ) -> Any:
        seen_dashboard_url.append(dashboard_url)

        class _DummyServer:
            def run(self, transport: str = "stdio", **_kwargs: Any) -> None:
                ran.set()

        return _DummyServer()

    monkeypatch.setattr(mcp_mod, "build_server", _fake_build_server)

    mcp_mod.main(["--config", str(cfg_file), "--transport", "stdio", "--ui-port", "19998"])
    captured = capsys.readouterr()
    assert ran.is_set()
    assert shutdown_called.is_set()
    assert captured.out == ""
    assert (
        "[mcp] Live Production Dashboard port 19998 already in use; "
        "assuming existing dashboard at http://127.0.0.1:19998/live"
    ) in captured.err
    assert seen_dashboard_url == ["http://127.0.0.1:19998/live"]


def _call_mcp_tool(server: Any, name: str, args: dict[str, Any]) -> dict[str, Any]:
    async def _run() -> Any:
        res = await server.call_tool(name, args)
        if hasattr(res, "structured_content") and res.structured_content is not None:
            return res.structured_content
        if isinstance(res, tuple) and len(res) == 2 and isinstance(res[1], dict):
            return res[1]
        return res

    return asyncio.run(_run())


def test_mcp_build_server_exposes_dashboard_url_when_set(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cfg = Config(queue=QueueConfig(db_path=str(tmp_path / "dash_url.db")), root_dir=tmp_path)
    monkeypatch.setattr(mcp_mod, "check_environment", _fake_health)

    q_with = JobQueue(cfg, processor=lambda _p: {"ok": True}, recover_orphans=False)
    q_without = JobQueue(cfg, processor=lambda _p: {"ok": True}, recover_orphans=False)
    try:
        url = "http://127.0.0.1:3000/live"
        srv_with = mcp_mod.build_server(cfg, queue=q_with, dashboard_url=url)
        health_with = _call_mcp_tool(srv_with, "check_health", {})
        assert health_with["ok"] is True
        assert health_with["dashboard_url"] == url

        sub_with = _call_mcp_tool(srv_with, "submit_clip_job", {"source": "https://example.com/vod"})
        assert sub_with["ok"] is True
        assert sub_with["dashboard_url"] == url

        srv_without = mcp_mod.build_server(cfg, queue=q_without)
        health_without = _call_mcp_tool(srv_without, "check_health", {})
        assert health_without["ok"] is True
        assert "dashboard_url" not in health_without

        sub_without = _call_mcp_tool(srv_without, "submit_clip_job", {"source": "https://example.com/vod"})
        assert sub_without["ok"] is True
        assert "dashboard_url" not in sub_without
    finally:
        q_with.shutdown(wait=True)
        q_without.shutdown(wait=True)
