#!/usr/bin/env python3
"""Talk to any model: Anthropic, any OpenAI-compatible API, or a model on your
own computer (Ollama, LM Studio, llama.cpp). Standard library only.

    python3 scripts/llm.py ping                 # test the model in your config
    python3 scripts/llm.py ask "Say hello"      # one question

Settings (from ~/.config/hireframe/config):
    MODEL_PROVIDER  anthropic | openai | ollama | lmstudio | llamacpp | none
    MODEL           model name, e.g. qwen3:14b or the name your provider uses
    MODEL_URL       optional base URL for an OpenAI-compatible server
    PRIVACY         local-only (default) refuses any model not on this computer

API keys are read from the environment (ANTHROPIC_API_KEY, OPENAI_API_KEY) or
from ~/.config/hireframe/secrets (KEY=VALUE, readable only by you). Never from
the repo.
"""
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hfcore  # noqa: E402

LOCAL_URLS = {
    "ollama": "http://127.0.0.1:11434/v1",
    "lmstudio": "http://127.0.0.1:1234/v1",
    "llamacpp": "http://127.0.0.1:8080/v1",
}
CLOUD_URLS = {"openai": "https://api.openai.com/v1", "anthropic": "https://api.anthropic.com/v1"}
LOOPBACK = {"127.0.0.1", "localhost", "::1", "[::1]"}


class ModelError(Exception):
    pass


def secret(name):
    if os.environ.get(name):
        return os.environ[name]
    p = hfcore.CONFIG_DIR / "secrets"
    try:
        for line in p.read_text(encoding="utf-8").splitlines():
            if line.startswith(name + "="):
                return line.split("=", 1)[1].strip()
    except OSError:
        pass
    return ""


def endpoint(cfg):
    prov = (cfg.get("MODEL_PROVIDER") or "none").lower()
    if prov == "none":
        return prov, ""
    url = cfg.get("MODEL_URL") or LOCAL_URLS.get(prov) or CLOUD_URLS.get(prov, "")
    if not url:
        raise ModelError("No MODEL_URL for provider %s." % prov)
    return prov, url.rstrip("/")


def is_local(url):
    host = (urlsplit(url).hostname or "").lower()
    return host in LOOPBACK


def check_privacy(cfg):
    prov, url = endpoint(cfg)
    if prov == "none":
        return
    if (cfg.get("PRIVACY") or "local-only") == "local-only" and not is_local(url):
        raise ModelError(
            "PRIVACY=local-only, but the model is at %s, which is not on this computer. "
            "Use a local model (Ollama, LM Studio, llama.cpp) or set PRIVACY=cloud-ok "
            "if you accept that your files are sent to that provider." % urlsplit(url).hostname)


def _post(url, body, headers, timeout):
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"),
                                 headers=dict({"Content-Type": "application/json"}, **headers))
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise ModelError("HTTP %s from the model: %s" % (e.code, e.read()[:300].decode("utf-8", "ignore")))
    except (urllib.error.URLError, OSError) as e:
        raise ModelError("Could not reach the model at %s (%s). Is it running?" % (url, e))
    except ValueError:
        raise ModelError("The model returned something that is not JSON.")


def ask(prompt, system="", cfg=None, max_tokens=800, timeout=180, json_mode=False):
    cfg = cfg or hfcore.read_config()
    check_privacy(cfg)
    prov, url = endpoint(cfg)
    if prov == "none":
        raise ModelError("No model set. Run: hireframe model")
    model = cfg.get("MODEL") or ""
    if not model:
        raise ModelError("No MODEL set in your config.")
    if prov == "anthropic":
        key = secret("ANTHROPIC_API_KEY")
        if not key:
            raise ModelError("ANTHROPIC_API_KEY is not set.")
        body = {"model": model, "max_tokens": max_tokens, "messages": [{"role": "user", "content": prompt}]}
        if system:
            body["system"] = system
        out = _post(url + "/messages", body, {"x-api-key": key, "anthropic-version": "2023-06-01"}, timeout)
        return "".join(b.get("text", "") for b in out.get("content", []) if b.get("type") == "text")
    headers = {}
    key = secret("OPENAI_API_KEY") if prov == "openai" else ""
    if key:
        headers["Authorization"] = "Bearer " + key
    msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
    body = {"model": model, "messages": msgs, "temperature": 0.1, "max_tokens": max_tokens}
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    try:
        out = _post(url + "/chat/completions", body, headers, timeout)
    except ModelError:
        if not json_mode:
            raise
        body.pop("response_format", None)
        out = _post(url + "/chat/completions", body, headers, timeout)
    try:
        return out["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError):
        raise ModelError("Unexpected answer from the model.")


def ask_json(prompt, system="", cfg=None, **kw):
    text = ask(prompt, system, cfg, json_mode=True, **kw)
    s, e = text.find("{"), text.rfind("}")
    if s < 0 or e <= s:
        raise ModelError("The model did not answer in JSON.")
    try:
        return json.loads(text[s:e + 1])
    except ValueError:
        raise ModelError("The model answered with broken JSON.")


def local_models():
    """What model servers are running on this computer, and their models."""
    found = {}
    tries = (("ollama", "http://127.0.0.1:11434/api/tags", "models", "name"),
             ("lmstudio", "http://127.0.0.1:1234/v1/models", "data", "id"),
             ("llamacpp", "http://127.0.0.1:8080/v1/models", "data", "id"))
    for name, url, key, field in tries:
        try:
            with urllib.request.urlopen(url, timeout=1.5) as r:
                j = json.loads(r.read().decode("utf-8"))
            found[name] = [m.get(field) for m in j.get(key, []) if m.get(field)]
        except Exception:
            continue
    return found


def main(argv):
    cfg = hfcore.read_config()
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    try:
        if argv[0] == "ping":
            prov, url = endpoint(cfg)
            print("Provider: %s  Model: %s  URL: %s  Privacy: %s" % (prov, cfg.get("MODEL"), url or "-", cfg.get("PRIVACY")))
            print("Answer:", ask("Answer with one word: ready", cfg=cfg, max_tokens=10).strip())
            return 0
        if argv[0] == "ask":
            print(ask(" ".join(argv[1:]), cfg=cfg))
            return 0
    except ModelError as e:
        print("Model error:", e)
        return 1
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
