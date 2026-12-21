"""Cross-process SQLite MCP presence & tool-activity telemetry."""

from __future__ import annotations

import json
import sqlite3
import time
import urllib.error
import urllib.request
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .config import Config
from .queue import _is_pid_alive

_CREATE_MCP_SESSIONS_SQL = """
CREATE TABLE IF NOT EXISTS mcp_sessions (
    pid INTEGER PRIMARY KEY,
    transport TEXT,
    host TEXT,
    port INTEGER,
    path TEXT,
    client_name TEXT,
    started_at TEXT,
    last_seen_at TEXT,
    last_tool TEXT,
    last_tool_at TEXT,
    tool_call_count INTEGER DEFAULT 0
)
"""

_WILDCARD_HOSTS = {"", "0.0.0.0", "::", "[::]"}
_HTTP_TRANSPORTS = {"streamable-http", "sse"}


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _parse_iso_utc(raw: str | None) -> datetime | None:
    if not raw or not isinstance(raw, str):
        return None
    try:
        dt = datetime.fromisoformat(raw.strip())
    except ValueError:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _normalize_probe_host(host: str | None) -> str:
    cleaned = str(host or "").strip()
    if cleaned in _WILDCARD_HOSTS:
        return "127.0.0.1"
    return cleaned


def _format_url_host(host: str) -> str:
    if ":" in host and not (host.startswith("[") and host.endswith("]")):
        return f"[{host}]"
    return host


def _normalize_path(path: str | None) -> str:
    cleaned = str(path or "/mcp").strip() or "/mcp"
    return cleaned if cleaned.startswith("/") else f"/{cleaned}"


def _connect(db_path: Path | str) -> sqlite3.Connection:
    p = Path(db_path).expanduser().resolve()
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(p), timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=30000;")
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute(_CREATE_MCP_SESSIONS_SQL)
    return conn


def register_mcp_server(
    db_path: Path | str,
    *,
    pid: int,
    transport: str,
    host: str = "127.0.0.1",
    port: int = 8000,
    path: str = "/mcp",
) -> None:
    """Register or refresh an active MCP server process row in mcp_sessions."""
    now = _utc_now()
    conn = _connect(db_path)
    try:
        conn.execute(
            """
            INSERT INTO mcp_sessions (
                pid, transport, host, port, path, client_name,
                started_at, last_seen_at, last_tool, last_tool_at, tool_call_count
            )
            VALUES (?, ?, ?, ?, ?, '', ?, ?, NULL, NULL, 0)
            ON CONFLICT(pid) DO UPDATE SET
                transport = excluded.transport,
                host = excluded.host,
                port = excluded.port,
                path = excluded.path,
                last_seen_at = excluded.last_seen_at
            """,
            (
                int(pid),
                str(transport or "stdio"),
                str(host or "127.0.0.1"),
                int(port),
                _normalize_path(path),
                now,
                now,
            ),
        )
        conn.commit()
    finally:
        conn.close()


def record_mcp_activity(
    db_path: Path | str,
    *,
    pid: int,
    tool_name: str,
    client_name: str = "",
) -> None:
    """Record an MCP tool invocation for pid, incrementing tool_call_count."""
    now = _utc_now()
    clean_tool = str(tool_name or "").strip()
    clean_client = str(client_name or "").strip()
    conn = _connect(db_path)
    try:
        conn.execute(
            """
            INSERT INTO mcp_sessions (
                pid, transport, host, port, path, client_name,
                started_at, last_seen_at, last_tool, last_tool_at, tool_call_count
            )
            VALUES (?, 'stdio', '127.0.0.1', 8000, '/mcp', ?, ?, ?, ?, ?, 1)
            ON CONFLICT(pid) DO UPDATE SET
                last_seen_at = excluded.last_seen_at,
                last_tool = excluded.last_tool,
                last_tool_at = excluded.last_tool_at,
                tool_call_count = COALESCE(mcp_sessions.tool_call_count, 0) + 1,
                client_name = CASE
                    WHEN excluded.client_name != '' THEN excluded.client_name
                    ELSE COALESCE(mcp_sessions.client_name, '')
                END
            """,
            (int(pid), clean_client, now, now, clean_tool, now),
        )
        conn.commit()
    finally:
        conn.close()


def unregister_mcp_server(db_path: Path | str, *, pid: int) -> None:
    """Remove an MCP server process row on clean shutdown."""
    p = Path(db_path).expanduser().resolve()
    if not p.exists():
        return
    conn = _connect(p)
    try:
        conn.execute("DELETE FROM mcp_sessions WHERE pid = ?", (int(pid),))
        conn.commit()
    finally:
        conn.close()


def probe_mcp_http_health(
    host: str,
    port: int,
    *,
    timeout_sec: float = 0.6,
) -> dict[str, Any]:
    """Probe http://<host>:<port>/health without raising exceptions."""
    probe_host = _normalize_probe_host(host)
    url = f"http://{_format_url_host(probe_host)}:{int(port)}/health"
    req = urllib.request.Request(url, method="GET")
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=max(0.05, float(timeout_sec))) as resp:
            status = int(getattr(resp, "status", 200) or 200)
            body = resp.read().decode("utf-8", errors="replace")
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        if not (200 <= status < 300):
            return {
                "reachable": False,
                "latency_ms": None,
                "service": "",
                "error": f"HTTP {status}",
            }
        service = ""
        ok_flag = True
        if body.strip():
            try:
                parsed = json.loads(body)
                if isinstance(parsed, dict):
                    service = str(parsed.get("service") or "")
                    if "ok" in parsed:
                        ok_flag = bool(parsed["ok"])
            except json.JSONDecodeError:
                pass
        if not ok_flag:
            return {
                "reachable": False,
                "latency_ms": latency_ms,
                "service": service,
                "error": "Health endpoint reported ok=false",
            }
        return {
            "reachable": True,
            "latency_ms": latency_ms,
            "service": service,
            "error": "",
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "reachable": False,
            "latency_ms": None,
            "service": "",
            "error": str(exc),
        }


def get_mcp_presence_snapshot(
    cfg: Config,
    db_path: Path | str,
    *,
    active_job_mcp_pids: Sequence[int] = (),
    probe_http: bool = True,
    active_window_sec: float = 900.0,
) -> dict[str, Any]:
    """Return cross-process MCP presence snapshot with dead-PID pruning and optional HTTP health probe."""
    now_dt = datetime.now(UTC)
    alive_sessions: list[dict[str, Any]] = []

    p = Path(db_path).expanduser().resolve()
    if p.exists():
        try:
            conn = _connect(p)
            try:
                rows = conn.execute(
                    """
                    SELECT pid, transport, host, port, path, client_name,
                           started_at, last_seen_at, last_tool, last_tool_at, tool_call_count
                    FROM mcp_sessions
                    ORDER BY last_seen_at DESC, pid ASC
                    """
                ).fetchall()
                dead_pids: list[int] = []
                for row in rows:
                    rpid = int(row["pid"])
                    if not _is_pid_alive(rpid):
                        dead_pids.append(rpid)
                        continue
                    alive_sessions.append({
                        "pid": rpid,
                        "transport": str(row["transport"] or "stdio"),
                        "host": str(row["host"] or "127.0.0.1"),
                        "port": int(row["port"] or cfg.server.port),
                        "path": _normalize_path(row["path"]),
                        "client_name": str(row["client_name"] or ""),
                        "started_at": row["started_at"],
                        "last_seen_at": row["last_seen_at"],
                        "last_tool": row["last_tool"],
                        "last_tool_at": row["last_tool_at"],
                        "tool_call_count": int(row["tool_call_count"] or 0),
                    })
                if dead_pids:
                    placeholders = ",".join("?" for _ in dead_pids)
                    conn.execute(
                        f"DELETE FROM mcp_sessions WHERE pid IN ({placeholders})",
                        dead_pids,
                    )
                    conn.commit()
            finally:
                conn.close()
        except sqlite3.Error:
            alive_sessions = []

    http_session = next(
        (s for s in alive_sessions if s["transport"] in _HTTP_TRANSPORTS),
        None,
    )
    target_host = http_session["host"] if http_session else cfg.server.host
    target_port = int(http_session["port"] if http_session else cfg.server.port)
    target_path = _normalize_path(http_session["path"] if http_session else cfg.server.path)

    probe_host = _normalize_probe_host(target_host)
    url_host = _format_url_host(probe_host)
    pub_base = str(cfg.server.public_base_url or "").strip().rstrip("/")
    mcp_url = f"{pub_base}{target_path}" if pub_base else f"http://{url_host}:{target_port}{target_path}"
    health_url = f"http://{url_host}:{target_port}/health"

    if probe_http:
        health = probe_mcp_http_health(target_host, target_port)
        http_reachable = bool(health["reachable"])
        http_latency_ms = health["latency_ms"]
    else:
        http_reachable = False
        http_latency_ms = None

    agent_active_pids: set[int] = set()
    for sess in alive_sessions:
        if sess["transport"] == "stdio":
            agent_active_pids.add(int(sess["pid"]))
            continue
        if int(sess["tool_call_count"]) > 0:
            tool_dt = _parse_iso_utc(sess.get("last_tool_at"))
            if tool_dt is not None and (now_dt - tool_dt).total_seconds() <= float(active_window_sec):
                agent_active_pids.add(int(sess["pid"]))

    for raw_pid in active_job_mcp_pids:
        try:
            pid_int = int(raw_pid)
        except (TypeError, ValueError):
            continue
        if pid_int > 0:
            agent_active_pids.add(pid_int)

    connected_agents = len(agent_active_pids)
    agent_connected = connected_agents > 0
    active_server_pids = sorted({int(s["pid"]) for s in alive_sessions})
    has_alive_server = bool(alive_sessions)
    server_running = bool(http_reachable or has_alive_server or agent_connected)

    if agent_connected:
        state = "agent_connected"
    elif http_reachable or has_alive_server:
        state = "server_ready"
    else:
        state = "offline"

    if alive_sessions:
        transport = str(alive_sessions[0]["transport"])
    elif http_reachable:
        transport = cfg.server.transport if cfg.server.transport in _HTTP_TRANSPORTS else "streamable-http"
    else:
        transport = str(cfg.server.transport)

    total_tool_calls = sum(int(s["tool_call_count"]) for s in alive_sessions)
    last_tool: str | None = None
    last_tool_at: str | None = None
    best_tool_dt: datetime | None = None
    for sess in alive_sessions:
        t_at = sess.get("last_tool_at")
        t_name = sess.get("last_tool")
        if not t_at or not t_name:
            continue
        parsed_dt = _parse_iso_utc(t_at)
        if parsed_dt is not None and (best_tool_dt is None or parsed_dt > best_tool_dt):
            best_tool_dt = parsed_dt
            last_tool = str(t_name)
            last_tool_at = str(t_at)

    stdio_command = "uvx quik-clip-mcp"
    http_command = f"quik-clip mcp --transport streamable-http --port {target_port}"
    agent_prompt = (
        f"Connect to my QuiK-Clip MCP server at {mcp_url} "
        f"(or run `{stdio_command}` via stdio), verify readiness with `check_health`, "
        f"and use `submit_clip_job` to clip the VOD links I share."
    )

    return {
        "state": state,
        "server_running": server_running,
        "agent_connected": agent_connected,
        "connected_agents": connected_agents,
        "active_server_pids": active_server_pids,
        "transport": transport,
        "http_reachable": http_reachable,
        "http_latency_ms": http_latency_ms,
        "mcp_url": mcp_url,
        "health_url": health_url,
        "stdio_command": stdio_command,
        "http_command": http_command,
        "agent_prompt": agent_prompt,
        "last_tool": last_tool,
        "last_tool_at": last_tool_at,
        "tool_call_count": total_tool_calls,
        "sessions": alive_sessions,
    }
