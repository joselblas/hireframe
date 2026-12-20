#!/usr/bin/env python3
"""Isolated CLI agent execution adapter for Hireframe. Standard library only, Python 3.8+.

Security model and honest limitations:
- Uses argument arrays (shell=False), never shell command strings.
- Uses a strict environment allowlist (SAFE_ENV_KEYS) so Hireframe-managed
  API keys and credentials are never inherited by agent subprocesses.
- Runs inside a disposable empty temporary working directory (never LIVE, DEV,
  or the Hireframe repository), cleaned up on exit.
- IMPORTANT: A temporary working directory is NOT an OS security sandbox. It does
  not prevent absolute-path access if a CLI has file/shell tools enabled.
  Therefore, this runner fails closed for any agent that cannot enforce
  tool-disabled, non-interactive text-only execution via CLI flags.
"""
import json
import math
import os
import shutil
import signal
import subprocess
import tempfile
import threading
import time
from pathlib import Path

ALLOWED_MODES = ("text_only",)
DEFAULT_TIMEOUT_SEC = 120
MAX_TIMEOUT_SEC = 600
MAX_OUTPUT_BYTES = 256 * 1024  # 256 KiB per stream
MAX_OUTPUT_BYTES_LIMIT = 1024 * 1024  # 1 MiB hard upper bound
MAX_PROMPT_BYTES = 256 * 1024  # 256 KiB hard upper bound

SAFE_ENV_KEYS = (
    "PATH",
    "HOME",
    "USER",
    "LOGNAME",
    "LANG",
    "LC_ALL",
    "LC_CTYPE",
    "TERM",
    "TMPDIR",
    "XDG_CONFIG_HOME",
    "XDG_CACHE_HOME",
    "XDG_DATA_HOME",
)

AGENT_ALIASES = {
    "gemini_cli": "gemini",
    "vibe": "mistral_vibe",
    "agy": "antigravity",
}

AGENT_CONTRACTS = {
    "claude": {
        "name": "Claude Code",
        "executable": "claude",
        "supported": True,
        "modes": ("text_only",),
        "restrictions_enforceable": True,
        "prompt_via": "stdin",
        "supports_model": True,
        "supports_streaming": True,
        "version_assumption": "Claude Code CLI >= 2.1.x (--print, --no-session-persistence, --tools \"\", --strict-mcp-config, --disable-slash-commands, --permission-mode dontAsk, --setting-sources \"\", --no-chrome)",
        "unsupported_reason": "",
    },
    "codex": {
        "name": "Codex CLI",
        "executable": "codex",
        "supported": True,
        "modes": ("text_only",),
        "restrictions_enforceable": True,
        "prompt_via": "stdin",
        "supports_model": True,
        "supports_streaming": True,
        "version_assumption": "Codex CLI >= 0.177.x (exec --sandbox read-only --ephemeral --skip-git-repo-check --ignore-user-config --ignore-rules --json -)",
        "unsupported_reason": "",
    },
    "gemini": {
        "name": "Gemini CLI",
        "executable": "gemini",
        "supported": True,
        "modes": ("text_only",),
        "restrictions_enforceable": True,
        "prompt_via": "stdin",
        "supports_model": True,
        "supports_streaming": True,
        "version_assumption": "Gemini CLI >= 0.72.x (-p '' --approval-mode plan --sandbox --output-format json)",
        "unsupported_reason": "",
    },
    "antigravity": {
        "name": "Antigravity CLI",
        "executable": "agy",
        "supported": True,
        "modes": ("text_only",),
        "restrictions_enforceable": True,
        "prompt_via": "arg",
        "supports_model": True,
        "supports_streaming": True,
        "version_assumption": "Antigravity CLI >= 1.5.x (--mode plan --sandbox --output-format json -p <prompt>)",
        "unsupported_reason": "",
    },
    "mistral_vibe": {
        "name": "Mistral Vibe CLI",
        "executable": "vibe",
        "supported": False,
        "modes": (),
        "restrictions_enforceable": False,
        "prompt_via": "stdin",
        "supports_model": False,
        "supports_streaming": False,
        "version_assumption": "Not installed / unverified",
        "unsupported_reason": "Mistral Vibe CLI is not installed and has no verified tool-disabled non-interactive contract on this machine.",
    },
    "aider": {
        "name": "Aider",
        "executable": "aider",
        "supported": False,
        "modes": (),
        "restrictions_enforceable": False,
        "prompt_via": "stdin",
        "supports_model": False,
        "supports_streaming": False,
        "version_assumption": "Aider 0.86.x",
        "unsupported_reason": "Aider is a file-editing agent without an enforceable tool-disabled non-interactive mode.",
    },
    "opencode": {
        "name": "OpenCode",
        "executable": "opencode",
        "supported": False,
        "modes": (),
        "restrictions_enforceable": False,
        "prompt_via": "stdin",
        "supports_model": False,
        "supports_streaming": False,
        "version_assumption": "Not installed / unverified",
        "unsupported_reason": "OpenCode is not installed and has no verified tool-disabled non-interactive contract.",
    },
    "goose": {
        "name": "Goose",
        "executable": "goose",
        "supported": False,
        "modes": (),
        "restrictions_enforceable": False,
        "prompt_via": "stdin",
        "supports_model": False,
        "supports_streaming": False,
        "version_assumption": "Not installed / unverified",
        "unsupported_reason": "Goose is not installed and has no verified tool-disabled non-interactive contract.",
    },
}


def get_agent_contract(agent_id):
    key = AGENT_ALIASES.get(str(agent_id or "").strip().lower(), str(agent_id or "").strip().lower())
    c = AGENT_CONTRACTS.get(key)
    return key, (dict(c) if c else None)


def _augmented_path(path_val=""):
    """Append standard Unix user/Homebrew bin directories if missing and existing."""
    parts = [p for p in str(path_val or "").split(os.pathsep) if p]
    # Tools installed by Hireframe itself (provider_setup) live here, never on the system path.
    tools = os.environ.get("HIREFRAME_TOOLS_DIR") or os.path.join(os.path.expanduser("~"), ".hireframe", "tools")
    if os.name == "nt":
        for d in (tools,):
            if d not in parts and os.path.isdir(d):
                parts.append(d)
        return os.pathsep.join(parts)
    seen = set(parts)
    home = os.environ.get("HOME", "")
    candidates = [
        "/opt/homebrew/bin",
        "/opt/homebrew/sbin",
        "/usr/local/bin",
        os.path.join(tools, "bin"),
    ]
    if home:
        candidates.extend([
            os.path.join(home, ".local", "bin"),
            os.path.join(home, ".npm-global", "bin"),
            os.path.join(home, ".cargo", "bin"),
        ])
    for d in candidates:
        if d not in seen and os.path.isdir(d):
            parts.append(d)
            seen.add(d)
    return os.pathsep.join(parts)


def sanitized_env():
    """Return a minimal environment dict containing only SAFE_ENV_KEYS."""
    env = {k: os.environ[k] for k in SAFE_ENV_KEYS if k in os.environ}
    if os.name != "nt":
        env["PATH"] = _augmented_path(env.get("PATH", ""))
    return env


def _resolve_executable(exe):
    if not exe or not isinstance(exe, str):
        return None
    p = Path(exe)
    if p.is_absolute() or os.sep in exe:
        return str(p) if (p.is_file() and os.access(str(p), os.X_OK)) else None
    return shutil.which(exe, path=_augmented_path(os.environ.get("PATH", "")))


def _build_argv(agent_key, exe_path, mode, model=None, streaming=False, prompt=""):
    m = str(model or "").strip()
    if agent_key == "claude" and mode == "text_only":
        argv = [
            exe_path,
            "--print",
            "--no-session-persistence",
            "--tools",
            "",
            "--strict-mcp-config",
            "--disable-slash-commands",
            "--permission-mode",
            "dontAsk",
            "--setting-sources",
            "",
            "--no-chrome",
            "--output-format",
            "stream-json" if streaming else "json",
        ]
        if streaming:
            argv.append("--verbose")
        if m:
            argv.extend(["--model", m])
        return argv
    if agent_key == "codex" and mode == "text_only":
        argv = [
            exe_path,
            "exec",
            "--sandbox",
            "read-only",
            "--ephemeral",
            "--skip-git-repo-check",
            "--ignore-user-config",
            "--ignore-rules",
            "--color",
            "never",
            "--json",
        ]
        if m:
            argv.extend(["-m", m])
        argv.append("-")
        return argv
    if agent_key == "gemini" and mode == "text_only":
        argv = [
            exe_path,
            "--skip-trust",
            "-p",
            "",
            "--approval-mode",
            "plan",
            "--sandbox",
            "--output-format",
            "stream-json" if streaming else "json",
        ]
        if m:
            argv.extend(["-m", m])
        return argv
    if agent_key == "antigravity" and mode == "text_only":
        argv = [
            exe_path,
            "--mode",
            "plan",
            "--sandbox",
            "--output-format",
            "stream-json" if streaming else "json",
        ]
        if m:
            argv.extend(["--model", m])
        argv.extend(["-p", prompt])
        return argv
    raise ValueError("Unsupported agent/mode combination: %s/%s" % (agent_key, mode))


def _empty_usage():
    return {
        "input_tokens": None,
        "output_tokens": None,
        "cached_tokens": None,
        "usage_source": "unavailable",
        "reported_cost_usd": None,
    }


def _parse_cli_output(agent_key, stdout_txt):
    """Extract clean text and provider-reported usage from CLI JSON/JSONL output, falling back to plain text."""
    raw = (stdout_txt or "").strip()
    usage = _empty_usage()
    if not raw:
        return "", usage

    # Try single JSON object first (claude --output-format json, gemini/agy --output-format json)
    if raw.startswith("{"):
        try:
            obj = json.loads(raw)
            if isinstance(obj, dict):
                txt = obj.get("result") or obj.get("response") or obj.get("text") or obj.get("content") or ""
                if isinstance(txt, list):
                    txt = "".join(str(p.get("text", "")) if isinstance(p, dict) else str(p) for p in txt)
                u = obj.get("usage") or {}
                if isinstance(u, dict) and u:
                    usage["input_tokens"] = u.get("input_tokens") if u.get("input_tokens") is not None else u.get("prompt_tokens")
                    usage["output_tokens"] = u.get("output_tokens") if u.get("output_tokens") is not None else u.get("completion_tokens")
                    usage["cached_tokens"] = u.get("cache_read_input_tokens") if u.get("cache_read_input_tokens") is not None else u.get("cached_tokens")
                    if usage["input_tokens"] is not None or usage["output_tokens"] is not None:
                        usage["usage_source"] = "provider"
                if isinstance(obj.get("total_cost_usd"), (int, float)):
                    usage["reported_cost_usd"] = round(float(obj["total_cost_usd"]), 6)
                stats = obj.get("stats") or {}
                if isinstance(stats, dict) and "models" in stats and isinstance(stats["models"], dict):
                    in_tot, out_tot, cached_tot = 0, 0, 0
                    found_any = False
                    for mv in stats["models"].values():
                        tok = (mv or {}).get("tokens") or {}
                        if isinstance(tok, dict) and ("prompt" in tok or "candidates" in tok or "input" in tok):
                            in_tot += int(tok.get("prompt", tok.get("input", 0)) or 0)
                            out_tot += int(tok.get("candidates", tok.get("output", 0)) or 0)
                            cached_tot += int(tok.get("cached", 0) or 0)
                            found_any = True
                    if found_any:
                        usage["input_tokens"] = in_tot
                        usage["output_tokens"] = out_tot
                        usage["cached_tokens"] = cached_tot
                        usage["usage_source"] = "provider"
                if txt:
                    return str(txt).strip(), usage
        except ValueError:
            pass

    # Try JSONL stream (codex exec --json, claude/gemini/agy stream-json)
    msgs = []
    parsed_jsonl = False
    for line in raw.splitlines():
        ls = line.strip()
        if not ls.startswith("{"):
            continue
        try:
            ev = json.loads(ls)
        except ValueError:
            continue
        if not isinstance(ev, dict):
            continue
        parsed_jsonl = True
        etype = ev.get("type") or ""
        if etype == "item.completed":
            item = ev.get("item") or {}
            if item.get("type") in ("agent_message", "message") and item.get("text"):
                msgs.append(str(item["text"]))
        elif etype == "turn.completed":
            u = ev.get("usage") or {}
            if isinstance(u, dict) and u:
                usage["input_tokens"] = u.get("input_tokens")
                usage["output_tokens"] = u.get("output_tokens")
                usage["cached_tokens"] = u.get("cached_input_tokens")
                if usage["input_tokens"] is not None or usage["output_tokens"] is not None:
                    usage["usage_source"] = "provider"
        elif etype == "result":
            if ev.get("result") and not msgs:
                msgs.append(str(ev["result"]))
            u = ev.get("usage") or {}
            if isinstance(u, dict) and u:
                usage["input_tokens"] = u.get("input_tokens")
                usage["output_tokens"] = u.get("output_tokens")
                usage["cached_tokens"] = u.get("cache_read_input_tokens")
                if usage["input_tokens"] is not None or usage["output_tokens"] is not None:
                    usage["usage_source"] = "provider"
            if isinstance(ev.get("total_cost_usd"), (int, float)):
                usage["reported_cost_usd"] = round(float(ev["total_cost_usd"]), 6)
        elif etype == "assistant":
            msg = ev.get("message") or {}
            for block in (msg.get("content") or []):
                if isinstance(block, dict) and block.get("type") == "text" and block.get("text"):
                    msgs.append(str(block["text"]))
        elif etype in ("message", "content") and ev.get("role") == "assistant" and ev.get("content"):
            msgs.append(str(ev["content"]))
    if parsed_jsonl and msgs:
        return "\n".join(m.strip() for m in msgs if m.strip()), usage

    # Plain-text fallback (keeps compatibility with plain-text stubs)
    return raw, usage


def _bounded_read(stream, max_bytes, on_chunk=None):
    chunks = []
    total = 0
    truncated = False
    while True:
        chunk = stream.readline(4096) if on_chunk else stream.read(4096)
        if not chunk:
            break
        if on_chunk:
            try:
                on_chunk(chunk.decode("utf-8", errors="replace"))
            except Exception:
                pass
        if total < max_bytes:
            keep = max_bytes - total
            if len(chunk) > keep:
                chunks.append(chunk[:keep])
                total += keep
                truncated = True
            else:
                chunks.append(chunk)
                total += len(chunk)
        else:
            truncated = True
    try:
        stream.close()
    except OSError:
        pass
    return b"".join(chunks).decode("utf-8", errors="replace"), truncated


def _terminate_process_group(proc, grace_sec=2.0):
    if hasattr(os, "killpg"):
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except ProcessLookupError:
            if proc.poll() is None:
                try:
                    proc.wait(timeout=1.0)
                except Exception:
                    pass
            return
        except PermissionError:
            return
        deadline = time.monotonic() + grace_sec
        while time.monotonic() < deadline:
            try:
                os.killpg(proc.pid, 0)
            except ProcessLookupError:
                break
            except PermissionError:
                break
            time.sleep(0.05)
        else:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
        if proc.poll() is None:
            try:
                proc.wait(timeout=2.0)
            except Exception:
                pass
        return

    if proc.poll() is not None:
        return
    try:
        proc.terminate()
    except OSError:
        pass
    deadline = time.monotonic() + grace_sec
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            return
        time.sleep(0.05)
    try:
        proc.kill()
    except OSError:
        pass
    try:
        proc.wait(timeout=2.0)
    except Exception:
        pass


def _err(agent_id, mode, error_code, message, duration_ms=0, exit_code=None, stderr="", output="", truncated=False):
    return {
        "ok": False,
        "output": output,
        "stderr": stderr,
        "truncated": truncated,
        "exit_code": exit_code,
        "duration_ms": duration_ms,
        "error_code": error_code,
        "error": message,
        "usage_source": "unavailable",
        "agent_id": agent_id,
        "mode": mode,
    }


def _write_stdin(stream, payload_bytes):
    """Write prompt bytes in chunks on a daemon thread, ignoring broken pipes."""
    try:
        view = memoryview(payload_bytes)
        for off in range(0, len(view), 16384):
            stream.write(view[off:off + 16384])
            stream.flush()
    except OSError:
        pass
    finally:
        try:
            stream.close()
        except OSError:
            pass


def run_agent_prompt(agent_id, prompt, mode="text_only", timeout=DEFAULT_TIMEOUT_SEC, cancel_event=None, config=None, model=None, on_chunk=None):
    """Execute a restricted non-interactive prompt on a supported CLI agent."""
    t0 = time.monotonic()
    if config is not None and not isinstance(config, dict):
        return _err(str(agent_id or ""), str(mode or ""), "invalid_config", "config must be a dict or None.")
    cfg = config or {}
    if "executable" in cfg:
        return _err(str(agent_id or ""), str(mode or ""), "invalid_config", "executable override is not permitted in config.")
    if not isinstance(prompt, str) or not prompt.strip():
        return _err(str(agent_id or ""), str(mode or ""), "invalid_config", "prompt must be a non-empty string.")
    prompt_bytes = prompt.encode("utf-8")
    if len(prompt_bytes) > MAX_PROMPT_BYTES:
        return _err(str(agent_id or ""), str(mode or ""), "invalid_config", "prompt exceeds MAX_PROMPT_BYTES (%d)." % MAX_PROMPT_BYTES)
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or timeout <= 0 or timeout > MAX_TIMEOUT_SEC:
        return _err(str(agent_id or ""), str(mode or ""), "invalid_config", "timeout must be a finite number in (0, %d]." % MAX_TIMEOUT_SEC)
    if mode not in ALLOWED_MODES:
        return _err(str(agent_id or ""), str(mode or ""), "unsupported_mode", "Unsupported execution mode: %s" % mode)

    max_bytes = cfg.get("max_output_bytes", MAX_OUTPUT_BYTES)
    if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or max_bytes <= 0 or max_bytes > MAX_OUTPUT_BYTES_LIMIT:
        return _err(str(agent_id or ""), mode, "invalid_config", "max_output_bytes must be an integer in [1, %d]." % MAX_OUTPUT_BYTES_LIMIT)

    agent_key, contract = get_agent_contract(agent_id)
    if not contract or not contract.get("supported") or not contract.get("restrictions_enforceable"):
        reason = (contract or {}).get("unsupported_reason") or ("Unsupported CLI agent: %s" % agent_id)
        return _err(agent_key, mode, "unsupported_agent", reason)
    if mode not in contract.get("modes", ()):
        return _err(agent_key, mode, "unsupported_mode", "Agent %s does not support mode %s." % (agent_key, mode))

    if cancel_event is not None and cancel_event.is_set():
        return _err(agent_key, mode, "cancelled", "Execution cancelled before launch.")

    exe_name = contract["executable"]
    exe_path = _resolve_executable(exe_name)
    if not exe_path:
        return _err(agent_key, mode, "executable_unavailable", "Executable '%s' not found or not executable." % exe_name)

    eff_model = model if model is not None else cfg.get("model")
    argv = _build_argv(agent_key, exe_path, mode, model=eff_model, streaming=bool(on_chunk), prompt=prompt)
    stdin_bytes = b"" if contract.get("prompt_via") == "arg" else prompt_bytes
    env = sanitized_env()
    proc = None
    out_res = ["", False]
    err_res = ["", False]

    with tempfile.TemporaryDirectory(prefix="hf-agent-cwd-") as tmp_cwd:
        try:
            proc = subprocess.Popen(
                argv,
                cwd=tmp_cwd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=env,
                shell=False,
                start_new_session=True,
            )

            t_out = threading.Thread(target=lambda: out_res.__setitem__(slice(None), list(_bounded_read(proc.stdout, max_bytes, on_chunk=on_chunk))), daemon=True)
            t_err = threading.Thread(target=lambda: err_res.__setitem__(slice(None), list(_bounded_read(proc.stderr, max_bytes))), daemon=True)
            t_in = threading.Thread(target=_write_stdin, args=(proc.stdin, stdin_bytes), daemon=True)
            t_out.start()
            t_err.start()
            t_in.start()

            deadline = time.monotonic() + float(timeout)
            while proc.poll() is None:
                if cancel_event is not None and cancel_event.is_set():
                    _terminate_process_group(proc)
                    t_in.join(timeout=1.0)
                    t_out.join(timeout=1.0)
                    t_err.join(timeout=1.0)
                    dur = int((time.monotonic() - t0) * 1000)
                    return _err(agent_key, mode, "cancelled", "Execution cancelled by user.", duration_ms=dur, stderr=err_res[0], truncated=bool(out_res[1] or err_res[1]))
                if time.monotonic() >= deadline:
                    _terminate_process_group(proc)
                    t_in.join(timeout=1.0)
                    t_out.join(timeout=1.0)
                    t_err.join(timeout=1.0)
                    dur = int((time.monotonic() - t0) * 1000)
                    return _err(agent_key, mode, "timeout", "Execution timed out after %ss." % timeout, duration_ms=dur, stderr=err_res[0], truncated=bool(out_res[1] or err_res[1]))
                time.sleep(0.05)

            t_in.join(timeout=2.0)
            t_out.join(timeout=2.0)
            t_err.join(timeout=2.0)
            rc = proc.returncode
            dur = int((time.monotonic() - t0) * 1000)
            stdout_txt, out_trunc = out_res[0], bool(out_res[1])
            stderr_txt, err_trunc = err_res[0], bool(err_res[1])
            truncated = out_trunc or err_trunc

            if rc != 0:
                err_lines = stderr_txt.strip().splitlines()
                out_lines = stdout_txt.strip().splitlines()
                msg = (err_lines[-1] if err_lines else (out_lines[-1] if out_lines else "Process exited with code %d." % rc))[:240]
                return _err(agent_key, mode, "nonzero_exit", msg, duration_ms=dur, exit_code=rc, stderr=stderr_txt, output=stdout_txt, truncated=truncated)
            if not stdout_txt.strip():
                return _err(agent_key, mode, "empty_output", "Agent returned empty output.", duration_ms=dur, exit_code=rc, stderr=stderr_txt, truncated=truncated)

            clean_output, usage_info = _parse_cli_output(agent_key, stdout_txt)
            if not clean_output:
                return _err(agent_key, mode, "empty_output", "Agent returned empty output.", duration_ms=dur, exit_code=rc, stderr=stderr_txt, truncated=truncated)

            return {
                "ok": True,
                "output": clean_output,
                "stderr": stderr_txt,
                "truncated": truncated,
                "exit_code": rc,
                "duration_ms": dur,
                "error_code": "",
                "error": "",
                "usage_source": usage_info.get("usage_source", "unavailable"),
                "usage": usage_info,
                "agent_id": agent_key,
                "mode": mode,
            }
        except OSError as e:
            dur = int((time.monotonic() - t0) * 1000)
            return _err(agent_key, mode, "executable_unavailable", str(e), duration_ms=dur)
        finally:
            if proc is not None:
                _terminate_process_group(proc, grace_sec=0.5)
