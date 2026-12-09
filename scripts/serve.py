#!/usr/bin/env python3
"""Serve the hireframe dashboard on this computer and connect it to your private folder.

The dashboard opens with your tracker already loaded, in any browser. Nothing leaves
your computer: the server listens on 127.0.0.1 only.

Usage:
    python3 scripts/serve.py                 # folder from config, opens the browser
    python3 scripts/serve.py --data ~/x      # another folder
    python3 scripts/serve.py --no-open       # do not open the browser

Folder, in order: --data, $HIREFRAME_DATA, DATA_DIR in ~/.config/hireframe/config,
then ~/Documents/hireframe-private.

Safety:
- Listens on 127.0.0.1 only. Host and Origin headers must match, which blocks
  DNS rebinding and other sites calling the API.
- A random token is made at each start. The API answers only requests that carry it.
- Only a fixed list of files can be read. Only tracker.csv, its daily backups and
  settings.json (your dashboard choices) can be written as files. No paths from the request reach the disk.
- Chat packs (chatpack.py): the dashboard can ask for a text to paste into any chat, and
  send the answer back. Saving writes only career-context.md, profile.yml, sources.csv
  (new rows only), hooks.csv (placed_in) and new files in cv/, each with a backup first.
- Static files come only from app/ and design/brand/assets/.

Standard library only. Python 3.8 or later.
"""

import argparse
import hmac
import json
import mimetypes
import os
import re
import secrets
import socket
import sys
import tempfile
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import chatpack  # noqa: E402
import hfcore  # noqa: E402
CONFIG = Path.home() / ".config" / "hireframe" / "config"
DEFAULT_DATA = Path.home() / "Documents" / "hireframe-private"
DEFAULT_PORT = 8765

READABLE = ("tracker.csv", "proposals.csv", "fit-proposals.csv", "career-vault.md", "hooks.csv",
            "today.json", "activity.csv", "shortlist.csv", "candidates.csv", "settings.json", "dreams.csv")
WRITABLE = ("tracker.csv", "settings.json", "dreams.csv")
BACKUP = re.compile(r"^tracker\.before-dashboard-\d{4}-\d{2}-\d{2}\.csv$")
STATIC = {"/app/": REPO / "app", "/design/": REPO / "design", "/story/": REPO / "story"}
MAX_BODY = 5 * 1024 * 1024


def can_read(name):
    return name in READABLE or bool(BACKUP.match(name))


def can_write(name):
    return name in WRITABLE or bool(BACKUP.match(name))


def read_config():
    try:
        for line in CONFIG.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("DATA_DIR="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    except OSError:
        pass
    return None


def resolve_data(flag):
    return hfcore.data_dir(flag)


def mtime_ms(path):
    return os.stat(path).st_mtime_ns // 1_000_000


def write_atomic(path, data):
    fd, tmp = tempfile.mkstemp(prefix=".hireframe-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        if path.exists():
            os.chmod(tmp, os.stat(path).st_mode & 0o777)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


class Handler(BaseHTTPRequestHandler):
    server_version = "hireframe"
    sys_version = ""

    # Set on the class by main()
    data_dir = None
    token = ""
    port = 0

    def log_message(self, fmt, *args):
        # Quiet by default; never log the token in a URL.
        if os.environ.get("HIREFRAME_DEBUG"):
            sys.stderr.write("%s %s\n" % (self.command, urlsplit(self.path).path))

    # ---------- helpers ----------
    def allowed_hosts(self):
        return {"127.0.0.1:%d" % self.port, "localhost:%d" % self.port}

    def host_ok(self):
        return (self.headers.get("Host") or "").lower() in self.allowed_hosts()

    def origin_ok(self):
        origin = self.headers.get("Origin")
        if origin is None:
            return True
        return origin.lower() in {"http://" + h for h in self.allowed_hosts()}

    def token_ok(self):
        given = self.headers.get("X-Hireframe-Token") or ""
        return hmac.compare_digest(given.encode(), self.token.encode())

    def send(self, code, body=b"", ctype="text/plain; charset=utf-8", extra=None, head=False):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if not head and body:
            self.wfile.write(body)

    def send_json(self, code, obj, head=False):
        self.send(code, json.dumps(obj), "application/json; charset=utf-8", head=head)

    # ---------- routing ----------
    def do_HEAD(self):
        self.route("HEAD")

    def do_GET(self):
        self.route("GET")

    def do_PUT(self):
        self.route("PUT")

    def do_POST(self):
        self.send(405, "Method not allowed")

    do_DELETE = do_PATCH = do_OPTIONS = do_POST

    def route(self, method):
        if not self.host_ok():
            return self.send(403, "Bad host")
        path = urlsplit(self.path).path
        if path.startswith("/api/"):
            if not self.origin_ok():
                return self.send(403, "Bad origin")
            if not self.token_ok():
                return self.send(401, "Bad token")
            return self.api(method, path[len("/api/"):])
        if method == "PUT":
            return self.send(405, "Method not allowed")
        if path in ("/", "/app"):
            return self.send(302, "", extra={"Location": "/app/"})
        if path in ("/design", "/story"):
            return self.send(302, "", extra={"Location": path + "/"})
        return self.static(path, head=(method == "HEAD"))

    def static(self, path, head=False):
        path = unquote(path)
        for prefix, root in STATIC.items():
            if not path.startswith(prefix):
                continue
            rel = path[len(prefix):] or "index.html"
            target = (root / rel).resolve()
            if target.is_dir():
                target = (target / "index.html").resolve()
            root_r = root.resolve()
            if os.path.commonpath([str(root_r), str(target)]) != str(root_r) or not target.is_file():
                break
            ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
            if ctype.startswith("text/") or ctype in ("application/javascript", "image/svg+xml"):
                ctype += "; charset=utf-8"
            return self.send(200, target.read_bytes(), ctype, head=head)
        return self.send(404, "Not found", head=head)

    def read_json(self):
        try:
            length = int(self.headers.get("Content-Length") or "-1")
        except ValueError:
            length = -1
        if length < 0 or length > MAX_BODY:
            return None
        try:
            return json.loads(self.rfile.read(length).decode("utf-8") or "{}")
        except ValueError:
            return None

    def chat_api(self, method, rest, query):
        data = self.data_dir
        lang = chatpack.lang_of(data)
        if method == "GET" and rest == "chat/onboarding":
            return self.send_json(200, {"prompt": chatpack.onboarding_prompt(data, lang)})
        if method == "GET" and rest == "chat/job":
            q = parse_qs(query)
            idx = q.get("i", [None])[0]
            job = chatpack.find_job(data, url=q.get("url", [None])[0], index=int(idx) if idx and idx.isdigit() else None)
            if not job:
                return self.send(404, "Job not found")
            return self.send_json(200, {"prompt": chatpack.job_prompt(data, job, lang),
                                        "job": {k: job.get(k, "") for k in ("company", "role", "url")}})
        if method != "PUT":
            return self.send(405, "Method not allowed")
        body = self.read_json()
        if body is None:
            return self.send(400, "Bad body")
        if rest == "chat/parse":
            blocks = chatpack.parse_blocks(body.get("text", ""))
            probs = chatpack.check_onboarding(blocks) if body.get("kind") == "onboarding" else []
            return self.send_json(200, {"blocks": blocks, "problems": probs})
        if rest == "chat/onboarding":
            blocks = {k: str(v) for k, v in (body.get("blocks") or {}).items() if k in chatpack.ONBOARD_FILES}
            return self.send_json(200, chatpack.save_onboarding(data, blocks))
        if rest == "chat/job":
            idx = body.get("i")
            job = chatpack.find_job(data, url=body.get("url"), index=idx if isinstance(idx, int) else None)
            if not job:
                return self.send(404, "Job not found")
            blocks = {k: str(v) for k, v in (body.get("blocks") or {}).items() if k in chatpack.JOB_BLOCKS}
            return self.send_json(200, chatpack.save_job(data, job, blocks))
        if rest == "sources/add":
            url = str(body.get("url") or "").strip()
            if not re.match(r"^https?://", url):
                return self.send(400, "Give a link that starts with http")
            row = chatpack.source_from_url(str(body.get("name") or "").strip()[:80], url[:500])
            added = chatpack.merge_sources(data, [row], "dashboard")
            if added:
                chatpack.hfcore.log(data, "dashboard", "source added", "%s (%s)" % (row["name"], row["type"]), "sources.csv")
            return self.send_json(200, {"row": row, "added": added})
        return self.send(404, "Not found")

    def api(self, method, rest):
        head = method == "HEAD"
        if rest.startswith("chat/") or rest.startswith("sources/"):
            return self.chat_api(method, rest, urlsplit(self.path).query)
        if rest == "ping" and method in ("GET", "HEAD"):
            return self.send_json(200, {"ok": True, "name": self.data_dir.name}, head=head)
        if rest.startswith("file/"):
            name = unquote(rest[len("file/"):])
            if "/" in name or "\\" in name or not can_read(name):
                return self.send(403, "File not allowed", head=head)
            target = self.data_dir / name
            if method in ("GET", "HEAD"):
                if not target.is_file():
                    return self.send(404, "Not found", head=head)
                extra = {"X-Mtime": str(mtime_ms(target))}
                body = b"" if head else target.read_bytes()
                if head:
                    extra["X-Size"] = str(target.stat().st_size)
                return self.send(200, body, "text/plain; charset=utf-8", extra=extra, head=head)
            if method == "PUT":
                if not can_write(name):
                    return self.send(403, "Read only", head=False)
                try:
                    length = int(self.headers.get("Content-Length") or "-1")
                except ValueError:
                    length = -1
                if length < 0 or length > MAX_BODY:
                    return self.send(413, "Too large or no length")
                data = self.rfile.read(length)
                expected = self.headers.get("X-Expected-Mtime")
                if expected and target.is_file() and str(mtime_ms(target)) != expected:
                    return self.send(409, "Changed on disk")
                write_atomic(target, data)
                return self.send(200, "", extra={"X-Mtime": str(mtime_ms(target))})
        return self.send(404, "Not found", head=head)


def free_port(start):
    for port in range(start, start + 11):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    return None


def main():
    ap = argparse.ArgumentParser(description="Serve the hireframe dashboard with your folder connected.")
    ap.add_argument("--data", help="your private folder (default from config, then ~/Documents/hireframe-private)")
    ap.add_argument("--repo", help="hireframe repo root containing app/ and design/brand/assets/")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--no-open", action="store_true", help="do not open the browser")
    ap.add_argument("--ensure-data", action="store_true", help="create the private folder if it does not exist")
    ap.add_argument("--ready-json", action="store_true", help="print a single HIREFRAME_READY JSON line on stdout")
    args = ap.parse_args()

    repo_raw = args.repo or os.environ.get("HIREFRAME_REPO")
    repo_root = Path(os.path.expanduser(repo_raw)).resolve() if repo_raw else REPO
    STATIC["/app/"] = repo_root / "app"
    STATIC["/design/"] = repo_root / "design"
    STATIC["/story/"] = repo_root / "story"

    data = resolve_data(args.data)
    if not data.is_dir():
        if args.ensure_data:
            data.mkdir(parents=True, exist_ok=True)
        else:
            print("Your folder does not exist: %s" % data)
            print("Run ./install.sh first, or pass --data with the folder that holds tracker.csv.")
            return 1
    try:
        if data == REPO or REPO in data.parents:
            print("Warning: your folder is inside the hireframe repo. Keep it outside so it never gets committed.")
    except RuntimeError:
        pass

    port = free_port(args.port)
    if port is None:
        print("No free port from %d to %d." % (args.port, args.port + 10))
        return 1

    Handler.data_dir = data
    Handler.token = secrets.token_urlsafe(24)
    Handler.port = port
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    httpd.daemon_threads = True

    url = "http://127.0.0.1:%d/app/?token=%s" % (port, Handler.token)
    if args.ready_json:
        print("HIREFRAME_READY " + json.dumps({"url": url, "port": port, "data": str(data)}), flush=True)
    print("hireframe is running on this computer only.", flush=True)
    print("Folder: %s" % data, flush=True)
    print("Open:   %s" % url, flush=True)
    print("Close this window or press Ctrl+C to stop.", flush=True)
    if not args.no_open:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
