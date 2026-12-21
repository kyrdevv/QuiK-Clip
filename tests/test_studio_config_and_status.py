"""Unit tests for studio_config, mcp_telemetry, and system_status (Wave 1)."""

from __future__ import annotations

import ctypes
import io
import json
import os
import sqlite3
import sys
import types
import urllib.error
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from dropzone_clipper import llm_hooks, mcp_telemetry, signals, studio_config, system_status
from dropzone_clipper.config import Config, LlmConfig, apply_overrides, load_config
from dropzone_clipper.queue import JobQueue


def _make_cfg(tmp_path: Path, overrides: dict[str, Any] | None = None) -> Config:
    base = Config(root_dir=tmp_path.resolve())
    return apply_overrides(base, overrides) if overrides else base


class _FakeHttpResponse:
    def __init__(self, body: bytes, status: int = 200) -> None:
        self._body = body
        self.status = status

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> _FakeHttpResponse:
        return self

    def __exit__(self, *args: object) -> None:
        return None


# ---------------------------------------------------------------------------
# 1. studio_config tests
# ---------------------------------------------------------------------------


def test_validate_and_save_config_partial_and_full_atomic_write(tmp_path: Path) -> None:
    cfg = _make_cfg(tmp_path)
    res = studio_config.validate_and_save_config(
        cfg,
        {
            "render": {"width": 720, "height": 1280, "fps": 60, "cq": 22, "sfx_preset": "punchy"},
            "captions": {"preset": "hormozi", "safe_zone": "tiktok"},
            "reframe": {"default_mode": "blur"},
            "censor": {"audio_mode": "bleep"},
            "llm": {"base_url": "http://127.0.0.1:11434", "model": "qwen2.5:7b"},
        },
        create_missing_dirs=True,
    )

    assert res["ok"] is True
    assert res["restart_required"] is False
    assert res["restart_fields"] == []
    saved_path = Path(res["saved_path"])
    assert saved_path == (tmp_path / "config.json").resolve()
    assert saved_path.is_file()
    raw_text = saved_path.read_text(encoding="utf-8")
    assert raw_text.endswith("\n")
    # Ensure atomic write left no stray .tmp files
    assert not list(tmp_path.glob("*.tmp"))

    reloaded = load_config(saved_path, root_dir=tmp_path)
    assert reloaded.render.width == 720
    assert reloaded.render.height == 1280
    assert reloaded.render.fps == 60
    assert reloaded.render.sfx_preset == "punchy"
    assert reloaded.captions.preset == "hormozi"
    assert reloaded.captions.safe_zone == "tiktok"
    assert reloaded.reframe.default_mode == "blur"
    assert reloaded.censor.audio_mode == "bleep"
    assert reloaded.llm.base_url == "http://127.0.0.1:11434"

    # create_missing_dirs=True created all 3 studio dirs and inspect_studio_paths reflects it
    for key in ("input_dir", "work_dir", "output_dir"):
        info = res["resolved_paths"][key]
        assert info["exists"] is True
        assert info["is_dir"] is True
        assert info["writable"] is True
        assert isinstance(info["free_gb"], float)
        assert info["file_count"] == 0

    # Round-tripping the full redacted config dict (with auth_enabled/api_key_count) succeeds
    full_res = studio_config.validate_and_save_config(res["new_config"], res["config"])
    assert full_res["ok"] is True
    assert full_res["restart_required"] is False


def test_validate_and_save_preserves_disk_api_keys_and_never_writes_env_keys(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cfg_file = tmp_path / "config.json"
    cfg_file.write_text(
        json.dumps(
            {
                "server": {
                    "port": 8000,
                    "api_keys": {
                        "disk-secret-key": {"user_id": "alice"},
                    },
                }
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv(
        "QUIK_CLIP_API_KEYS_JSON",
        json.dumps({"env-injected-key": {"user_id": "bob"}}),
    )

    loaded = load_config(cfg_file, root_dir=tmp_path)
    assert set(loaded.server.api_keys.keys()) == {"disk-secret-key", "env-injected-key"}

    redacted = studio_config.redact_config_dict(loaded)
    assert "api_keys" not in redacted["server"]
    assert redacted["server"]["auth_enabled"] is True
    assert redacted["server"]["api_key_count"] == 2

    res = studio_config.validate_and_save_config(
        loaded,
        {"server": {"port": 9090, "auth_enabled": False, "api_key_count": 0}},
        config_path=cfg_file,
    )
    assert res["restart_required"] is True
    assert res["restart_fields"] == ["server.port"]
    assert "api_keys" not in res["config"]["server"]
    assert res["config"]["server"]["auth_enabled"] is True
    assert res["config"]["server"]["api_key_count"] == 2

    on_disk = json.loads(cfg_file.read_text(encoding="utf-8"))
    assert on_disk["server"]["port"] == 9090
    assert on_disk["server"]["api_keys"] == {"disk-secret-key": {"user_id": "alice"}}
    assert "env-injected-key" not in on_disk["server"]["api_keys"]


def test_validate_and_save_rejects_api_keys_mutation(tmp_path: Path) -> None:
    cfg = _make_cfg(tmp_path)
    with pytest.raises(ValueError, match="server.api_keys cannot be modified via dashboard"):
        studio_config.validate_and_save_config(
            cfg,
            {"server": {"api_keys": {"bad": {"user_id": "mallory"}}}},
        )


@pytest.mark.parametrize(
    ("bad_updates", "match_text"),
    [
        ({"unknown_section": {}}, "Unknown config section"),
        ({"render": "not-a-dict"}, "must be an object"),
        ({"render": {"width": 1081}}, "even integer"),
        ({"render": {"width": 100}}, "between 240 and 4320"),
        ({"render": {"height": 5000}}, "between 240 and 4320"),
        ({"render": {"fps": 0.5}}, "between 1.0 and 240.0"),
        ({"render": {"fps": 300.0}}, "between 1.0 and 240.0"),
        ({"render": {"fps": float("nan")}}, "finite number"),
        ({"render": {"cq": 52}}, "between 0 and 51"),
        ({"render": {"audio_sample_rate": 16000}}, "audio_sample_rate"),
        ({"render": {"render_workers": 5}}, "between 1 and 4"),
        ({"render": {"sfx_preset": "explosive"}}, "sfx_preset"),
        ({"queue": {"max_workers": 3}}, "between 1 and 2"),
        ({"server": {"port": 70000}}, "between 1 and 65535"),
        ({"server": {"transport": "grpc"}}, "server.transport"),
        ({"captions": {"preset": "nonexistent"}}, "captions.preset"),
        ({"captions": {"safe_zone": "snapchat"}}, "captions.safe_zone"),
        ({"reframe": {"default_mode": "panoramic"}}, "reframe.default_mode"),
        ({"censor": {"audio_mode": "reverse"}}, "censor.audio_mode"),
        ({"paths": {"output_dir": "./out\x00evil"}}, "Null byte"),
        ({"llm": {"base_url": "file:///etc/passwd"}}, "llm.base_url"),
        ({"llm": {"base_url": "http://"}}, "llm.base_url"),
    ],
)
def test_validate_and_save_rejects_invalid_fields(
    tmp_path: Path,
    bad_updates: dict[str, Any],
    match_text: str,
) -> None:
    cfg = _make_cfg(tmp_path)
    with pytest.raises(ValueError, match=match_text):
        studio_config.validate_and_save_config(cfg, bad_updates)
    assert not (tmp_path / "config.json").exists()


def test_validate_and_save_tracks_all_restart_fields(tmp_path: Path) -> None:
    cfg = _make_cfg(tmp_path)
    res = studio_config.validate_and_save_config(
        cfg,
        {
            "queue": {"db_path": "./work/custom.db", "max_workers": 1},
            "server": {
                "transport": "streamable-http",
                "host": "0.0.0.0",
                "port": 8123,
                "path": "/custom-mcp",
                "stateless_http": True,
                "public_base_url": "https://clip.example.com",
            },
        },
    )
    assert res["restart_required"] is True
    assert set(res["restart_fields"]) == {
        "queue.db_path",
        "queue.max_workers",
        "server.transport",
        "server.host",
        "server.port",
        "server.path",
        "server.stateless_http",
        "server.public_base_url",
    }


# ---------------------------------------------------------------------------
# 2. mcp_telemetry tests
# ---------------------------------------------------------------------------


def test_mcp_telemetry_lifecycle_and_states(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cfg = _make_cfg(tmp_path)
    db_path = tmp_path / "work" / "dropzone_jobs.db"

    # Initialize JobQueue first to verify mcp_telemetry shares DB without altering jobs table
    q = JobQueue(cfg, processor=lambda payload: {"ok": True}, recover_orphans=False)
    try:
        cols_before = _get_table_columns(db_path, "jobs")

        # 1) Offline when nothing registered & HTTP unreachable
        snap_off = mcp_telemetry.get_mcp_presence_snapshot(cfg, db_path, probe_http=False)
        assert snap_off["state"] == "offline"
        assert snap_off["server_running"] is False
        assert snap_off["agent_connected"] is False
        assert snap_off["connected_agents"] == 0
        assert snap_off["stdio_command"] == "uvx quik-clip-mcp"
        assert "8000" in snap_off["http_command"]
        assert snap_off["mcp_url"] == "http://127.0.0.1:8000/mcp"
        assert snap_off["health_url"] == "http://127.0.0.1:8000/health"
        assert "uvx quik-clip-mcp" in snap_off["agent_prompt"]
        assert "submit_clip_job" in snap_off["agent_prompt"]
        assert "clip_vod_async" not in snap_off["agent_prompt"]

        # 2) Register alive HTTP server -> server_ready
        my_pid = os.getpid()
        mcp_telemetry.register_mcp_server(
            db_path,
            pid=my_pid,
            transport="streamable-http",
            host="0.0.0.0",
            port=8011,
            path="/mcp",
        )
        snap_ready = mcp_telemetry.get_mcp_presence_snapshot(cfg, db_path, probe_http=False)
        assert snap_ready["state"] == "server_ready"
        assert snap_ready["server_running"] is True
        assert snap_ready["agent_connected"] is False
        assert snap_ready["connected_agents"] == 0
        assert snap_ready["active_server_pids"] == [my_pid]
        assert snap_ready["mcp_url"] == "http://127.0.0.1:8011/mcp"
        assert snap_ready["health_url"] == "http://127.0.0.1:8011/health"
        assert snap_ready["http_command"] == "quik-clip mcp --transport streamable-http --port 8011"

        # 3) Record tool activity -> agent_connected
        mcp_telemetry.record_mcp_activity(
            db_path,
            pid=my_pid,
            tool_name="submit_clip_job",
            client_name="claude-desktop",
        )
        snap_conn = mcp_telemetry.get_mcp_presence_snapshot(cfg, db_path, probe_http=False)
        assert snap_conn["state"] == "agent_connected"
        assert snap_conn["agent_connected"] is True
        assert snap_conn["connected_agents"] == 1
        assert snap_conn["last_tool"] == "submit_clip_job"
        assert snap_conn["last_tool_at"] is not None
        assert snap_conn["tool_call_count"] == 1
        assert snap_conn["sessions"][0]["client_name"] == "claude-desktop"

        # 4) Active MCP job PID deduplicates with same PID and adds distinct PIDs
        snap_jobs = mcp_telemetry.get_mcp_presence_snapshot(
            cfg,
            db_path,
            active_job_mcp_pids=[my_pid, my_pid + 100],
            probe_http=False,
        )
        assert snap_jobs["state"] == "agent_connected"
        assert snap_jobs["connected_agents"] == 2

        # 5) Stale tool call outside active_window_sec drops back to server_ready
        old_ts = (datetime.now(UTC) - timedelta(hours=2)).isoformat()
        conn = sqlite3.connect(str(db_path))
        try:
            conn.execute("UPDATE mcp_sessions SET last_tool_at = ? WHERE pid = ?", (old_ts, my_pid))
            conn.commit()
        finally:
            conn.close()
        snap_expired = mcp_telemetry.get_mcp_presence_snapshot(
            cfg,
            db_path,
            probe_http=False,
            active_window_sec=60.0,
        )
        assert snap_expired["state"] == "server_ready"
        assert snap_expired["agent_connected"] is False

        # 6) Unregister cleans up row
        mcp_telemetry.unregister_mcp_server(db_path, pid=my_pid)
        snap_gone = mcp_telemetry.get_mcp_presence_snapshot(cfg, db_path, probe_http=False)
        assert snap_gone["state"] == "offline"

        # Verify jobs table schema was never touched
        assert _get_table_columns(db_path, "jobs") == cols_before
    finally:
        q.shutdown(wait=True)


def test_mcp_telemetry_stdio_and_dead_pid_pruning(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cfg = _make_cfg(tmp_path)
    db_path = tmp_path / "telemetry.db"
    alive_pid = 424242
    dead_pid = 999999

    monkeypatch.setattr(mcp_telemetry, "_is_pid_alive", lambda pid: pid == alive_pid)

    mcp_telemetry.register_mcp_server(db_path, pid=dead_pid, transport="streamable-http", port=8000)
    mcp_telemetry.register_mcp_server(db_path, pid=alive_pid, transport="stdio")

    snap = mcp_telemetry.get_mcp_presence_snapshot(cfg, db_path, probe_http=False)
    assert snap["state"] == "agent_connected"
    assert snap["agent_connected"] is True
    assert snap["connected_agents"] == 1
    assert snap["active_server_pids"] == [alive_pid]
    assert snap["transport"] == "stdio"

    # Confirm dead_pid was pruned from SQLite table
    conn = sqlite3.connect(str(db_path))
    try:
        remaining = [row[0] for row in conn.execute("SELECT pid FROM mcp_sessions").fetchall()]
    finally:
        conn.close()
    assert remaining == [alive_pid]


def test_probe_mcp_http_health_mock(monkeypatch: pytest.MonkeyPatch) -> None:
    seen_urls: list[str] = []

    def _fake_urlopen(req: Any, timeout: float = 0.6) -> _FakeHttpResponse:
        seen_urls.append(req.full_url)
        return _FakeHttpResponse(json.dumps({"ok": True, "service": "dropzone-clipper"}).encode("utf-8"))

    monkeypatch.setattr(mcp_telemetry.urllib.request, "urlopen", _fake_urlopen)
    res = mcp_telemetry.probe_mcp_http_health("0.0.0.0", 8055)
    assert seen_urls == ["http://127.0.0.1:8055/health"]
    assert res["reachable"] is True
    assert isinstance(res["latency_ms"], float)
    assert res["service"] == "dropzone-clipper"
    assert res["error"] == ""

    def _fail_urlopen(req: Any, timeout: float = 0.6) -> Any:
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr(mcp_telemetry.urllib.request, "urlopen", _fail_urlopen)
    res_err = mcp_telemetry.probe_mcp_http_health("127.0.0.1", 8055)
    assert res_err["reachable"] is False
    assert res_err["latency_ms"] is None
    assert "connection refused" in res_err["error"]


# ---------------------------------------------------------------------------
# 3. system_status tests
# ---------------------------------------------------------------------------


def _healthy_env(tmp_path: Path) -> dict[str, Any]:
    return {
        "ok": True,
        "version": "3.4.0",
        "install_mode": "repo",
        "fonts_dir": str(tmp_path / "fonts"),
        "twitch_downloader_cli": "/usr/local/bin/TwitchDownloaderCLI",
        "models": {
            "det": {"path": str(tmp_path / "yolo11n.pt"), "cached": True},
            "seg": {"path": str(tmp_path / "yolo11n-seg.pt"), "cached": True},
        },
        "torch": "2.6.0+cu124",
        "cuda": True,
        "gpu": "NVIDIA GeForce GTX 1660 SUPER",
        "ctranslate2_cuda_devices": 1,
        "hardware": {
            "platform": "linux",
            "best_encoder": "h264_nvenc",
            "available_encoders": ["h264_nvenc", "libx264"],
            "torch_device": "cuda",
            "whisper_device": "cuda",
        },
        "tools": {
            "ffmpeg": {"ok": True, "version": "ffmpeg version 7.1"},
            "yt_dlp": {"ok": True, "version": "2025.01.01"},
            "auto_editor": {"ok": True, "version": "26.0.0"},
            "hyperframes": {"ok": True, "version": "1.2.0"},
        },
    }


def _healthy_mcp() -> dict[str, Any]:
    return {
        "state": "agent_connected",
        "server_running": True,
        "agent_connected": True,
        "connected_agents": 1,
        "active_server_pids": [os.getpid()],
        "transport": "streamable-http",
        "http_reachable": True,
        "http_latency_ms": 1.2,
        "mcp_url": "http://127.0.0.1:8000/mcp",
        "health_url": "http://127.0.0.1:8000/health",
        "stdio_command": "uvx quik-clip-mcp",
        "http_command": "quik-clip mcp --transport streamable-http --port 8000",
        "agent_prompt": "Connect",
        "last_tool": "check_health",
        "last_tool_at": datetime.now(UTC).isoformat(),
        "tool_call_count": 1,
        "sessions": [],
    }


def test_probe_whisper_cuda_status_variants(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 1) Disabled
    cfg_disabled = _make_cfg(tmp_path, {"asr": {"enabled": False}})
    res_dis = system_status.probe_whisper_cuda_status(cfg_disabled)
    assert res_dis["status"] == "disabled"

    # Install fake ctranslate2 module
    fake_ct2 = types.SimpleNamespace(get_cuda_device_count=lambda: 1)
    monkeypatch.setitem(sys.modules, "ctranslate2", fake_ct2)
    monkeypatch.setattr(signals, "_preload_cuda_libs", lambda: [])
    monkeypatch.setattr(signals, "_WHISPER_CUDA_BROKEN", False)
    monkeypatch.setattr(signals, "resolve_effective_whisper_device", lambda dev, ct: ("cuda", "int8_float16"))
    monkeypatch.setattr(ctypes, "CDLL", lambda name, *a, **kw: object())

    cfg_ok = _make_cfg(tmp_path)
    res_ok = system_status.probe_whisper_cuda_status(cfg_ok)
    assert res_ok["status"] == "ok"
    assert res_ok["detail"]["libcublas_ok"] is True
    assert res_ok["detail"]["effective_device"] == "cuda"

    # Missing libcublas.so.12 on Linux -> degraded
    if sys.platform.startswith("linux"):
        def _missing_cdll(name: str, *a: Any, **kw: Any) -> Any:
            raise OSError("libcublas.so.12: cannot open shared object file")

        monkeypatch.setattr(ctypes, "CDLL", _missing_cdll)
        res_nocublas = system_status.probe_whisper_cuda_status(cfg_ok)
        assert res_nocublas["status"] == "degraded"
        assert res_nocublas["detail"]["libcublas_ok"] is False

    # Sticky CUDA broken fallback -> degraded
    monkeypatch.setattr(ctypes, "CDLL", lambda name, *a, **kw: object())
    monkeypatch.setattr(signals, "_WHISPER_CUDA_BROKEN", True)
    monkeypatch.setattr(signals, "resolve_effective_whisper_device", lambda dev, ct: ("cpu", "int8"))
    res_broken = system_status.probe_whisper_cuda_status(cfg_ok)
    assert res_broken["status"] == "degraded"
    assert res_broken["detail"]["cuda_broken"] is True


def test_probe_llm_endpoint_disabled_reachable_and_unreachable(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("QUIK_CLIP_LLM_BASE_URL", raising=False)
    monkeypatch.delenv("QUIK_CLIP_LLM_MODEL", raising=False)
    monkeypatch.delenv("QUIK_CLIP_LLM_API_KEY", raising=False)

    # Disabled
    cfg_none = _make_cfg(tmp_path)
    res_dis = system_status.probe_llm_endpoint(cfg_none)
    assert res_dis["status"] == "disabled"
    assert "Not configured" in res_dis["summary"]

    # Configured Ollama -> 200 on /api/tags
    cfg_ollama = _make_cfg(
        tmp_path,
        {"llm": {"enabled": True, "base_url": "http://127.0.0.1:11434", "model": "qwen2.5:7b"}},
    )
    called_urls: list[str] = []

    def _ok_tags(req: Any, timeout: float = 0.8) -> _FakeHttpResponse:
        called_urls.append(req.full_url)
        return _FakeHttpResponse(b'{"models":[]}', status=200)

    monkeypatch.setattr(system_status.urllib.request, "urlopen", _ok_tags)
    res_ok = system_status.probe_llm_endpoint(cfg_ollama)
    assert res_ok["status"] == "ok"
    assert called_urls == ["http://127.0.0.1:11434/api/tags"]

    # 401/403 on OpenAI /v1/models still counts as reachable (ok)
    cfg_openai = _make_cfg(
        tmp_path,
        {"llm": {"enabled": True, "base_url": "https://api.openai.com/v1", "model": "gpt-4o-mini"}},
    )

    def _auth_401(req: Any, timeout: float = 0.8) -> Any:
        raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {}, io.BytesIO(b""))

    monkeypatch.setattr(system_status.urllib.request, "urlopen", _auth_401)
    res_401 = system_status.probe_llm_endpoint(cfg_openai)
    assert res_401["status"] == "ok"
    assert res_401["detail"]["http_status"] == 401

    # Unreachable -> degraded with actionable hint
    def _refused(req: Any, timeout: float = 0.8) -> Any:
        raise urllib.error.URLError("Connection refused")

    monkeypatch.setattr(system_status.urllib.request, "urlopen", _refused)
    res_down = system_status.probe_llm_endpoint(cfg_ollama)
    assert res_down["status"] == "degraded"
    assert "http://127.0.0.1:11434" in res_down["hint"]


def test_probe_sqlite_queue_wal_counts_and_failure(tmp_path: Path) -> None:
    cfg = _make_cfg(tmp_path)
    db_path = cfg.resolve_path(cfg.queue.db_path)

    # Non-existent DB with writable parent -> ok
    res_init = system_status.probe_sqlite_queue(db_path)
    assert res_init["status"] == "ok"
    assert res_init["detail"]["exists"] is False

    # Create WAL DB with jobs via JobQueue
    q = JobQueue(cfg, processor=lambda payload: {"ok": True}, recover_orphans=False)
    try:
        now = datetime.now(UTC).isoformat()
        conn = sqlite3.connect(str(db_path))
        try:
            conn.execute(
                "INSERT INTO jobs (job_id, user_id, source, status, stage, progress, created_at, updated_at) "
                "VALUES ('j1', 'u1', 'https://example.com/1', 'running', 'rendering', 0.5, ?, ?)",
                (now, now),
            )
            conn.execute(
                "INSERT INTO jobs (job_id, user_id, source, status, stage, progress, created_at, updated_at) "
                "VALUES ('j2', 'u1', 'https://example.com/2', 'queued', 'queued', 0.0, ?, ?)",
                (now, now),
            )
            conn.execute(
                "INSERT INTO jobs (job_id, user_id, source, status, stage, progress, created_at, updated_at) "
                "VALUES ('j3', 'u1', 'https://example.com/3', 'completed', 'completed', 1.0, ?, ?)",
                (now, now),
            )
            conn.commit()
        finally:
            conn.close()

        res_wal = system_status.probe_sqlite_queue(db_path)
        assert res_wal["status"] == "ok"
        assert res_wal["detail"]["journal_mode"] == "wal"
        assert res_wal["detail"]["total_jobs"] == 3
        assert res_wal["detail"]["running_jobs"] == 1
        assert res_wal["detail"]["queued_jobs"] == 1
    finally:
        q.shutdown(wait=True)

    # Directory passed as db_path -> down
    dir_as_db = tmp_path / "not_a_file"
    dir_as_db.mkdir()
    res_bad = system_status.probe_sqlite_queue(dir_as_db)
    assert res_bad["status"] == "down"


def test_build_system_status_16_components_and_rollup(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("QUIK_CLIP_LLM_BASE_URL", raising=False)
    monkeypatch.delenv("QUIK_CLIP_LLM_MODEL", raising=False)
    monkeypatch.setattr(system_status.shutil, "which", lambda name: "/usr/bin/ffprobe" if name == "ffprobe" else None)
    monkeypatch.setattr(
        system_status,
        "probe_whisper_cuda_status",
        lambda cfg: {"status": "ok", "summary": "CUDA ready", "hint": "", "detail": {}},
    )

    cfg = _make_cfg(tmp_path)
    for sub in ("input", "work", "output"):
        (tmp_path / sub).mkdir(exist_ok=True)

    # 1) All healthy -> overall == "ok"
    payload_ok = system_status.build_system_status(
        cfg,
        sse_clients=2,
        env_health=_healthy_env(tmp_path),
        mcp_presence=_healthy_mcp(),
    )
    assert payload_ok["ok"] is True
    assert payload_ok["overall"] == "ok"
    assert payload_ok["version"] == "3.4.0"
    assert payload_ok["install_mode"] == "repo"
    assert payload_ok["mcp"]["state"] == "agent_connected"
    assert len(payload_ok["components"]) == 16
    ids = [c["id"] for c in payload_ok["components"]]
    assert tuple(ids) == system_status.SYSTEM_COMPONENT_IDS
    categories = {c["category"] for c in payload_ok["components"]}
    assert categories == {"services", "hardware", "tools", "storage"}
    for comp in payload_ok["components"]:
        assert {"id", "category", "label", "status", "summary", "hint", "detail"} <= set(comp.keys())
    storage_ok = {c["id"]: c for c in payload_ok["components"]}["storage_dirs"]
    assert "3/3 folders writable" in storage_ok["summary"]
    assert "config.json not yet created" in storage_ok["summary"]
    assert storage_ok["detail"]["config_exists"] is False
    assert storage_ok["detail"]["config_writable"] is True

    # When config.json exists and is writable, summary surfaces "config.json writable"
    (tmp_path / "config.json").write_text("{}\n", encoding="utf-8")
    payload_with_cfg = system_status.build_system_status(
        cfg,
        env_health=_healthy_env(tmp_path),
        mcp_presence=_healthy_mcp(),
    )
    storage_with_cfg = {c["id"]: c for c in payload_with_cfg["components"]}["storage_dirs"]
    assert "3/3 folders writable" in storage_with_cfg["summary"]
    assert "config.json writable" in storage_with_cfg["summary"]
    assert storage_with_cfg["detail"]["config_exists"] is True
    assert storage_with_cfg["detail"]["config_writable"] is True

    # 2) Non-critical degraded (e.g. yt_dlp missing) -> overall == "degraded"
    env_deg = _healthy_env(tmp_path)
    env_deg["tools"]["yt_dlp"] = {"ok": False, "version": ""}
    payload_deg = system_status.build_system_status(
        cfg,
        env_health=env_deg,
        mcp_presence=_healthy_mcp(),
    )
    assert payload_deg["overall"] == "degraded"
    by_id = {c["id"]: c for c in payload_deg["components"]}
    assert by_id["yt_dlp"]["status"] == "degraded"

    # 3) Critical ffmpeg missing -> overall == "down"
    env_down = _healthy_env(tmp_path)
    env_down["tools"]["ffmpeg"] = {"ok": False, "version": ""}
    payload_down = system_status.build_system_status(
        cfg,
        env_health=env_down,
        mcp_presence=_healthy_mcp(),
    )
    assert payload_down["overall"] == "down"
    assert {c["id"]: c for c in payload_down["components"]}["ffmpeg"]["status"] == "down"

    # 4) Critical ffprobe missing -> overall == "down"
    monkeypatch.setattr(system_status.shutil, "which", lambda name: None)
    payload_no_ffprobe = system_status.build_system_status(
        cfg,
        env_health=_healthy_env(tmp_path),
        mcp_presence=_healthy_mcp(),
    )
    assert payload_no_ffprobe["overall"] == "down"
    assert {c["id"]: c for c in payload_no_ffprobe["components"]}["ffprobe"]["status"] == "down"


def _get_table_columns(db_path: Path, table: str) -> list[str]:
    conn = sqlite3.connect(str(db_path))
    try:
        return [row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()]
    finally:
        conn.close()
