#!/usr/bin/env bash
# hireframe installer for macOS and Linux. Installs nothing from the internet.
#
#   ./install.sh                      set up ~/Documents/hireframe-private
#   ./install.sh --data ~/somewhere   use another folder
#   ./install.sh --claude-code        also copy the skills to ~/.claude/skills
#   ./install.sh --yes                no questions, use defaults
#
# What it does:
#   1. Checks python3 (3.8 or later).
#   2. Creates your private folder if missing and an empty tracker.csv if missing.
#      It never overwrites a file that exists.
#   3. Saves the folder in ~/.config/hireframe/config.
#   4. Builds dist/skills/*.zip to add in Claude on the web (Settings, Skills).
#   5. With --claude-code, copies skills/hireframe-* to ~/.claude/skills/.
#   6. Makes hireframe.command executable. Double click it to open the dashboard.

set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONFIG_DIR="$HOME/.config/hireframe"
CONFIG="$CONFIG_DIR/config"
DEFAULT_DATA="$HOME/Documents/hireframe-private"
TRACKER_HEAD="date_found,company,role,source,score,gate_result,status,date_applied,date_outcome,outcome,notes,domain,skill,level,evidence,terms,cv_version,portfolio_lead"

DATA=""
CLAUDE_CODE=0
YES=0

usage() { sed -n '2,16p' "$0" | sed 's/^# \{0,1\}//'; }

while [ $# -gt 0 ]; do
  case "$1" in
    --data) DATA="${2:-}"; shift 2 ;;
    --data=*) DATA="${1#*=}"; shift ;;
    --claude-code) CLAUDE_CODE=1; shift ;;
    --yes|-y) YES=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1"; usage; exit 1 ;;
  esac
done

say() { printf '%s\n' "$*"; }
step() { printf '\n== %s\n' "$*"; }

# 1. Python
step "Checking Python"
if ! command -v python3 >/dev/null 2>&1; then
  say "python3 was not found."
  say "On a Mac, run: xcode-select --install   (Apple's free developer tools, includes python3)"
  say "Then run ./install.sh again."
  exit 1
fi
if ! python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)' 2>/dev/null; then
  say "python3 is too old: $(python3 --version 2>&1). hireframe needs 3.8 or later."
  exit 1
fi
say "OK: $(python3 --version 2>&1)"

# 2. Private folder
step "Your private folder"
if [ -z "$DATA" ] && [ -f "$CONFIG" ]; then
  DATA="$(sed -n 's/^DATA_DIR=//p' "$CONFIG" | head -n 1 | sed "s/^[\"']//; s/[\"']$//")"
  [ -n "$DATA" ] && say "Found in your config: $DATA"
fi
if [ -z "$DATA" ]; then
  DATA="$DEFAULT_DATA"
  if [ "$YES" -eq 0 ] && [ -t 0 ]; then
    printf 'Folder for your private files [%s]: ' "$DEFAULT_DATA"
    read -r answer || answer=""
    [ -n "$answer" ] && DATA="$answer"
  fi
fi
# Expand a leading ~ and make the path absolute
case "$DATA" in "~"|"~/"*) DATA="$HOME${DATA#\~}" ;; esac
case "$DATA" in /*) ;; *) DATA="$PWD/$DATA" ;; esac
DATA="${DATA%/}"

case "$DATA/" in
  "$REPO/"*) say "That folder is inside the hireframe repo. Pick one outside it, so your data never gets committed."; exit 1 ;;
esac

if [ -d "$DATA" ]; then
  say "Using existing folder: $DATA"
else
  mkdir -p "$DATA"
  chmod 700 "$DATA"
  say "Created: $DATA"
fi
if [ -f "$DATA/tracker.csv" ]; then
  say "tracker.csv is already there. Not touched."
else
  printf '%s\n' "$TRACKER_HEAD" > "$DATA/tracker.csv"
  say "Created an empty tracker.csv"
fi
for f in career-context.md profile.yml; do
  if [ -f "$DATA/$f" ]; then say "$f is there."; else say "$f is missing. Say Start to your assistant to write it."; fi
done

# 3. Config
step "Saving your settings"
mkdir -p "$CONFIG_DIR"
printf 'DATA_DIR=%s\n' "$DATA" > "$CONFIG"
say "Saved: $CONFIG"

# 4. Zips for Claude on the web
step "Skills for Claude on the web"
if command -v zip >/dev/null 2>&1; then
  mkdir -p "$REPO/dist/skills"
  for d in "$REPO"/skills/hireframe-*/; do
    name="$(basename "$d")"
    rm -f "$REPO/dist/skills/$name.zip"
    (cd "$REPO/skills" && zip -qr "$REPO/dist/skills/$name.zip" "$name" -x '*.DS_Store')
  done
  say "Built: $REPO/dist/skills/ ($(ls "$REPO/dist/skills" | wc -l | tr -d ' ') zips)"
  say "Add them in Claude: Settings, Skills."
else
  say "zip was not found. Skipped. You can zip each folder in skills/ by hand."
fi

# 5. Claude Code skills
if [ "$CLAUDE_CODE" -eq 1 ]; then
  step "Skills for Claude Code"
  dest="$HOME/.claude/skills"
  mkdir -p "$dest"
  for d in "$REPO"/skills/hireframe-*/; do
    name="$(basename "$d")"
    if [ -e "$dest/$name" ]; then
      # Keep the old copy instead of deleting it
      stamp="$(date +%Y-%m-%d-%H%M%S)"
      mkdir -p "$dest/_to_delete"
      mv "$dest/$name" "$dest/_to_delete/$name-$stamp"
      say "Moved the old $name to $dest/_to_delete/"
    fi
    cp -R "$d" "$dest/$name"
  done
  say "Copied to $dest"
  say "Run Claude Code from this repo with your folder added:"
  say "  cd \"$REPO\" && claude --add-dir \"$DATA\""
fi

# 6. Launcher
step "Launcher"
chmod +x "$REPO/hireframe.command" "$REPO/scripts/serve.py" 2>/dev/null || true
say "To open the dashboard with your tracker loaded:"
say "  double click hireframe.command (Mac), or run: python3 scripts/serve.py"

step "Done"
say "Your data lives in: $DATA"
say "Agents (Claude Code, OpenCode, Aider and others): start them in $REPO. They read AGENTS.md there."
