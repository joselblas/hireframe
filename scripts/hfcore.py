"""Shared helpers for the hireframe scripts. Standard library only, Python 3.8+.

Config lives in ~/.config/hireframe/config as KEY=VALUE lines (same file on
macOS, Linux and Windows). settings.json in the private folder overrides a few
keys that the dashboard can change (philosophy mode, language, top_n).
"""
import contextlib
import csv
import hashlib
import io
import json
import os
import re
import sys
import tempfile
import threading
import time
from datetime import date, datetime
from pathlib import Path

try:
    import fcntl
except ImportError:  # Windows: use msvcrt advisory byte-range lock
    fcntl = None

try:
    import msvcrt
except ImportError:
    msvcrt = None

REPO = Path(__file__).resolve().parent.parent
_env_cfg_dir = os.environ.get("HIREFRAME_CONFIG_DIR", "").strip()
CONFIG_DIR = Path(_env_cfg_dir).expanduser() if _env_cfg_dir else (Path.home() / ".config" / "hireframe")
CONFIG = CONFIG_DIR / "config"
OLD_DEFAULT_DATA = Path.home() / "Documents" / "hireframe-private"
DEFAULT_DATA = Path.home() / "hireframe-private"

TRACKER_HEAD = [
    "date_found", "company", "role", "source", "score", "gate_result", "status",
    "date_applied", "date_outcome", "outcome", "notes", "domain", "skill", "level",
    "evidence", "terms", "cv_version", "portfolio_lead", "url", "dream", "dream_why",
    "reached_response", "date_responded", "reached_interview", "date_interview",
    "reached_offer", "date_offer",
]
MILESTONE_COLS = (
    "reached_response", "date_responded",
    "reached_interview", "date_interview",
    "reached_offer", "date_offer",
)
DREAMS_HEAD = ["company", "careers_url", "news_url", "why", "added"]
ACTIVITY_HEAD = ["time", "actor", "action", "detail", "file"]

DEFAULTS = {
    "DATA_DIR": "",
    "AGENT": "none",          # claude | codex | gemini | opencode | goose | aider | none
    "MODEL_PROVIDER": "none", # anthropic | openai | ollama | lmstudio | llamacpp | none
    "MODEL": "",
    "MODEL_URL": "",
    "PRIVACY": "local-only",  # local-only | cloud-ok
    "DAILY_TIME": "08:30",
    "TOP_N": "5",
    "PHILOSOPHY": "auto",     # auto | off | stoic | ikigai | critical | balance | socratic | pragmatist | epicurean | taoist | existentialist | ubuntu
    "MAIL": "manual",         # manual | mbox | gmail
    "LANG": "en",             # en | es
    "NOTIFY": "on",
}


# ---------- config ----------
def read_config():
    cfg = dict(DEFAULTS)
    try:
        for line in CONFIG.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            cfg[k.strip()] = v.strip().strip('"').strip("'")
    except OSError:
        pass
    return cfg


def write_config(cfg):
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    lines = ["# hireframe settings. Edit by hand or run: hireframe install", ""]
    for k in DEFAULTS:
        lines.append("%s=%s" % (k, cfg.get(k, DEFAULTS[k])))
    for k, v in cfg.items():
        if k not in DEFAULTS:
            lines.append("%s=%s" % (k, v))
    CONFIG.write_text("\n".join(lines) + "\n", encoding="utf-8")
    try:
        os.chmod(CONFIG, 0o600)
    except OSError:
        pass


def data_dir(flag=None, cfg=None):
    cfg = cfg or read_config()
    raw = flag or os.environ.get("HIREFRAME_DATA") or cfg.get("DATA_DIR")
    if not raw:
        raw = str(OLD_DEFAULT_DATA if OLD_DEFAULT_DATA.is_dir() else DEFAULT_DATA)
    return Path(os.path.expanduser(raw)).resolve()


def settings(data, cfg=None):
    """Config plus the dashboard overrides in settings.json."""
    cfg = dict(cfg or read_config())
    try:
        s = json.loads((data / "settings.json").read_text(encoding="utf-8"))
        for k in ("philosophy", "lang", "top_n", "notify"):
            if k in s and s[k] not in (None, ""):
                cfg[k.upper() if k != "philosophy" else "PHILOSOPHY"] = str(s[k])
        if "avoid" in s:
            cfg["AVOID"] = ",".join(s.get("avoid") or [])
    except (OSError, ValueError):
        pass
    return cfg


# ---------- activity log ----------
def log(data, actor, action, detail="", file=""):
    """Append one line to activity.csv in the private folder."""
    p = Path(data) / "activity.csv"
    new = not p.exists()
    try:
        with open(p, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if new:
                w.writerow(ACTIVITY_HEAD)
            w.writerow([datetime.now().strftime("%Y-%m-%d %H:%M"), actor, action, detail[:300], file])
    except OSError:
        pass


# ---------- tracker ----------
class ConflictError(RuntimeError):
    """Raised when a shared file changed on disk since it was read."""


def file_fingerprint(path):
    p = Path(path)
    if not p.is_file():
        return ""
    return hashlib.sha256(p.read_bytes()).hexdigest()


def check_fingerprint(path, expected):
    if expected and file_fingerprint(path) != expected:
        raise ConflictError("%s changed on disk since it was read. Reload before saving." % Path(path).name)


def _lock_path(path):
    p = Path(path)
    return p.parent / (".%s.lock" % p.name)


_THREAD_LOCKS_GUARD = threading.Lock()
_THREAD_LOCKS = {}
_THREAD_LOCK_DEPTHS = {}


def _thread_lock_for(lp):
    key = str(lp.resolve())
    with _THREAD_LOCKS_GUARD:
        lk = _THREAD_LOCKS.get(key)
        if lk is None:
            lk = threading.RLock()
            _THREAD_LOCKS[key] = lk
        return key, lk


def _acquire_os_lock(f):
    if fcntl is not None:
        fcntl.flock(f.fileno(), fcntl.LOCK_EX)
        return
    if msvcrt is not None:
        f.seek(0, os.SEEK_END)
        if f.tell() == 0:
            f.write(b"0")
            f.flush()
        deadline = time.monotonic() + 60.0
        while True:
            try:
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_LOCK, 1)
                return
            except OSError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(0.05)


def _release_os_lock(f):
    if fcntl is not None:
        fcntl.flock(f.fileno(), fcntl.LOCK_UN)
        return
    if msvcrt is not None:
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)


@contextlib.contextmanager
def locked_file(path):
    """Acquire an exclusive cross-process and cross-thread lock for `path`.

    Uses a sibling `.<name>.lock` file that is never deleted after use so all
    processes lock the same inode. Uses fcntl.flock on POSIX, msvcrt.locking
    on Windows, and a per-path threading.RLock for in-process serialization.
    """
    lp = _lock_path(path)
    lp.parent.mkdir(parents=True, exist_ok=True)
    key, tlock = _thread_lock_for(lp)
    with tlock:
        depth = _THREAD_LOCK_DEPTHS.get(key, 0)
        _THREAD_LOCK_DEPTHS[key] = depth + 1
        f = None
        try:
            if depth == 0:
                f = open(lp, "a+b")
                _acquire_os_lock(f)
            yield
        finally:
            _THREAD_LOCK_DEPTHS[key] = depth
            if f is not None:
                try:
                    _release_os_lock(f)
                finally:
                    f.close()


@contextlib.contextmanager
def try_locked_file(path):
    """Non-blocking variant of locked_file: yields True when the lock was taken,
    False when another process or thread already holds it. Never waits."""
    lp = _lock_path(path)
    lp.parent.mkdir(parents=True, exist_ok=True)
    key, tlock = _thread_lock_for(lp)
    if not tlock.acquire(blocking=False):
        yield False
        return
    f = None
    got = False
    try:
        if _THREAD_LOCK_DEPTHS.get(key, 0) > 0:
            # Re-entrant use from the thread that already holds it.
            yield True
            return
        f = open(lp, "a+b")
        try:
            if fcntl is not None:
                fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                got = True
            elif msvcrt is not None:
                f.seek(0, os.SEEK_END)
                if f.tell() == 0:
                    f.write(b"0")
                    f.flush()
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                got = True
        except OSError:
            got = False
        if not got:
            yield False
            return
        _THREAD_LOCK_DEPTHS[key] = 1
        try:
            yield True
        finally:
            _THREAD_LOCK_DEPTHS[key] = 0
            _release_os_lock(f)
    finally:
        if f is not None:
            f.close()
        tlock.release()


@contextlib.contextmanager
def locked_files(paths):
    """Acquire locks for multiple files in deterministic sorted path order."""
    seen = {}
    for p in paths:
        rp = str(Path(p).resolve())
        if rp not in seen:
            seen[rp] = Path(p)
    ordered = [seen[k] for k in sorted(seen.keys())]
    with contextlib.ExitStack() as stack:
        for p in ordered:
            stack.enter_context(locked_file(p))
        yield


def write_bytes_atomic(path, data):
    """Atomically replace `path` with `data` (bytes) using mkstemp + fsync + os.replace."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".hf-tmp-", suffix=".tmp", dir=str(p.parent))
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        if p.exists():
            try:
                os.chmod(tmp, os.stat(p).st_mode & 0o777)
            except OSError:
                pass
        for attempt in range(5):
            try:
                os.replace(tmp, p)
                break
            except PermissionError:
                if attempt == 4:
                    raise
                time.sleep(0.02 * (attempt + 1))
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def write_text_atomic(path, text):
    write_bytes_atomic(path, text.encode("utf-8"))


def atomic_update_bytes(path, data, expected_fp=None, expected_mtime_ms=None):
    """Lock `path`, verify expected fingerprint/mtime, and atomically write `data`."""
    p = Path(path)
    with locked_file(p):
        if expected_fp:
            check_fingerprint(p, expected_fp)
        if expected_mtime_ms and p.is_file():
            cur_mt = str(int(p.stat().st_mtime * 1000))
            if cur_mt != str(expected_mtime_ms):
                raise ConflictError("%s changed on disk since it was read. Reload before saving." % p.name)
        write_bytes_atomic(p, data)
        return file_fingerprint(p)


def locked_csv_transaction(path, mutate_fn, default_head=None, backup_tag=None):
    """Run a locked read-modify-write CSV transaction preserving existing columns."""
    p = Path(path)
    with locked_file(p):
        rows = read_csv(p)
        try:
            with open(p, newline="", encoding="utf-8-sig") as f:
                existing_head = next(csv.reader(f), [])
        except OSError:
            existing_head = []
        head = existing_head or list(default_head or [])
        new_rows, new_head, changed, meta = mutate_fn(rows, head)
        if changed:
            if backup_tag and p.is_file():
                dst = p.parent / ("%s.before-%s-%s%s" % (p.stem, backup_tag, date.today().isoformat(), p.suffix))
                if not dst.exists():
                    dst.write_bytes(p.read_bytes())
            write_csv(p, new_rows, new_head or head)
        return meta, file_fingerprint(p)


def read_csv(path):
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            return list(csv.DictReader(f))
    except OSError:
        return []


def write_csv(path, rows, head):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=head, extrasaction="ignore", lineterminator="\n")
    w.writeheader()
    for r in rows:
        w.writerow({k: r.get(k, "") for k in head})
    write_text_atomic(path, buf.getvalue())


def tracker_head(path):
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            head = next(csv.reader(f), [])
    except OSError:
        head = []
    out = list(head) or list(TRACKER_HEAD)
    for c in TRACKER_HEAD:
        if c not in out:
            out.append(c)
    return out


def backup_tracker(data, tag):
    src = Path(data) / "tracker.csv"
    if not src.exists():
        return None
    dst = Path(data) / ("tracker.before-%s-%s.csv" % (tag, date.today().isoformat()))
    if not dst.exists():
        dst.write_bytes(src.read_bytes())
    return dst


def is_dream(row):
    return str(row.get("dream") or "").strip().lower() in ("1", "true", "yes")


def norm(s):
    return re.sub(r"[^a-z0-9]+", " ", str(s or "").lower()).strip()


def company_matches(a, b):
    na, nb = norm(a), norm(b)
    if na and na == nb:
        return True
    ca, cb = re.sub(r"[^a-z0-9]+", "", str(a or "").lower()), re.sub(r"[^a-z0-9]+", "", str(b or "").lower())
    return len(ca) >= 3 and len(cb) >= 3 and (ca in cb or cb in ca)


def parse_date(s):
    try:
        return datetime.strptime(str(s)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def is_milestone_flag(v):
    return str(v or "").strip().lower() in ("1", "true", "yes")


def is_iso_date(v):
    return bool(re.match(r"^\d{4}-\d{2}-\d{2}$", str(v or "").strip()))


def is_applied_record(row):
    if not row:
        return False
    if str(row.get("date_applied") or "").strip():
        return True
    st = str(row.get("status") or "").strip().lower()
    return (
        st in (
            "applied", "submitted", "waiting", "follow-up", "follow up", "followup",
            "screen", "screening", "interview", "interviewing", "offer",
        )
        or st.startswith("in conversation")
    )


def reached_offer(row):
    if not row:
        return False
    if is_milestone_flag(row.get("reached_offer")) or is_iso_date(row.get("date_offer")):
        return True
    st = str(row.get("status") or "").strip().lower()
    out = str(row.get("outcome") or "").strip().lower()
    return out == "offer" or st == "offer"


def reached_interview(row):
    if not row:
        return False
    if reached_offer(row):
        return True
    if is_milestone_flag(row.get("reached_interview")) or is_iso_date(row.get("date_interview")):
        return True
    st = str(row.get("status") or "").strip().lower()
    out = str(row.get("outcome") or "").strip().lower()
    return out == "interview" or st in ("interview", "screen") or st.startswith("in conversation")


def reached_response(row):
    if not row:
        return False
    if reached_interview(row):
        return True
    if is_milestone_flag(row.get("reached_response")) or is_iso_date(row.get("date_responded")):
        return True
    out = str(row.get("outcome") or "").strip().lower()
    return bool(out and out != "no-response")


def is_inbound_opportunity(row):
    if not row:
        return False
    return (not is_applied_record(row)) and (reached_response(row) or reached_interview(row) or reached_offer(row))


def latch_milestones(row, event_date=None):
    """Additively latch cumulative milestones on a tracker row without overwriting existing ones."""
    if not isinstance(row, dict):
        return row
    ev = str(event_date or "").strip()
    dt = ev if is_iso_date(ev) else (str(row.get("date_outcome") or "").strip() if is_iso_date(row.get("date_outcome")) else "")
    st = str(row.get("status") or "").strip().lower()
    out = str(row.get("outcome") or "").strip().lower()

    if out == "offer" or st == "offer":
        row["reached_offer"] = "1"
        if not str(row.get("date_offer") or "").strip() and dt:
            row["date_offer"] = dt
        row["reached_interview"] = "1"
        row["reached_response"] = "1"
    elif out == "interview" or st in ("interview", "screen") or st.startswith("in conversation"):
        row["reached_interview"] = "1"
        if not str(row.get("date_interview") or "").strip() and dt:
            row["date_interview"] = dt
        row["reached_response"] = "1"
        if not str(row.get("date_responded") or "").strip() and dt:
            row["date_responded"] = dt
    elif out and out != "no-response":
        row["reached_response"] = "1"
        if not str(row.get("date_responded") or "").strip() and dt:
            row["date_responded"] = dt
    return row


# ---------- a small YAML reader ----------
def load_yaml(path):
    """Read profile.yml. Uses PyYAML when installed, else a small reader that
    covers the layout of templates/profile.example.yml (maps, lists, inline
    [a, b] lists and {k: v} maps, comments)."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError:
        return {}
    try:
        import yaml  # type: ignore
        return yaml.safe_load(text) or {}
    except ImportError:
        pass
    except Exception:
        return {}
    return _mini_yaml(text)


def _scalar(v):
    v = v.strip()
    if not v:
        return ""
    if v[0] in "\"'" and v[-1:] == v[0]:
        return v[1:-1]
    if v.startswith("[") and v.endswith("]"):
        inner = v[1:-1].strip()
        return [_scalar(x) for x in _split(inner)] if inner else []
    if v.startswith("{") and v.endswith("}"):
        out = {}
        for part in _split(v[1:-1]):
            if ":" in part:
                k, x = part.split(":", 1)
                out[k.strip()] = _scalar(x)
        return out
    low = v.lower()
    if low in ("true", "yes"):
        return True
    if low in ("false", "no"):
        return False
    if low in ("null", "~"):
        return None
    try:
        return float(v) if "." in v else int(v)
    except ValueError:
        return v


def _split(s):
    out, depth, cur, q = [], 0, "", None
    for ch in s:
        if q:
            cur += ch
            if ch == q:
                q = None
            continue
        if ch in "\"'":
            q = ch
        elif ch in "[{":
            depth += 1
        elif ch in "]}":
            depth -= 1
        if ch == "," and depth == 0:
            out.append(cur)
            cur = ""
        else:
            cur += ch
    if cur.strip():
        out.append(cur)
    return out


def _strip_comment(line):
    q = None
    for i, ch in enumerate(line):
        if q:
            if ch == q:
                q = None
        elif ch in "\"'":
            q = ch
        elif ch == "#" and (i == 0 or line[i - 1] in " \t"):
            return line[:i].rstrip()
    return line.rstrip()


def _mini_yaml(text):
    lines = []
    for raw in text.splitlines():
        s = _strip_comment(raw)
        if s.strip():
            lines.append((len(s) - len(s.lstrip(" ")), s.strip()))

    def block(i, indent):
        if i < len(lines) and lines[i][1].startswith("- "):
            out = []
            while i < len(lines) and lines[i][0] == indent and lines[i][1].startswith("- "):
                out.append(_scalar(lines[i][1][2:]))
                i += 1
            return out, i
        out = {}
        while i < len(lines) and lines[i][0] == indent:
            s = lines[i][1]
            if ":" not in s:
                i += 1
                continue
            k, v = s.split(":", 1)
            i += 1
            if v.strip():
                out[k.strip()] = _scalar(v)
            elif i < len(lines) and lines[i][0] > indent:
                out[k.strip()], i = block(i, lines[i][0])
            elif i < len(lines) and lines[i][0] == indent and lines[i][1].startswith("- "):
                out[k.strip()], i = block(i, indent)
            else:
                out[k.strip()] = None
        return out, i

    return block(0, lines[0][0])[0] if lines else {}


def say(*a):
    try:
        print(*a)
        sys.stdout.flush()
    except BrokenPipeError:
        pass
