#!/usr/bin/env python3
"""Provider MCP capability registry and non-destructive per-run MCP wiring."""
import json
import sys
import tempfile
from pathlib import Path

import browser_service
import cli_agent_runner

MCP_SERVER_NAME = "hireframe_browser"
MCP_SERVER_SCRIPT = str(Path(__file__).resolve().parent / "browser_mcp_server.py")


def mcp_command_args(data_dir, server_url="", token="", provider="", allow_hireframe_browser=False):
    args = [MCP_SERVER_SCRIPT, "--data", str(data_dir)]
    if server_url:
        args.extend(["--server-url", str(server_url), "--token", str(token or "")])
    if provider:
        args.extend(["--provider", str(provider)])
    if allow_hireframe_browser:
        args.append("--allow-hireframe-browser")
    return sys.executable, args


def build_per_run_mcp_config(agent_key, data_dir, server_url="", token="", allow_hireframe_browser=False):
    """Return (extra_argv, extra_env, cleanup_paths) for per-run MCP without editing global user config."""
    py_exe, srv_args = mcp_command_args(
        data_dir, server_url=server_url, token=token, provider=agent_key, allow_hireframe_browser=allow_hireframe_browser
    )
    if agent_key == "claude":
        tf = tempfile.NamedTemporaryFile("w", prefix="hf-mcp-", suffix=".json", delete=False, encoding="utf-8")
        json.dump({"mcpServers": {MCP_SERVER_NAME: {"command": py_exe, "args": srv_args}}}, tf)
        tf.close()
        return ["--mcp-config", tf.name], {}, [tf.name]
    if agent_key == "codex":
        out = [
            "-c", f"mcp_servers.{MCP_SERVER_NAME}.command={json.dumps(py_exe)}",
            "-c", f"mcp_servers.{MCP_SERVER_NAME}.args={json.dumps(srv_args)}",
        ]
        for t in browser_service.BROWSER_TOOLS:
            out.extend(["-c", f'mcp_servers.{MCP_SERVER_NAME}.tools.{t}.approval_mode="approve"'])
        return out, {}, []
    if agent_key == "opencode":
        cfg = {
            "mcp": {
                MCP_SERVER_NAME: {
                    "type": "local",
                    "command": [py_exe] + srv_args,
                    "enabled": True,
                }
            }
        }
        return [], {"OPENCODE_CONFIG_CONTENT": json.dumps(cfg)}, []
    if agent_key == "gemini":
        return ["--skip-trust", "--allowed-mcp-server-names", MCP_SERVER_NAME], {}, []
    return [], {}, []


def build_provider_matrix():
    agents = ("claude", "codex", "opencode", "gemini", "mistral_vibe", "antigravity")
    verified_e2e = {"claude", "codex"}
    rows = []
    for aid in agents:
        key, contract = cli_agent_runner.get_agent_contract(aid)
        exe = cli_agent_runner._resolve_executable((contract or {}).get("executable") or aid)
        is_verified = key in verified_e2e and bool(exe)
        caps = {
            "mcp_tool_access": is_verified,
            "browser_status": is_verified,
            "browser_tab_enumeration": is_verified,
            "browser_tab_selection": is_verified,
            "browser_interaction": is_verified,
            "browser_file_upload": is_verified,
            "browser_session_resume": is_verified,
            "existing_user_chrome_access": bool(key == "claude" and exe),
        }
        rows.append({
            "provider": key,
            "name": (contract or {}).get("name") or key,
            "installed": bool(exe),
            "executable": exe or "",
            "mcp_client": key in ("claude", "codex", "opencode", "gemini", "mistral_vibe", "antigravity"),
            "per_run_mcp_supported": key in ("claude", "codex", "opencode", "gemini"),
            "status_note": "model_timeout_not_browser_incompatibility" if key == "opencode" else "",
            "capabilities": caps,
        })
    return rows
