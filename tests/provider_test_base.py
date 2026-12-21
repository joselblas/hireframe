"""Shared fixture for the provider tests: a temp config dir, temp workspace and fake executables.
Nothing here reads or writes the real ~/.config/hireframe."""
import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import cli_agent_runner  # noqa: E402
import hfcore  # noqa: E402
import providers  # noqa: E402


def rec(pid, provider="claude", ptype="cli_agent", **kw):
    base = {"id": pid, "name": provider, "type": ptype, "provider": provider, "model": "", "url": "", "executable": {"claude": "claude", "codex": "codex", "gemini": "gemini"}.get(provider, ""),
            "secret_name": "", "is_local": False, "is_paid": True, "capabilities": ["text_generation"], "enabled": True,
            "last_tested": "", "last_status": "unknown", "last_error": ""}
    base.update(kw)
    return base


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.cfgdir = self.root / "cfg"
        self.cfgdir.mkdir()
        self.data = self.root / "ws"
        self.data.mkdir()
        self.tools = self.root / "tools"
        (self.tools / "bin").mkdir(parents=True)
        self.cfg = self.cfgdir / "config"
        self.cfg.write_text("DATA_DIR=%s\nPRIVACY=local-only\nLANG=en\nMODEL_PROVIDER=none\nAGENT=none\n" % self.data, encoding="utf-8")
        self._saved = (hfcore.CONFIG, hfcore.CONFIG_DIR, providers._registry_path)
        hfcore.CONFIG, hfcore.CONFIG_DIR = self.cfg, self.cfgdir
        self.regpath = self.cfgdir / "providers.json"
        providers._registry_path = lambda: self.regpath
        self._env = {k: os.environ.get(k) for k in ("HIREFRAME_TOOLS_DIR", "HIREFRAME_DATA", "PATH", "HOME", "OPENCODE_CONFIG_DIR", "GEMINI_API_KEY", "GOOGLE_API_KEY", "MISTRAL_API_KEY")}
        # A throwaway HOME: session detection looks at ~/.gemini, ~/.vibe and OpenCode's config, never the real ones.
        (self.root / "home").mkdir()
        os.environ["HOME"] = str(self.root / "home")
        os.environ["OPENCODE_CONFIG_DIR"] = str(self.root / "home" / ".config" / "opencode")
        for k in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "MISTRAL_API_KEY"):
            os.environ.pop(k, None)
        os.environ["HIREFRAME_TOOLS_DIR"] = str(self.tools)
        os.environ["HIREFRAME_DATA"] = str(self.data)
        os.environ["PATH"] = "/usr/bin:/bin"          # nothing real is found unless a test creates it
        # Only this test's own tool directory is searched: never the real machine's Homebrew, npm or ~/.local bins.
        self._ap = mock.patch.object(cli_agent_runner, "_augmented_path", lambda p="": os.pathsep.join([str(self.tools / "bin"), p]))
        self._ap.start()
        (self.data / "activity.csv").write_text("time,actor,action,detail,file\n", encoding="utf-8")

    def tearDown(self):
        self._ap.stop()
        hfcore.CONFIG, hfcore.CONFIG_DIR, providers._registry_path = self._saved
        for k, v in self._env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def fake_cli(self, name, out="fake 1.0"):
        p = self.tools / "bin" / name
        p.write_text("#!/bin/sh\necho '%s'\n" % out, encoding="utf-8")
        p.chmod(p.stat().st_mode | stat.S_IXUSR)
        return str(p)

    def write_reg(self, provs, **extra):
        reg = {"version": 1, "default_provider_id": "", "default_agent_id": "", "workflow_routing": {w: "default" for w in providers.WORKFLOWS}, "providers": provs}
        reg.update(extra)
        self.regpath.write_text(json.dumps(reg), encoding="utf-8")

    def reg(self):
        return providers.load_registry()
