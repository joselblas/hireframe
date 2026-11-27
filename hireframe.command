#!/usr/bin/env bash
# Double click to open the hireframe dashboard with your folder connected.
# Close this Terminal window to stop it.
cd "$(dirname "$0")" || exit 1

if ! command -v python3 >/dev/null 2>&1; then
  echo "python3 was not found. Run: xcode-select --install"
  echo "Then double click hireframe.command again."
  read -r -p "Press Enter to close."
  exit 1
fi

if [ ! -f "$HOME/.config/hireframe/config" ]; then
  echo "First time here. Setting up your private folder."
  ./install.sh || { read -r -p "Press Enter to close."; exit 1; }
  echo
fi

python3 scripts/serve.py "$@"
status=$?
if [ $status -ne 0 ]; then read -r -p "Press Enter to close."; fi
exit $status
