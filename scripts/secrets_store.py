#!/usr/bin/env python3
"""Secure credential storage for hireframe. Standard library only, Python 3.8+.

Uses OS-native credential storage when available:
- macOS (Darwin): /usr/bin/security (Keychain, service io.hireframe.secrets)
- Linux: secret-tool (libsecret) if on PATH
- Fallback: ~/.config/hireframe/secrets with 0600 permissions

Never returns raw secrets to callers that only need status, and never logs secrets.
Set HIREFRAME_SECRETS_BACKEND=file to force file-0600 (useful in isolated tests).
"""
import os
import platform
import shutil
import subprocess
import tempfile
from pathlib import Path

import hfcore

SERVICE = "io.hireframe.secrets"
SYSTEM = platform.system()


def _secrets_file():
    return hfcore.CONFIG_DIR / "secrets"


def _backend():
    forced = (os.environ.get("HIREFRAME_SECRETS_BACKEND") or "").strip().lower()
    if forced == "file":
        return "file-0600"
    if SYSTEM == "Darwin" and Path("/usr/bin/security").is_file():
        return "macos-keychain"
    if SYSTEM == "Linux" and shutil.which("secret-tool"):
        return "linux-secret-service"
    return "file-0600"


def storage_info():
    b = _backend()
    p = str(_secrets_file())
    if b == "macos-keychain":
        return {
            "backend": b,
            "secure_os_storage": True,
            "path": "macOS Keychain (%s)" % SERVICE,
            "note": "API keys are stored in your macOS Keychain, never in localStorage or plaintext config.",
        }
    if b == "linux-secret-service":
        return {
            "backend": b,
            "secure_os_storage": True,
            "path": "Secret Service (%s)" % SERVICE,
            "note": "API keys are stored in your system Secret Service, never in localStorage or plaintext config.",
        }
    return {
        "backend": "file-0600",
        "secure_os_storage": False,
        "path": p,
        "note": "OS keychain unavailable; keys are stored in a local 0600 file readable only by your user account.",
    }


def _read_file_secrets():
    out = {}
    p = _secrets_file()
    try:
        for line in p.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if not s or s.startswith("#") or "=" not in s:
                continue
            k, v = s.split("=", 1)
            out[k.strip()] = v.strip()
    except OSError:
        pass
    return out


def _write_file_secrets(data):
    p = _secrets_file()
    p.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# hireframe API secrets (0600). Never commit or share this file."]
    for k in sorted(data):
        if data[k]:
            lines.append("%s=%s" % (k, data[k]))
    content = ("\n".join(lines) + "\n").encode("utf-8")
    fd, tmp = tempfile.mkstemp(prefix=".secrets-", suffix=".tmp", dir=str(p.parent))
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, 0o600)
        os.replace(tmp, p)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _keychain_get(name):
    b = _backend()
    if b == "macos-keychain":
        try:
            r = subprocess.run(
                ["/usr/bin/security", "find-generic-password", "-s", SERVICE, "-a", name, "-w"],
                capture_output=True, text=True, timeout=5,
            )
            if r.returncode == 0:
                return r.stdout.strip()
        except (OSError, subprocess.SubprocessError):
            pass
    elif b == "linux-secret-service":
        try:
            r = subprocess.run(
                ["secret-tool", "lookup", "service", SERVICE, "account", name],
                capture_output=True, text=True, timeout=5,
            )
            if r.returncode == 0:
                return r.stdout.strip()
        except (OSError, subprocess.SubprocessError):
            pass
    return ""


def _keychain_set(name, value):
    b = _backend()
    if b == "macos-keychain":
        try:
            r = subprocess.run(
                ["/usr/bin/security", "add-generic-password", "-U", "-s", SERVICE, "-a", name, "-w", value],
                capture_output=True, text=True, timeout=5,
            )
            return r.returncode == 0
        except (OSError, subprocess.SubprocessError):
            return False
    if b == "linux-secret-service":
        try:
            r = subprocess.run(
                ["secret-tool", "store", "--label", "Hireframe " + name, "service", SERVICE, "account", name],
                input=value, capture_output=True, text=True, timeout=5,
            )
            return r.returncode == 0
        except (OSError, subprocess.SubprocessError):
            return False
    return False


def _keychain_delete(name):
    b = _backend()
    if b == "macos-keychain":
        try:
            subprocess.run(
                ["/usr/bin/security", "delete-generic-password", "-s", SERVICE, "-a", name],
                capture_output=True, text=True, timeout=5,
            )
        except (OSError, subprocess.SubprocessError):
            pass
    elif b == "linux-secret-service":
        try:
            subprocess.run(
                ["secret-tool", "clear", "service", SERVICE, "account", name],
                capture_output=True, text=True, timeout=5,
            )
        except (OSError, subprocess.SubprocessError):
            pass


def get_secret(name):
    if not name:
        return ""
    env_val = os.environ.get(name)
    if env_val:
        return env_val
    kc = _keychain_get(name)
    if kc:
        return kc
    return _read_file_secrets().get(name, "")


def set_secret(name, value):
    name = (name or "").strip()
    value = (value or "").strip()
    if not name:
        raise ValueError("Secret name is required.")
    if not value:
        delete_secret(name)
        return {"saved": True, "deleted": True, "backend": _backend()}
    if _keychain_set(name, value):
        # Remove any stale plaintext copy in secrets file
        data = _read_file_secrets()
        if name in data:
            data.pop(name, None)
            _write_file_secrets(data)
        return {"saved": True, "backend": _backend()}
    data = _read_file_secrets()
    data[name] = value
    _write_file_secrets(data)
    return {"saved": True, "backend": "file-0600"}


def delete_secret(name):
    name = (name or "").strip()
    if not name:
        return
    _keychain_delete(name)
    data = _read_file_secrets()
    if name in data:
        data.pop(name, None)
        _write_file_secrets(data)


def _mask(val):
    if not val:
        return ""
    if len(val) <= 8:
        return "••••"
    return "%s...%s" % (val[:4], val[-4:])


def secret_status(name):
    if not name:
        return {"configured": False, "source": "none", "hint": ""}
    env_val = os.environ.get(name)
    if env_val:
        return {"configured": True, "source": "env", "hint": _mask(env_val)}
    kc = _keychain_get(name)
    if kc:
        return {"configured": True, "source": _backend(), "hint": _mask(kc)}
    fval = _read_file_secrets().get(name, "")
    if fval:
        return {"configured": True, "source": "file-0600", "hint": _mask(fval)}
    return {"configured": False, "source": "none", "hint": ""}
