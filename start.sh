#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")"
if [ "${1:-}" = "--browser" ]; then
  shift
  exec .venv/bin/python -m calibration.server --open "$@"
fi
powershell=/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe
if [ -x "$powershell" ]; then
  exec "$powershell" -NoProfile -ExecutionPolicy Bypass -File "$(wslpath -w "$PWD/desktop/launch.ps1")" -Executable "$(wslpath -w "$PWD/dist/desktop-win/CalibrationRNS.exe")"
fi
printf '%s\n' 'Эта десктопная сборка предназначена для Windows. Для браузерного режима: ./start.sh --browser'
exit 1
