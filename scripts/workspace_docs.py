#!/usr/bin/env python3
"""Safe workspace document listing and reading for Hireframe.
Standard library only, Python 3.8+.

Exposes only allowlisted workspace documents (single root profile/context files
and cv/, reports/, stories/ up to depth 2). Never exposes secrets, browser
profiles, tasks.json, or paths escaping data_dir.
"""
import mimetypes
import os
from datetime import datetime
from pathlib import Path

ROOT_ALLOWLIST = {
    "career-context.md": "profile",
    "career-vault.md": "profile",
    "profile.yml": "profile",
    "hooks.csv": "portfolio",
    "sources.csv": "workspace",
    "today.json": "opportunities",
    "shortlist.csv": "opportunities",
}

SUBDIR_ALLOWLIST = {
    "cv": "cv",
    "reports": "reports",
    "stories": "stories",
}

ALLOWED_EXTENSIONS = {
    ".md",
    ".txt",
    ".json",
    ".csv",
    ".yml",
    ".yaml",
    ".pdf",
    ".html",
}

BINARY_EXTENSIONS = {".pdf"}

SENSITIVE_SUBSTRINGS = (
    "browser-profile",
    "secrets",
    "tasks.json",
    ".env",
    "cookie",
    "token",
    "password",
    "credential",
    "private_key",
)

CONTENT_TYPES = {
    ".md": "text/markdown; charset=utf-8",
    ".txt": "text/plain; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".csv": "text/csv; charset=utf-8",
    ".yml": "text/yaml; charset=utf-8",
    ".yaml": "text/yaml; charset=utf-8",
    ".html": "text/plain; charset=utf-8",
    ".pdf": "application/pdf",
}

CATEGORY_ORDER = {
    "cv": 0,
    "profile": 1,
    "portfolio": 2,
    "stories": 3,
    "reports": 4,
    "opportunities": 5,
    "workspace": 6,
}


def _is_sensitive_name(rel_posix):
    low = rel_posix.lower()
    return any(s in low for s in SENSITIVE_SUBSTRINGS)


def _categorize(rel_posix):
    if rel_posix in ROOT_ALLOWLIST:
        return ROOT_ALLOWLIST[rel_posix]
    top = rel_posix.split("/", 1)[0]
    return SUBDIR_ALLOWLIST.get(top, "workspace")


def _fmt_mtime(stat_res):
    return datetime.fromtimestamp(stat_res.st_mtime).strftime("%Y-%m-%d %H:%M:%S")


def resolve_safe_doc(data_dir, rel_path):
    """Resolve a workspace document path strictly within allowlisted locations."""
    if not rel_path or not isinstance(rel_path, str):
        raise PermissionError("Missing document path.")
    raw = rel_path.strip().replace("\\", "/")
    if not raw or raw.startswith("/") or "\x00" in raw:
        raise PermissionError("Invalid document path.")
    parts = [p for p in raw.split("/") if p]
    if not parts or any(p in (".", "..") for p in parts):
        raise PermissionError("Path traversal is not allowed.")
    norm_rel = "/".join(parts)
    if _is_sensitive_name(norm_rel):
        raise PermissionError("Access to sensitive path is blocked.")

    if len(parts) == 1:
        if norm_rel not in ROOT_ALLOWLIST:
            raise PermissionError("File is not in workspace document allowlist.")
    elif len(parts) <= 3:
        # Allowlisted subdir + up to 2 levels inside (subdir/file or subdir/sub/file)
        if parts[0] not in SUBDIR_ALLOWLIST:
            raise PermissionError("Directory is not in workspace document allowlist.")
    else:
        raise PermissionError("Document path exceeds maximum directory depth.")

    ext = Path(norm_rel).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise PermissionError("Unsupported document extension: %s" % (ext or "(none)"))

    root = Path(data_dir).resolve()
    candidate_raw = Path(data_dir) / norm_rel
    candidate = candidate_raw.resolve()
    try:
        common = os.path.commonpath([str(root), str(candidate)])
    except ValueError:
        raise PermissionError("Document path escapes workspace.")
    if common != str(root) or candidate == root:
        raise PermissionError("Document path escapes workspace.")
    if candidate_raw.is_symlink():
        # Resolved path must still be inside the allowed root/subdir
        rel_resolved = candidate.relative_to(root).as_posix()
        if _is_sensitive_name(rel_resolved):
            raise PermissionError("Symlink target is not allowed.")
        rparts = rel_resolved.split("/")
        if len(rparts) == 1 and rel_resolved not in ROOT_ALLOWLIST:
            raise PermissionError("Symlink target is not allowlisted.")
        if len(rparts) > 1 and rparts[0] not in SUBDIR_ALLOWLIST:
            raise PermissionError("Symlink target escapes allowlisted directory.")

    if not candidate.exists() or not candidate.is_file():
        raise FileNotFoundError("Document not found: %s" % norm_rel)
    return candidate


def _doc_entry(root_resolved, path_obj, rel_posix):
    st = path_obj.stat()
    ext = path_obj.suffix.lower()
    return {
        "id": rel_posix,
        "path": rel_posix,
        "name": path_obj.name,
        "category": _categorize(rel_posix),
        "ext": ext,
        "size": st.st_size,
        "updated_at": _fmt_mtime(st),
        "is_binary": ext in BINARY_EXTENSIONS,
        "_mtime": st.st_mtime,
    }


def list_documents(data_dir):
    """List allowlisted documents in the workspace."""
    root = Path(data_dir)
    if not root.is_dir():
        return {"ok": True, "documents": []}
    root_resolved = root.resolve()
    docs = []

    for fname in sorted(ROOT_ALLOWLIST.keys()):
        p = root / fname
        if p.is_file():
            try:
                resolved = resolve_safe_doc(data_dir, fname)
                docs.append(_doc_entry(root_resolved, resolved, fname))
            except (PermissionError, FileNotFoundError, OSError):
                continue

    for sub in sorted(SUBDIR_ALLOWLIST.keys()):
        sub_dir = root / sub
        if not sub_dir.is_dir():
            continue
        try:
            for item in sub_dir.iterdir():
                if item.name.startswith("."):
                    continue
                if item.is_file():
                    rel = "%s/%s" % (sub, item.name)
                    try:
                        resolved = resolve_safe_doc(data_dir, rel)
                        docs.append(_doc_entry(root_resolved, resolved, rel))
                    except (PermissionError, FileNotFoundError, OSError):
                        continue
                elif item.is_dir():
                    for child in item.iterdir():
                        if child.name.startswith(".") or not child.is_file():
                            continue
                        rel = "%s/%s/%s" % (sub, item.name, child.name)
                        try:
                            resolved = resolve_safe_doc(data_dir, rel)
                            docs.append(_doc_entry(root_resolved, resolved, rel))
                        except (PermissionError, FileNotFoundError, OSError):
                            continue
        except OSError:
            continue

    docs.sort(key=lambda d: (CATEGORY_ORDER.get(d["category"], 99), -d["_mtime"], d["name"].lower()))
    for d in docs:
        d.pop("_mtime", None)
    return {"ok": True, "documents": docs}


def read_document(data_dir, rel_path, max_bytes=262144):
    """Read a workspace document safely for viewing."""
    resolved = resolve_safe_doc(data_dir, rel_path)
    norm_rel = rel_path.strip().replace("\\", "/")
    st = resolved.stat()
    ext = resolved.suffix.lower()
    is_bin = ext in BINARY_EXTENSIONS
    truncated = False
    content = ""
    if not is_bin:
        raw = resolved.read_bytes()
        if len(raw) > max_bytes:
            raw = raw[:max_bytes]
            truncated = True
        content = raw.decode("utf-8", errors="replace")
    return {
        "ok": True,
        "path": norm_rel,
        "name": resolved.name,
        "category": _categorize(norm_rel),
        "ext": ext,
        "size": st.st_size,
        "truncated": truncated,
        "content": content,
        "updated_at": _fmt_mtime(st),
        "is_binary": is_bin,
    }


def read_document_bytes(data_dir, rel_path, max_bytes=10 * 1024 * 1024):
    """Read raw bytes and content type for a workspace document (e.g., PDF)."""
    resolved = resolve_safe_doc(data_dir, rel_path)
    size = resolved.stat().st_size
    if size > max_bytes:
        raise ValueError("Document exceeds maximum allowed size (%d bytes)." % max_bytes)
    ext = resolved.suffix.lower()
    ctype = CONTENT_TYPES.get(ext) or mimetypes.guess_type(str(resolved))[0] or "application/octet-stream"
    return resolved.read_bytes(), ctype, resolved.name
