#!/usr/bin/env python3
"""Safe, locked CLI interface for canonical tracker.csv mutations. Standard library only, Python 3.8+.

Exit codes:
  0 = success
  1 = validation / not found / duplicate error
  2 = conflict (expected fingerprint mismatch)
  3 = ambiguous match (multiple rows matched without --row-index)
"""
import argparse
import csv
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hfcore  # noqa: E402


def _read_head(path):
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            head = next(csv.reader(f), [])
    except OSError:
        head = []
    return head or list(hfcore.TRACKER_HEAD)


def _out(obj, code=0):
    print(json.dumps(obj, ensure_ascii=False))
    return code


def cmd_fingerprint(data_dir):
    tp = Path(data_dir) / "tracker.csv"
    rows = hfcore.read_csv(tp)
    head = _read_head(tp) if tp.is_file() else []
    return _out({
        "ok": True,
        "exists": tp.is_file(),
        "fingerprint": hfcore.file_fingerprint(tp),
        "rows": len(rows),
        "columns": head,
    })


def cmd_add(args):
    data = Path(args.data_dir)
    tp = data / "tracker.csv"
    company = (args.company or "").strip()
    role = (args.role or "").strip()
    if not company or not role:
        return _out({"ok": False, "error": "--company and --role are required."}, 1)

    with hfcore.locked_file(tp):
        if args.expected_fingerprint:
            try:
                hfcore.check_fingerprint(tp, args.expected_fingerprint)
            except hfcore.ConflictError as e:
                return _out({"ok": False, "conflict": True, "error": str(e)}, 2)

        rows = hfcore.read_csv(tp)
        head = _read_head(tp)
        key = (hfcore.norm(company), hfcore.norm(role))
        if not args.allow_duplicate:
            for r in rows:
                if (hfcore.norm(r.get("company")), hfcore.norm(r.get("role"))) == key:
                    return _out({
                        "ok": False,
                        "duplicate": True,
                        "error": "Listing already exists for company=%r role=%r. Use 'update' or pass --allow-duplicate." % (company, role),
                    }, 1)

        new_row = {h: "" for h in head}
        new_row["date_found"] = args.date_found or date.today().isoformat()
        new_row["company"] = company
        new_row["role"] = role
        for col, val in (
            ("source", args.source),
            ("score", args.score),
            ("gate_result", args.gate_result),
            ("status", args.status or "new"),
            ("notes", args.notes),
            ("url", args.url),
            ("domain", args.domain),
            ("skill", args.skill),
            ("level", args.level),
            ("evidence", args.evidence),
            ("terms", args.terms),
            ("cv_version", args.cv_version),
        ):
            if val is not None and col in new_row:
                new_row[col] = str(val)

        if tp.is_file():
            hfcore.backup_tracker(data, args.actor or "cli")
        hfcore.write_csv(tp, rows + [new_row], head)
        hfcore.log(data, args.actor or "cli", "tracker add", "%s — %s (%s)" % (company, role, new_row.get("status", "new")), "tracker.csv")
        return _out({
            "ok": True,
            "action": "add",
            "rows": len(rows) + 1,
            "fingerprint": hfcore.file_fingerprint(tp),
        })


def cmd_update(args):
    data = Path(args.data_dir)
    tp = data / "tracker.csv"
    if not tp.is_file():
        return _out({"ok": False, "error": "tracker.csv does not exist."}, 1)

    company = (args.company or "").strip()
    role = (args.role or "").strip()
    if not company or not role:
        return _out({"ok": False, "error": "--company and --role are required."}, 1)

    with hfcore.locked_file(tp):
        if args.expected_fingerprint:
            try:
                hfcore.check_fingerprint(tp, args.expected_fingerprint)
            except hfcore.ConflictError as e:
                return _out({"ok": False, "conflict": True, "error": str(e)}, 2)

        rows = hfcore.read_csv(tp)
        head = _read_head(tp)
        key = (hfcore.norm(company), hfcore.norm(role))
        matches = [i for i, r in enumerate(rows) if (hfcore.norm(r.get("company")), hfcore.norm(r.get("role"))) == key]

        if not matches:
            return _out({"ok": False, "error": "No matching row found for company=%r role=%r." % (company, role)}, 1)

        if len(matches) > 1:
            if args.row_index is None:
                return _out({
                    "ok": False,
                    "ambiguous": True,
                    "matches": len(matches),
                    "row_indices": [m + 1 for m in matches],
                    "error": "Ambiguous match (%d rows). Pass --row-index to disambiguate." % len(matches),
                }, 3)
            idx = args.row_index - 1
            if idx not in matches:
                return _out({"ok": False, "error": "--row-index %d does not match any candidate row." % args.row_index}, 1)
            target_idx = idx
        else:
            target_idx = matches[0]

        row = rows[target_idx]
        updates = {
            "status": args.status,
            "score": args.score,
            "gate_result": args.gate_result,
            "date_applied": args.date_applied,
            "date_outcome": args.date_outcome,
            "outcome": args.outcome,
            "notes": args.notes,
            "domain": args.domain,
            "skill": args.skill,
            "level": args.level,
            "evidence": args.evidence,
            "terms": args.terms,
            "url": args.url,
            "cv_version": args.cv_version,
            "reached_response": args.reached_response,
            "date_responded": args.date_responded,
            "reached_interview": args.reached_interview,
            "date_interview": args.date_interview,
            "reached_offer": args.reached_offer,
            "date_offer": args.date_offer,
        }
        changed_cols = []
        for col, val in updates.items():
            if val is not None:
                if col not in head:
                    head.append(col)
                row[col] = str(val)
                changed_cols.append(col)
        if args.append_note:
            cur_note = (row.get("notes") or "").strip()
            row["notes"] = (cur_note + "; " + args.append_note).strip("; ") if cur_note else args.append_note
            if "notes" not in changed_cols:
                changed_cols.append("notes")

        if not changed_cols:
            return _out({"ok": False, "error": "No update fields provided."}, 1)

        explicit_ms = {k for k in hfcore.MILESTONE_COLS if updates.get(k) is not None}
        before_ms = {k: row.get(k, "") for k in hfcore.MILESTONE_COLS}
        hfcore.latch_milestones(row, event_date=args.date_outcome)
        for col in hfcore.MILESTONE_COLS:
            if col in explicit_ms:
                row[col] = str(updates[col])
            elif row.get(col) != before_ms.get(col) and row.get(col):
                if col not in head:
                    head.append(col)
                if col not in changed_cols:
                    changed_cols.append(col)

        hfcore.backup_tracker(data, args.actor or "cli")
        hfcore.write_csv(tp, rows, head)
        hfcore.log(data, args.actor or "cli", "tracker update", "%s — %s (%s)" % (company, role, ",".join(changed_cols)), "tracker.csv")
        return _out({
            "ok": True,
            "action": "update",
            "row_index": target_idx + 1,
            "updated_columns": changed_cols,
            "fingerprint": hfcore.file_fingerprint(tp),
        })


def main(argv=None):
    ap = argparse.ArgumentParser(description="Safe locked CLI for canonical tracker.csv")
    sub = ap.add_subparsers(dest="action")

    p_fp = sub.add_parser("fingerprint")
    p_fp.add_argument("--data", dest="data_dir")

    p_add = sub.add_parser("add")
    p_add.add_argument("--data", dest="data_dir")
    p_add.add_argument("--company", required=True)
    p_add.add_argument("--role", required=True)
    p_add.add_argument("--source")
    p_add.add_argument("--score")
    p_add.add_argument("--gate-result")
    p_add.add_argument("--status", default="new")
    p_add.add_argument("--date-found")
    p_add.add_argument("--notes")
    p_add.add_argument("--url")
    p_add.add_argument("--domain")
    p_add.add_argument("--skill")
    p_add.add_argument("--level")
    p_add.add_argument("--evidence")
    p_add.add_argument("--terms")
    p_add.add_argument("--cv-version")
    p_add.add_argument("--expected-fingerprint")
    p_add.add_argument("--allow-duplicate", action="store_true")
    p_add.add_argument("--actor", default="claude")

    p_upd = sub.add_parser("update")
    p_upd.add_argument("--data", dest="data_dir")
    p_upd.add_argument("--company", required=True)
    p_upd.add_argument("--role", required=True)
    p_upd.add_argument("--row-index", type=int)
    p_upd.add_argument("--status")
    p_upd.add_argument("--score")
    p_upd.add_argument("--gate-result")
    p_upd.add_argument("--date-applied")
    p_upd.add_argument("--date-outcome")
    p_upd.add_argument("--outcome")
    p_upd.add_argument("--notes")
    p_upd.add_argument("--append-note")
    p_upd.add_argument("--url")
    p_upd.add_argument("--domain")
    p_upd.add_argument("--skill")
    p_upd.add_argument("--level")
    p_upd.add_argument("--evidence")
    p_upd.add_argument("--terms")
    p_upd.add_argument("--cv-version")
    p_upd.add_argument("--reached-response")
    p_upd.add_argument("--date-responded")
    p_upd.add_argument("--reached-interview")
    p_upd.add_argument("--date-interview")
    p_upd.add_argument("--reached-offer")
    p_upd.add_argument("--date-offer")
    p_upd.add_argument("--expected-fingerprint")
    p_upd.add_argument("--actor", default="claude")

    args = ap.parse_args(argv)
    if not args.action:
        ap.print_help()
        return 1
    args.data_dir = str(hfcore.data_dir(getattr(args, "data_dir", None)))
    if args.action == "fingerprint":
        return cmd_fingerprint(args.data_dir)
    if args.action == "add":
        return cmd_add(args)
    if args.action == "update":
        return cmd_update(args)
    return 1


if __name__ == "__main__":
    sys.exit(main())
