#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CLIENT_DIR="$(dirname "$SCRIPT_DIR")"
REPO_ROOT="$(dirname "$CLIENT_DIR")"

cd "$REPO_ROOT"
python3 -m venv .venv_client_linux
source .venv_client_linux/bin/activate
pip install --upgrade pip
pip install -r sftp_client/requirements.txt pyinstaller
pyinstaller --noconfirm --clean --onefile --windowed \
  --name "OneSmarter-SFTP-Client-Linux" \
  --icon "$SCRIPT_DIR/onesmarter.png" \
  --add-data "$SCRIPT_DIR/onesmarter.png:." \
  --collect-all customtkinter \
  --distpath sftp_client/dist_releases \
  sftp_client/run_client.py
echo "[OK] Built sftp_client/dist_releases/OneSmarter-SFTP-Client-Linux"
