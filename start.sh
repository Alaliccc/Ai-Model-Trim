#!/usr/bin/env sh
# AI Model Trim for Linux. Keep this terminal open while it works.
cd "$(dirname "$0")" || exit 1
export PYTHONDONTWRITEBYTECODE=1
if [ ! -x .venv/bin/python ] || [ ! -f engine/installed.txt ]; then
  echo "First start: setting up. This downloads up to about 700 MB."
  python3 install.py || exit 1
fi
export LD_LIBRARY_PATH="$PWD/engine${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
.venv/bin/python app/selfcheck.py || exit 1
echo "AI Model Trim is open at http://127.0.0.1:8123"
exec .venv/bin/python app/server.py
