#!/usr/bin/env python3
"""Exact caching, URL normalization, and fingerprint invalidation.
Standard library only, Python 3.8+.
"""
import hashlib
import json
import os
import tempfile
import time
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import context_engine

TRACKING_PARAMS = {
    "fbclid", "gclid", "gh_src", "lever-source", "trk", "source", "ref", "mc_cid", "mc_eid",
}
CONSEQUENTIAL_TASKS = {"submit_application", "send_message", "create_account", "make_payment"}
MAX_ENTRIES = 500


def normalize_url(url):
    raw = str(url or "").strip()
    if not raw:
        return ""
    try:
        parts = urlsplit(raw)
        scheme = (parts.scheme or "https").lower()
        if scheme == "http":
            scheme = "https"
        netloc = (parts.netloc or "").lower()
        if netloc.startswith("www."):
            netloc = netloc[4:]
        path = parts.path.rstrip("/") or "/"
        q = [
            (k, v)
            for k, v in parse_qsl(parts.query, keep_blank_values=False)
            if not k.lower().startswith("utm_") and k.lower() not in TRACKING_PARAMS
        ]
        query = urlencode(sorted(q))
        return urlunsplit((scheme, netloc, path, query, ""))
    except ValueError:
        return raw


def fingerprint(task, payload, config_sig="", prompt_version=context_engine.PROMPT_VERSION):
    canon = json.dumps(
        {
            "task": task,
            "payload": payload,
            "config_sig": config_sig,
            "prompt_version": prompt_version,
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()


def profile_signature(data_dir):
    data_dir = Path(data_dir)
    h = hashlib.sha256()
    for name in ("profile.yml", "career-context.md"):
        p = data_dir / name
        if p.exists():
            try:
                h.update(p.read_bytes())
            except OSError:
                pass
    return h.hexdigest()[:16]


class CacheStore:
    def __init__(self, data_dir):
        self.data_dir = Path(data_dir)
        self.path = self.data_dir / "cache" / "efficiency-cache.json"
        self._data = self._load()

    def _load(self):
        if self.path.exists():
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(raw, dict) and isinstance(raw.get("entries"), dict):
                    raw.setdefault("hits", 0)
                    raw.setdefault("misses", 0)
                    return raw
            except (OSError, ValueError):
                pass
        return {"version": 1, "hits": 0, "misses": 0, "entries": {}}

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        raw = (json.dumps(self._data, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
        fd, tmp = tempfile.mkstemp(prefix=".hf-cache-", suffix=".tmp", dir=str(self.path.parent))
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(raw)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.path)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise

    def get(self, task, payload, config_sig="", prompt_version=context_engine.PROMPT_VERSION):
        if task in CONSEQUENTIAL_TASKS:
            return None
        key = fingerprint(task, payload, config_sig, prompt_version)
        entry = self._data["entries"].get(key)
        now = time.time()
        if entry and (entry.get("expires_at", 0) > now):
            entry["last_used"] = now
            self._data["hits"] = int(self._data.get("hits", 0)) + 1
            self._save()
            return entry.get("value")
        if entry:
            self._data["entries"].pop(key, None)
        self._data["misses"] = int(self._data.get("misses", 0)) + 1
        self._save()
        return None

    def put(self, task, payload, value, config_sig="", prompt_version=context_engine.PROMPT_VERSION,
            provider="", model="", ttl_seconds=604800):
        if task in CONSEQUENTIAL_TASKS:
            return
        key = fingerprint(task, payload, config_sig, prompt_version)
        now = time.time()
        entries = self._data["entries"]
        entries[key] = {
            "task": task,
            "value": value,
            "provider": provider,
            "model": model,
            "prompt_version": prompt_version,
            "created_at": now,
            "last_used": now,
            "expires_at": now + int(ttl_seconds),
        }
        if len(entries) > MAX_ENTRIES:
            oldest = sorted(entries.items(), key=lambda kv: kv[1].get("last_used", 0))
            for k, _ in oldest[: len(entries) - MAX_ENTRIES]:
                entries.pop(k, None)
        self._save()

    def invalidate(self, task=None):
        if task is None:
            self._data["entries"] = {}
        else:
            self._data["entries"] = {
                k: v for k, v in self._data["entries"].items() if v.get("task") != task
            }
        self._save()

    def stats(self):
        hits = int(self._data.get("hits", 0))
        misses = int(self._data.get("misses", 0))
        total = hits + misses
        return {
            "entries": len(self._data.get("entries", {})),
            "hits": hits,
            "misses": misses,
            "hit_rate_pct": round((hits / float(total)) * 100.0, 1) if total > 0 else 0.0,
        }
