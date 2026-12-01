#!/usr/bin/env bash
# Double click to open hireframe. The first time, it installs everything (one step).
# Close this Terminal window to stop the dashboard.
cd "$(dirname "$0")" || exit 1

if ! command -v python3 >/dev/null 2>&1; then
  echo "python3 was not found. Run: xcode-select --install"
  echo "Then double click hireframe.command again."
  read -r -p "Press Enter to close."
  exit 1
fi

if [ ! -f "$HOME/.config/hireframe/config" ]; then
  echo "First time here. Installing hireframe (about two minutes)."
  ./install.sh "$@" || { read -r -p "Press Enter to close."; exit 1; }
  exit 0
fi

python3 scripts/hireframe.py serve "$@"
status=$?
if [ $status -ne 0 ]; then read -r -p "Press Enter to close."; fi
exit $status
