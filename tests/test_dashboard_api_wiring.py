"""End-to-end API wiring & MCP telemetry tests for Wave 2 localhost dashboard."""

from __future__ import annotations

import asyncio
import http.client
import json
import os
import socket
import sqlite3
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest

import dropzone_clipper.mcp_server as mcp_mod
import dropzone_clipper.mcp_telemetry as mcp_telemetry
import dropzone_clipper.ui_server as ui_mod
from dropzone_clipper.config import Config, PathsConfig, QueueConfig, ServerConfig, load_config
from dropzone_clipper.queue import JobQueue
from dropzone_clipper.system_status import SYSTEM_COMPONENT_IDS


def _fake_env_health(_cfg: Config) -> dict[str, Any]:
    return {
        "ok": True,
        "version": "3.2.0-test",
        "install_mode": "repo",
        "cuda": True,
        "gpu": "NVIDIA GeForce GTX 1660 SUPER",
        "torch": "2.6.0+cu124",
        "hardware": {
            "torch_device": "cuda",
            "best_encoder": "h264_nvenc",
            "available_encoders": ["h264_nvenc", "libx264"],
        },
        "tools": {
            "ffmpeg": {"ok": True, "version": "ffmpeg version 7.1"},
            "yt_dlp": {"ok": True, "version": "2025.03.01"},
            "auto_editor": {"ok": True, "version": "26.0.0"},
            "hyperframes": {"ok": False, "version": ""},
        },
        "models": {
            "det": {"cached": True},
            "seg": {"cached": True},
        },
        "fonts_dir": "/usr/share/fonts",
    }


def _http_request(
    port: int,
    method: str,
    path: str,
    *,
    body: bytes | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, Any]]:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        conn.request(method, path, body=body, headers=headers or {})
        resp = conn.getresponse()
        raw = resp.read().decode("utf-8")
        return resp.status, json.loads(raw) if raw.strip() else {}
    finally:
        conn.close()


@contextmanager
def _running_studio(
    cfg: Config,
    monkeypatch: pytest.MonkeyPatch,
    *,
    config_path: Path | None = None,
    queue: JobQueue | None = None,
    env_health_fn: Any = _fake_env_health,
) -> Iterator[tuple[str, int, ui_mod.StudioHTTPServer]]:
    monkeypatch.setattr(ui_mod, "check_environment", env_health_fn)
    monkeypatch.setattr(
        mcp_telemetry,
        "probe_mcp_http_health",
        lambda host, port, **kw: {
            "reachable": False,
            "latency_ms": None,
            "service": "",
            "error": "Connection refused",
        },
    )
    server = ui_mod.create_ui_server(
        cfg,
        host="127.0.0.1",
        port=0,
        queue=queue,
        config_path=config_path,
    )
    port = int(server.server_address[1])
    thread = threading.Thread(
        target=server.serve_forever,
        kwargs={"poll_interval": 0.1},
        daemon=True,
    )
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}", port, server
    finally:
        ui_mod.shutdown_ui_server(server)
        thread.join(timeout=3.0)


def _call_tool_sync(server: Any, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    async def _run() -> dict[str, Any]:
        result = await server.call_tool(name, arguments)
        if hasattr(result, "structured_content") and isinstance(result.structured_content, dict):
            return result.structured_content
        if hasattr(result, "content") and result.content and hasattr(result.content[0], "text"):
            return json.loads(result.content[0].text)
        if isinstance(result, tuple) and len(result) == 2 and isinstance(result[1], dict):
            return result[1]
        if isinstance(result, dict):
            return result
        if isinstance(result, list) and result and hasattr(result[0], "text"):
            return json.loads(result[0].text)
        raise AssertionError(f"Unexpected tool result shape: {result!r}")

    return asyncio.run(_run())


def test_get_and_post_api_config_security_persistence_and_live_reload(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cfg_file = tmp_path / "studio_config.json"
    cfg_file.write_text(
        json.dumps(
            {
                "server": {
                    "port": 8123,
                    "api_keys": {"disk-secret-tok": {"user_id": "alice"}},
                },
                "paths": {
                    "input_dir": str(tmp_path / "in"),
                    "work_dir": str(tmp_path / "work"),
                    "output_dir": str(tmp_path / "out"),
                },
                "queue": {"db_path": str(tmp_path / "jobs.db")},
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv(
        "QUIK_CLIP_API_KEYS_JSON",
        json.dumps({"env-secret-tok": {"user_id": "bob"}}),
    )
    cfg = load_config(cfg_file, root_dir=tmp_path)

    with _running_studio(cfg, monkeypatch, config_path=cfg_file) as (base, port, server):
        # 1) GET /api/config returns redacted config + path inspection
        status, data = _http_request(port, "GET", "/api/config")
        assert status == 200
        assert data["ok"] is True
        assert data["config_path"] == str(cfg_file.resolve())
        assert data["config_exists"] is True
        assert data["config_writable"] is True
        assert "api_keys" not in data["config"]["server"]
        assert data["config"]["server"]["auth_enabled"] is True
        assert data["config"]["server"]["api_key_count"] == 2
        assert "disk-secret-tok" not in json.dumps(data)
        assert "env-secret-tok" not in json.dumps(data)
        assert set(data["resolved_paths"].keys()) == {"input_dir", "work_dir", "output_dir"}

        # 2) POST /api/config CSRF & content-type guards
        st_415, err_415 = _http_request(
            port,
            "POST",
            "/api/config",
            body=b'{"config": {}}',
            headers={"Content-Type": "text/plain"},
        )
        assert st_415 == 415
        assert "application/json" in err_415["error"]

        st_403, err_403 = _http_request(
            port,
            "POST",
            "/api/config",
            body=b'{"config": {}}',
            headers={
                "Content-Type": "application/json",
                "Origin": "https://evil.example",
                "Host": f"127.0.0.1:{port}",
            },
        )
        assert st_403 == 403
        assert "Cross-origin" in err_403["error"]

        json_headers = {
            "Content-Type": "application/json",
            "Origin": f"http://127.0.0.1:{port}",
            "Host": f"127.0.0.1:{port}",
        }

        # 3) Missing/invalid config payload -> 400
        st_bad_body, err_bad_body = _http_request(
            port,
            "POST",
            "/api/config",
            body=json.dumps({"not_config": {}}).encode("utf-8"),
            headers=json_headers,
        )
        assert st_bad_body == 400
        assert err_bad_body["ok"] is False

        # 4) Invalid field validation -> 400
        st_bad_field, err_bad_field = _http_request(
            port,
            "POST",
            "/api/config",
            body=json.dumps({"config": {"render": {"width": 1081}}}).encode("utf-8"),
            headers=json_headers,
        )
        assert st_bad_field == 400
        assert err_bad_field["ok"] is False
        assert "even integer" in err_bad_field["error"]

        # 5) api_keys mutation rejected -> 400
        st_bad_keys, err_bad_keys = _http_request(
            port,
            "POST",
            "/api/config",
            body=json.dumps(
                {"config": {"server": {"api_keys": {"evil": {"user_id": "x"}}}}}
            ).encode("utf-8"),
            headers=json_headers,
        )
        assert st_bad_keys == 400
        assert err_bad_keys["ok"] is False
        assert "api_keys" in err_bad_keys["error"]

        # 6) Valid save (render/captions/reframe + create_missing_dirs) -> restart_required=False + live reload
        st_ok, saved = _http_request(
            port,
            "POST",
            "/api/config",
            body=json.dumps(
                {
                    "config": {
                        "render": {"fps": 60, "render_workers": 2, "sfx_preset": "punchy"},
                        "captions": {"preset": "hormozi", "safe_zone": "tiktok"},
                        "reframe": {"default_mode": "blur"},
                    },
                    "create_missing_dirs": True,
                }
            ).encode("utf-8"),
            headers=json_headers,
        )
        assert st_ok == 200
        assert saved["ok"] is True
        assert saved["saved_path"] == str(cfg_file.resolve())
        assert saved["restart_required"] is False
        assert saved["restart_fields"] == []
        assert "new_config" not in saved
        assert "api_keys" not in saved["config"]["server"]
        assert saved["resolved_paths"]["input_dir"]["exists"] is True
        assert saved["resolved_paths"]["work_dir"]["exists"] is True
        assert saved["resolved_paths"]["output_dir"]["exists"] is True

        # Live reload verified on both server.config and server.queue.config + /api/presets
        assert server.config.reframe.default_mode == "blur"
        assert server.queue.config.reframe.default_mode == "blur"
        assert server.config.captions.preset == "hormozi"
        assert server.queue.config.captions.preset == "hormozi"

        st_presets, presets = _http_request(port, "GET", "/api/presets")
        assert st_presets == 200
        assert presets["default_mode"] == "blur"
        assert presets["default_caption_preset"] == "hormozi"
        assert presets["default_safe_zone"] == "tiktok"
        assert presets["default_workers"] == 2
        assert presets["default_sfx_preset"] == "punchy"
        assert len(presets["modes"]) == 5
        assert len(presets["caption_presets"]) == 5

        # Disk preserves original disk api_keys and never writes env QUIK_CLIP_API_KEYS_JSON
        on_disk = json.loads(cfg_file.read_text(encoding="utf-8"))
        assert on_disk["server"]["api_keys"] == {"disk-secret-tok": {"user_id": "alice"}}
        assert "env-secret-tok" not in on_disk["server"]["api_keys"]

        # 7) Changing server.port sets restart_required=True and restart_fields=["server.port"]
        st_port, saved_port = _http_request(
            port,
            "POST",
            "/api/config",
            body=json.dumps({"config": {"server": {"port": 9444}}}).encode("utf-8"),
            headers=json_headers,
        )
        assert st_port == 200
        assert saved_port["ok"] is True
        assert saved_port["restart_required"] is True
        assert saved_port["restart_fields"] == ["server.port"]
        assert "api_keys" not in saved_port["config"]["server"]
        on_disk_after = json.loads(cfg_file.read_text(encoding="utf-8"))
        assert on_disk_after["server"]["port"] == 9444
        assert on_disk_after["server"]["api_keys"] == {"disk-secret-tok": {"user_id": "alice"}}


def test_ui_queue_processor_reads_live_updated_config(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    vid = tmp_path / "clip_src.mp4"
    vid.write_bytes(b"fake-video-bytes")
    cfg = Config(
        paths=PathsConfig(
            input_dir=str(tmp_path),
            work_dir=str(tmp_path / "work"),
            output_dir=str(tmp_path / "out"),
        ),
        queue=QueueConfig(db_path=str(tmp_path / "live_cfg.db")),
        root_dir=tmp_path,
    )

    observed: list[tuple[str, str]] = []
    done = threading.Event()

    def _fake_run_pipeline(*, config: Config, mode: str, **_kwargs: Any) -> dict[str, Any]:
        observed.append((config.captions.preset, mode))
        done.set()
        return {"ok": True, "clips": []}

    monkeypatch.setattr(ui_mod, "run_pipeline", _fake_run_pipeline)

    with _running_studio(cfg, monkeypatch, config_path=tmp_path / "config.json") as (_base, port, _srv):
        headers = {"Content-Type": "application/json"}
        st, _ = _http_request(
            port,
            "POST",
            "/api/config",
            body=json.dumps(
                {"config": {"captions": {"preset": "neon"}, "reframe": {"default_mode": "blur"}}}
            ).encode("utf-8"),
            headers=headers,
        )
        assert st == 200

        st_job, job_res = _http_request(
            port,
            "POST",
            "/api/jobs",
            body=json.dumps({"source": str(vid)}).encode("utf-8"),
            headers=headers,
        )
        assert st_job == 202
        assert job_res["ok"] is True
        assert done.wait(timeout=5.0)
        assert observed == [("neon", "blur")]


def test_api_status_and_refresh_cache_behavior(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    env_calls = 0

    def _counting_env(cfg: Config) -> dict[str, Any]:
        nonlocal env_calls
        env_calls += 1
        return _fake_env_health(cfg)

    cfg = Config(
        paths=PathsConfig(
            input_dir=str(tmp_path / "in"),
            work_dir=str(tmp_path / "work"),
            output_dir=str(tmp_path / "out"),
        ),
        queue=QueueConfig(db_path=str(tmp_path / "status.db")),
        root_dir=tmp_path,
    )

    with _running_studio(cfg, monkeypatch, env_health_fn=_counting_env) as (_base, port, _srv):
        st1, d1 = _http_request(port, "GET", "/api/status")
        assert st1 == 200
        assert d1["ok"] is True
        assert d1["overall"] in ("ok", "degraded", "down")
        assert isinstance(d1["mcp"], dict)
        assert len(d1["components"]) == 16
        assert tuple(c["id"] for c in d1["components"]) == SYSTEM_COMPONENT_IDS
        assert env_calls == 1

        # Second call within 15s reuses cached check_environment
        st2, d2 = _http_request(port, "GET", "/api/status")
        assert st2 == 200
        assert len(d2["components"]) == 16
        assert env_calls == 1

        # Explicit ?refresh=1 forces fresh check_environment
        st3, d3 = _http_request(port, "GET", "/api/status?refresh=1")
        assert st3 == 200
        assert len(d3["components"]) == 16
        assert env_calls == 2


def test_api_live_and_sse_mcp_presence_transitions_and_fingerprint(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cfg = Config(
        paths=PathsConfig(
            input_dir=str(tmp_path / "in"),
            work_dir=str(tmp_path / "work"),
            output_dir=str(tmp_path / "out"),
        ),
        queue=QueueConfig(db_path=str(tmp_path / "presence.db")),
        server=ServerConfig(transport="streamable-http", host="127.0.0.1", port=8899, path="/mcp"),
        root_dir=tmp_path,
    )

    with _running_studio(cfg, monkeypatch) as (base, port, server):
        # 1) Offline initially
        st0, snap0 = _http_request(port, "GET", "/api/live")
        assert st0 == 200
        assert snap0["health"] == {
            "ok": True,
            "gpu": "NVIDIA GeForce GTX 1660 SUPER",
            "nvenc": True,
            "ffmpeg": True,
        }
        assert snap0["mcp"]["state"] == "offline"
        assert snap0["mcp"]["server_running"] is False
        assert snap0["mcp"]["agent_connected"] is False
        assert snap0["summary"]["mcp_connected_count"] == 0
        fp0 = ui_mod._live_snapshot_fingerprint(snap0)

        # 2) HTTP MCP server registered (no tools called yet) -> server_ready
        mcp_telemetry.register_mcp_server(
            server.queue.db_path,
            pid=os.getpid(),
            transport="streamable-http",
            host="127.0.0.1",
            port=8899,
            path="/mcp",
        )
        st1, snap1 = _http_request(port, "GET", "/api/live")
        assert st1 == 200
        assert snap1["mcp"]["state"] == "server_ready"
        assert snap1["mcp"]["server_running"] is True
        assert snap1["mcp"]["agent_connected"] is False
        assert snap1["summary"]["mcp_connected_count"] == 0
        fp1 = ui_mod._live_snapshot_fingerprint(snap1)
        assert fp1 != fp0

        # 3) Tool activity recorded -> agent_connected + SSE /api/events?once=1 reflects it
        mcp_telemetry.record_mcp_activity(
            server.queue.db_path,
            pid=os.getpid(),
            tool_name="get_version",
        )
        with urllib.request.urlopen(f"{base}/api/events?once=1", timeout=5) as resp:
            assert resp.status == 200
            raw_sse = resp.read().decode("utf-8")
        data_line = [ln for ln in raw_sse.splitlines() if ln.startswith("data: ")][0]
        snap2 = json.loads(data_line[len("data: ") :])
        assert snap2["health"] == {
            "ok": True,
            "gpu": "NVIDIA GeForce GTX 1660 SUPER",
            "nvenc": True,
            "ffmpeg": True,
        }
        assert snap2["mcp"]["state"] == "agent_connected"
        assert snap2["mcp"]["agent_connected"] is True
        assert snap2["mcp"]["connected_agents"] == 1
        assert snap2["mcp"]["last_tool"] == "get_version"
        assert snap2["summary"]["mcp_connected_count"] == 1
        fp2 = ui_mod._live_snapshot_fingerprint(snap2)
        assert fp2 != fp1

        # Subsequent tool call updates last_tool_at -> SSE fingerprint changes again
        time.sleep(0.01)
        mcp_telemetry.record_mcp_activity(
            server.queue.db_path,
            pid=os.getpid(),
            tool_name="list_styles",
        )
        st3, snap3 = _http_request(port, "GET", "/api/live")
        assert st3 == 200
        assert snap3["mcp"]["last_tool"] == "list_styles"
        assert snap3["mcp"]["tool_call_count"] == 2
        fp3 = ui_mod._live_snapshot_fingerprint(snap3)
        assert fp3 != fp2
        assert server.get_sse_client_count() == 0


def test_api_recordings_includes_size_and_size_mb(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    in_dir = tmp_path / "recordings"
    in_dir.mkdir()
    sample = in_dir / "obs_capture.mp4"
    raw_bytes = b"0" * (2 * 1024 * 1024 + 512 * 1024)  # 2.5 MiB
    sample.write_bytes(raw_bytes)

    cfg = Config(
        paths=PathsConfig(
            input_dir=str(in_dir),
            work_dir=str(tmp_path / "work"),
            output_dir=str(tmp_path / "out"),
        ),
        queue=QueueConfig(db_path=str(tmp_path / "rec.db")),
        root_dir=tmp_path,
    )

    with _running_studio(cfg, monkeypatch) as (_base, port, _srv):
        st, data = _http_request(port, "GET", "/api/recordings")
        assert st == 200
        assert data["ok"] is True
        assert len(data["recordings"]) == 1
        rec = data["recordings"][0]
        assert rec["name"] == "obs_capture.mp4"
        assert rec["size"] == len(raw_bytes)
        assert rec["size_mb"] == 2.5


def test_mcp_server_tools_record_activity_and_main_lifecycle_registers_session(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db_path = tmp_path / "mcp_activity.db"
    cfg = Config(
        queue=QueueConfig(db_path=str(db_path)),
        paths=PathsConfig(output_dir=str(tmp_path / "out")),
        root_dir=tmp_path,
    )
    q = JobQueue(cfg, processor=lambda _p: {"ok": True})
    server = mcp_mod.build_server(cfg, queue=q)
    try:
        v_res = _call_tool_sync(server, "get_version", {})
        assert v_res["ok"] is True
        s_res = _call_tool_sync(server, "list_styles", {})
        assert s_res["ok"] is True

        conn = sqlite3.connect(str(db_path))
        try:
            row = conn.execute(
                "SELECT pid, last_tool, tool_call_count FROM mcp_sessions WHERE pid = ?",
                (os.getpid(),),
            ).fetchone()
        finally:
            conn.close()
        assert row is not None
        assert row[0] == os.getpid()
        assert row[1] == "list_styles"
        assert row[2] == 2
    finally:
        q.shutdown(wait=True)

    # Verify mcp_server.main registers mcp_sessions during run, passes config_path to sidecar, and unregisters on exit
    cfg_file = tmp_path / "custom_config.json"
    main_db = tmp_path / "mcp_main.db"
    cfg_file.write_text(
        json.dumps({"queue": {"db_path": str(main_db)}}),
        encoding="utf-8",
    )

    seen_ui_kwargs: list[dict[str, Any]] = []
    orig_create_ui = ui_mod.create_ui_server

    def _spy_create_ui(*args: Any, **kwargs: Any) -> ui_mod.StudioHTTPServer:
        seen_ui_kwargs.append(dict(kwargs))
        return orig_create_ui(*args, **kwargs)

    monkeypatch.setattr(ui_mod, "create_ui_server", _spy_create_ui)
    monkeypatch.setattr(ui_mod, "check_environment", _fake_env_health)

    saw_registered_row: list[tuple[Any, ...]] = []

    def _fake_build_server(
        c: Config,
        queue: JobQueue | None = None,
        *,
        dashboard_url: str | None = None,
    ) -> Any:
        assert queue is not None

        class _DummyServer:
            def run(self, transport: str = "stdio", **_kwargs: Any) -> None:
                conn = sqlite3.connect(str(queue.db_path))
                try:
                    row = conn.execute(
                        "SELECT pid, transport, port FROM mcp_sessions WHERE pid = ?",
                        (os.getpid(),),
                    ).fetchone()
                    if row is not None:
                        saw_registered_row.append(tuple(row))
                finally:
                    conn.close()

        return _DummyServer()

    monkeypatch.setattr(mcp_mod, "build_server", _fake_build_server)

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        free_port = int(s.getsockname()[1])

    mcp_mod.main(
        [
            "--config",
            str(cfg_file),
            "--transport",
            "stdio",
            "--ui-port",
            str(free_port),
        ]
    )
    assert saw_registered_row == [(os.getpid(), "stdio", 8000)]
    assert len(seen_ui_kwargs) == 1
    assert seen_ui_kwargs[0]["config_path"] == str(cfg_file)

    # Unregistered in finally
    conn = sqlite3.connect(str(main_db))
    try:
        remaining = conn.execute(
            "SELECT COUNT(*) FROM mcp_sessions WHERE pid = ?",
            (os.getpid(),),
        ).fetchone()[0]
    finally:
        conn.close()
    assert remaining == 0


def test_cmd_ui_forwards_config_path_to_serve_ui(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import argparse

    import dropzone_clipper as cli_mod

    cfg_file = tmp_path / "cli_ui.json"
    cfg_file.write_text(json.dumps({"render": {"fps": 30}}), encoding="utf-8")

    captured: list[dict[str, Any]] = []
    monkeypatch.setattr(
        ui_mod,
        "serve_ui",
        lambda cfg, **kwargs: captured.append({"cfg": cfg, **kwargs}),
    )

    args = argparse.Namespace(config=str(cfg_file), host="127.0.0.1", port=8765, open=False)
    cli_mod.cmd_ui(args)
    assert len(captured) == 1
    assert captured[0]["config_path"] == str(cfg_file)
    assert captured[0]["host"] == "127.0.0.1"
    assert captured[0]["port"] == 8765
