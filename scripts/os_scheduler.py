#!/usr/bin/env python3
"""OS-level scheduling for the autonomous daily engine.

One schedule per workspace (DEV and LIVE never share a unit). The scheduled job runs
exactly what a person runs by hand:

    hireframe daily --engine --scheduled --data <workspace>

macOS: launchd agent. Windows: Task Scheduler (XML, so it can catch up after sleep and
wait for the network). Linux: systemd user timer, with cron as a documented fallback.

A schedule is reported active only when the operating system confirms it (launchctl
print, schtasks /Query, systemctl is-enabled, crontab -l). Writing a file is not enough.

Every OS call goes through an injectable runner and every path derives from an injectable
home, so tests can exercise the real install/inspect/remove logic without touching the
person's real scheduler. Standard library only, Python 3.8+.
"""
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path
from xml.sax.saxutils import escape

import hfcore

REPO = Path(__file__).resolve().parent.parent
LEGACY_LABEL = "com.hireframe.daily"
FREQUENCIES = ("daily", "weekdays")
CONFIG_NAME = "os-schedule.json"


class SchedulerError(RuntimeError):
    pass


# ---------------------------------------------------------------- naming and config
def workspace_tag(data_dir):
    return hashlib.sha1(str(Path(data_dir).resolve()).encode("utf-8")).hexdigest()[:8]


def label_for(data_dir):
    return "%s.%s" % (LEGACY_LABEL, workspace_tag(data_dir))


def task_name_for(data_dir):
    return "hireframe-daily-%s" % workspace_tag(data_dir)


def config_path(data_dir):
    return Path(data_dir) / CONFIG_NAME


def load_config(data_dir):
    try:
        c = json.loads(config_path(data_dir).read_text(encoding="utf-8"))
        return c if isinstance(c, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_config(data_dir, cfg):
    hfcore.write_text_atomic(config_path(data_dir), json.dumps(cfg, indent=2, ensure_ascii=False) + "\n")


def parse_time(value):
    m = re.fullmatch(r"\s*(\d{1,2}):(\d{2})\s*", str(value or ""))
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        raise SchedulerError("Time must be HH:MM (24 hour), got %r." % (value,))
    return int(m.group(1)), int(m.group(2))


def compute_next_run(time_str, frequency="daily", now=None):
    h, m = parse_time(time_str)
    now = now or datetime.now()
    cand = now.replace(hour=h, minute=m, second=0, microsecond=0)
    if cand <= now:
        cand += timedelta(days=1)
    if frequency == "weekdays":
        while cand.weekday() >= 5:
            cand += timedelta(days=1)
    return cand.strftime("%Y-%m-%d %H:%M")


def next_run_hint(data_dir):
    """Cheap, no OS call: the next run implied by the saved schedule (None when off)."""
    c = load_config(data_dir)
    if not c.get("enabled"):
        return None
    try:
        return compute_next_run(c.get("time", "08:30"), c.get("frequency", "daily"))
    except SchedulerError:
        return None


def command_for(data_dir, py=None, script=None):
    py = py or sys.executable or "python3"
    script = script or str(REPO / "scripts" / "hireframe.py")
    return [py, script, "daily", "--engine", "--scheduled", "--data", str(Path(data_dir).resolve())]


# ---------------------------------------------------------------- unit generators (pure)
def _plist_days(frequency):
    return [1, 2, 3, 4, 5] if frequency == "weekdays" else [None]


def render_plist(label, command, hour, minute, frequency, log_path, path_env):
    entries = []
    for d in _plist_days(frequency):
        wd = "<key>Weekday</key><integer>%d</integer>" % d if d else ""
        entries.append("    <dict>%s<key>Hour</key><integer>%d</integer><key>Minute</key><integer>%d</integer></dict>" % (wd, hour, minute))
    args = "".join("<string>%s</string>" % escape(a) for a in command)
    return """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>%s</string>
  <key>ProgramArguments</key><array>%s</array>
  <key>StartCalendarInterval</key><array>
%s
  </array>
  <key>EnvironmentVariables</key><dict><key>PATH</key><string>%s</string></dict>
  <key>StandardOutPath</key><string>%s</string>
  <key>StandardErrorPath</key><string>%s</string>
</dict></plist>
""" % (escape(label), args, "\n".join(entries), escape(path_env), escape(log_path), escape(log_path))


def render_windows_task_xml(command, hour, minute, frequency, start_date=None):
    start = (start_date or datetime.now()).strftime("%Y-%m-%d") + "T%02d:%02d:00" % (hour, minute)
    if frequency == "weekdays":
        sched = ("<ScheduleByWeek><DaysOfWeek><Monday/><Tuesday/><Wednesday/><Thursday/><Friday/></DaysOfWeek>"
                 "<WeeksInterval>1</WeeksInterval></ScheduleByWeek>")
    else:
        sched = "<ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay>"
    exe = command[0]
    arg_str = " ".join('"%s"' % a for a in command[1:])
    return """<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>Hireframe autonomous daily job-search run</Description></RegistrationInfo>
  <Triggers><CalendarTrigger><StartBoundary>%s</StartBoundary><Enabled>true</Enabled>%s</CalendarTrigger></Triggers>
  <Principals><Principal id="Author"><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>true</RunOnlyIfNetworkAvailable>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <ExecutionTimeLimit>PT2H</ExecutionTimeLimit>
    <Enabled>true</Enabled>
  </Settings>
  <Actions Context="Author"><Exec><Command>%s</Command><Arguments>%s</Arguments></Exec></Actions>
</Task>
""" % (start, sched, escape(exe), escape(arg_str))


def _sd_quote(a):
    return '"%s"' % a.replace("\\", "\\\\").replace('"', '\\"')


def render_systemd(command, hour, minute, frequency, log_path):
    service = ("[Unit]\nDescription=Hireframe autonomous daily job-search run\nWants=network-online.target\nAfter=network-online.target\n\n"
               "[Service]\nType=oneshot\nExecStart=%s\nStandardOutput=append:%s\nStandardError=append:%s\n"
               % (" ".join(_sd_quote(a) for a in command), log_path, log_path))
    days = "Mon..Fri " if frequency == "weekdays" else ""
    timer = ("[Unit]\nDescription=Hireframe daily run timer\n\n[Timer]\nOnCalendar=%s*-*-* %02d:%02d:00\n"
             "Persistent=true\nRandomizedDelaySec=60\n\n[Install]\nWantedBy=timers.target\n" % (days, hour, minute))
    return service, timer


def render_cron_line(command, hour, minute, frequency, log_path, tag):
    dow = "1-5" if frequency == "weekdays" else "*"
    cmd = " ".join('"%s"' % a for a in command)
    return '%d %d * * %s %s >> "%s" 2>&1 # %s' % (minute, hour, dow, cmd, log_path, tag)


# ---------------------------------------------------------------- the scheduler
def _default_runner(argv, input_text=None):
    try:
        r = subprocess.run(argv, input=input_text, capture_output=True, text=True, timeout=30)
        return r.returncode, r.stdout or "", r.stderr or ""
    except FileNotFoundError:
        return 127, "", "%s: command not found" % argv[0]
    except subprocess.TimeoutExpired:
        return 124, "", "%s timed out" % argv[0]


class OSScheduler:
    def __init__(self, data_dir, system=None, home=None, runner=None, uid=None, py=None, script=None, has=None):
        self.data = Path(data_dir).resolve()
        self.system = system or platform.system()
        self.home = Path(home) if home else Path.home()
        self.run = runner or _default_runner
        self.uid = uid if uid is not None else (os.getuid() if hasattr(os, "getuid") else 0)
        self.py = py
        self.script = script
        self.has = has or shutil.which
        self.label = label_for(self.data)
        self.task = task_name_for(self.data)
        self.log_path = str(self.data / "logs" / "daily.log")

    # -- paths
    @property
    def plist_path(self):
        return self.home / "Library" / "LaunchAgents" / (self.label + ".plist")

    @property
    def systemd_dir(self):
        return self.home / ".config" / "systemd" / "user"

    def backend(self):
        if self.system == "Darwin":
            return "launchd"
        if self.system == "Windows":
            return "task-scheduler"
        if self.has("systemctl"):
            rc, _, _ = self.run(["systemctl", "--user", "show-environment"])
            if rc == 0:
                return "systemd"
        if self.has("crontab"):
            return "cron"
        return "none"

    # -- install
    def install(self, time_str="08:30", frequency="daily"):
        if frequency not in FREQUENCIES:
            raise SchedulerError("Frequency must be one of: %s." % ", ".join(FREQUENCIES))
        hour, minute = parse_time(time_str)
        be = self.backend()
        if be == "none":
            raise SchedulerError("No supported scheduler found (launchd, Task Scheduler, systemd or cron). Run `hireframe daily --engine` yourself.")
        (self.data / "logs").mkdir(parents=True, exist_ok=True)
        command = command_for(self.data, self.py, self.script)
        problems = []
        self._remove_legacy()
        if be == "launchd":
            path_env = os.pathsep.join([str(self.home / ".local" / "bin"), "/opt/homebrew/bin", "/usr/local/bin", "/usr/bin", "/bin"])
            self.plist_path.parent.mkdir(parents=True, exist_ok=True)
            hfcore.write_text_atomic(self.plist_path, render_plist(self.label, command, hour, minute, frequency, self.log_path, path_env))
            dom = "gui/%d" % self.uid
            self.run(["launchctl", "bootout", dom + "/" + self.label])
            rc, out, err = self.run(["launchctl", "bootstrap", dom, str(self.plist_path)])
            if rc != 0:
                rc2, out2, err2 = self.run(["launchctl", "load", "-w", str(self.plist_path)])
                if rc2 != 0:
                    problems.append("launchctl bootstrap failed: %s" % (err or out or err2 or out2).strip()[:200])
        elif be == "task-scheduler":
            xml_path = self.data / "logs" / (self.task + ".xml")
            xml_path.write_bytes(render_windows_task_xml(command, hour, minute, frequency).encode("utf-16"))
            rc, out, err = self.run(["schtasks", "/Create", "/TN", self.task, "/XML", str(xml_path), "/F"])
            if rc != 0:
                problems.append("schtasks /Create failed: %s" % (err or out).strip()[:200])
        elif be == "systemd":
            service, timer = render_systemd(command, hour, minute, frequency, self.log_path)
            self.systemd_dir.mkdir(parents=True, exist_ok=True)
            hfcore.write_text_atomic(self.systemd_dir / (self.task + ".service"), service)
            hfcore.write_text_atomic(self.systemd_dir / (self.task + ".timer"), timer)
            self.run(["systemctl", "--user", "daemon-reload"])
            rc, out, err = self.run(["systemctl", "--user", "enable", "--now", self.task + ".timer"])
            if rc != 0:
                problems.append("systemctl enable failed: %s" % (err or out).strip()[:200])
        else:
            cur = self.run(["crontab", "-l"])[1]
            tag = "# " + self.task
            lines = [l for l in cur.splitlines() if tag not in l]
            lines.append(render_cron_line(command, hour, minute, frequency, self.log_path, self.task))
            rc, out, err = self.run(["crontab", "-"], "\n".join(lines) + "\n")
            if rc != 0:
                problems.append("crontab update failed: %s" % (err or out).strip()[:200])

        cfg = {"enabled": False, "time": "%02d:%02d" % (hour, minute), "frequency": frequency, "backend": be,
               "workspace": str(self.data), "label": self.label if be == "launchd" else self.task,
               "command": command, "log_path": self.log_path, "installed_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
        _save_config(self.data, cfg)
        st = self.status()
        if st["active"] and not problems:
            cfg["enabled"] = True
            _save_config(self.data, cfg)
            hfcore.log(self.data, "scheduler", "OS schedule installed", "%s at %s (%s)" % (be, cfg["time"], frequency))
            st = self.status()
        else:
            st["diagnostics"] = problems + st.get("diagnostics", [])
            hfcore.log(self.data, "scheduler", "OS schedule NOT confirmed", "; ".join(st["diagnostics"])[:200])
        return st

    # -- inspect
    def status(self):
        cfg = load_config(self.data)
        be = self.backend()
        st = {"backend": be, "workspace": str(self.data), "configured": bool(cfg), "enabled": bool(cfg.get("enabled")),
              "time": cfg.get("time", ""), "frequency": cfg.get("frequency", ""), "installed": False, "active": False,
              "confirmed_by": "", "next_run": "", "next_run_source": "", "os_last_result": "", "log_path": self.log_path,
              "diagnostics": [], "command": cfg.get("command") or command_for(self.data, self.py, self.script)}
        if be == "launchd":
            st["installed"] = self.plist_path.exists()
            rc, out, err = self.run(["launchctl", "print", "gui/%d/%s" % (self.uid, self.label)])
            st["active"] = st["installed"] and rc == 0
            st["confirmed_by"] = "launchctl print"
            if rc == 0:
                m = re.search(r"last exit (?:code|status) = (-?\d+)", out)
                if m:
                    st["os_last_result"] = m.group(1)
            elif st["installed"]:
                st["diagnostics"].append("Plist exists but launchd has not loaded it: %s" % (err or out).strip()[:160])
        elif be == "task-scheduler":
            rc, out, err = self.run(["schtasks", "/Query", "/TN", self.task, "/V", "/FO", "LIST"])
            st["installed"] = st["active"] = rc == 0
            st["confirmed_by"] = "schtasks /Query"
            if rc == 0:
                for key, field in (("Next Run Time", "next_run"), ("Last Result", "os_last_result")):
                    m = re.search(r"^\s*%s:\s*(.+)$" % key, out, re.M)
                    if m:
                        st[field] = m.group(1).strip()
                        if field == "next_run":
                            st["next_run_source"] = "os"
                if re.search(r"Scheduled Task State:\s*Disabled", out):
                    st["active"] = False
                    st["diagnostics"].append("The task exists but is disabled in Task Scheduler.")
        elif be == "systemd":
            st["installed"] = (self.systemd_dir / (self.task + ".timer")).exists()
            rc, out, err = self.run(["systemctl", "--user", "is-enabled", self.task + ".timer"])
            rc2, out2, _ = self.run(["systemctl", "--user", "is-active", self.task + ".timer"])
            st["active"] = st["installed"] and rc == 0 and out.strip() == "enabled" and out2.strip() == "active"
            st["confirmed_by"] = "systemctl is-enabled / is-active"
            rc3, out3, _ = self.run(["systemctl", "--user", "show", self.task + ".timer", "-p", "NextElapseUSecRealtime"])
            m = re.search(r"NextElapseUSecRealtime=(.+)", out3 or "")
            if rc3 == 0 and m and m.group(1).strip():
                st["next_run"] = m.group(1).strip()
                st["next_run_source"] = "os"
            if st["installed"] and not st["active"]:
                st["diagnostics"].append("Timer file exists but systemd reports it %s / %s." % (out.strip() or "?", out2.strip() or "?"))
        elif be == "cron":
            rc, out, _ = self.run(["crontab", "-l"])
            st["installed"] = st["active"] = ("# " + self.task) in out
            st["confirmed_by"] = "crontab -l"
        else:
            st["diagnostics"].append("No supported scheduler found on this system.")
        if cfg.get("enabled") and not st["active"]:
            st["diagnostics"].append("Saved as enabled, but the operating system does not confirm it. Treat the schedule as OFF and reinstall.")
        if st["active"] and not st["next_run"]:
            try:
                st["next_run"] = compute_next_run(cfg.get("time", "08:30"), cfg.get("frequency", "daily"))
                st["next_run_source"] = "computed from the saved schedule (the OS does not report it)"
            except SchedulerError:
                pass
        st["last_event"] = self._last_event()
        return st

    def _last_event(self):
        p = self.data / "runs" / "schedule-events.jsonl"
        try:
            lines = p.read_text(encoding="utf-8").strip().splitlines()
            return json.loads(lines[-1]) if lines else None
        except (OSError, ValueError):
            return None

    # -- remove
    def remove(self):
        be = self.backend()
        if be == "launchd":
            self.run(["launchctl", "bootout", "gui/%d/%s" % (self.uid, self.label)])
            if self.plist_path.exists():
                self.plist_path.unlink()
        elif be == "task-scheduler":
            self.run(["schtasks", "/Delete", "/TN", self.task, "/F"])
        elif be == "systemd":
            self.run(["systemctl", "--user", "disable", "--now", self.task + ".timer"])
            for ext in (".timer", ".service"):
                f = self.systemd_dir / (self.task + ext)
                if f.exists():
                    f.unlink()
            self.run(["systemctl", "--user", "daemon-reload"])
        elif be == "cron":
            cur = self.run(["crontab", "-l"])[1]
            keep = [l for l in cur.splitlines() if ("# " + self.task) not in l]
            self.run(["crontab", "-"], "\n".join(keep) + "\n")
        cfg = load_config(self.data)
        if cfg:
            cfg["enabled"] = False
            cfg["removed_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            _save_config(self.data, cfg)
        hfcore.log(self.data, "scheduler", "OS schedule removed", be)
        return self.status()

    def _remove_legacy(self):
        """The pre-engine schedule ran the legacy `hireframe daily`, once, for whatever workspace
        the config named. Replace it so two jobs never run for the same person."""
        if self.system == "Darwin":
            legacy = self.home / "Library" / "LaunchAgents" / (LEGACY_LABEL + ".plist")
            if legacy.exists():
                self.run(["launchctl", "bootout", "gui/%d/%s" % (self.uid, LEGACY_LABEL)])
                legacy.unlink()
        elif self.system == "Windows":
            self.run(["schtasks", "/Delete", "/TN", "hireframe-daily", "/F"])
        else:
            d = self.systemd_dir
            if (d / "hireframe-daily.timer").exists():
                self.run(["systemctl", "--user", "disable", "--now", "hireframe-daily.timer"])
                for f in ("hireframe-daily.timer", "hireframe-daily.service"):
                    if (d / f).exists():
                        (d / f).unlink()
            if self.has("crontab"):
                cur = self.run(["crontab", "-l"])[1]
                if "# hireframe-daily" in cur and ("# " + self.task) not in cur:
                    keep = [l for l in cur.splitlines() if not l.rstrip().endswith("# hireframe-daily")]
                    self.run(["crontab", "-"], "\n".join(keep) + "\n")


def for_workspace(data_dir, **kw):
    return OSScheduler(data_dir, **kw)
