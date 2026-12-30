#!/bin/bash
set -e

KEY="/Users/kaukabkhan/Projects/ssh-keys/ssh-key-2026-12-29.key"
SERVER="opc@147.5.190.10"
COMMIT_SHA=$(git rev-parse HEAD)
REPO_TAR="https://github.com/khankaukabk/Nexus-Royals-FC/archive/${COMMIT_SHA}.tar.gz"

echo "1. Checking Python syntax..."
python3 -m py_compile *.py

echo "2. Pushing to GitHub..."
git push origin main

echo "3. Deploying to Oracle Cloud (preserving live .json data)..."
ssh -i "$KEY" "$SERVER" "mkdir -p /tmp/nrfc_json_bak && cp -f ~/pitchbot/*.json /tmp/nrfc_json_bak/ 2>/dev/null || true && cd ~/pitchbot && curl -fsSL $REPO_TAR | tar -xz --strip-components=1 && cp -f /tmp/nrfc_json_bak/*.json ~/pitchbot/ 2>/dev/null || true && sudo systemctl restart nrfc-bot && sleep 5 && sudo journalctl -u nrfc-bot -n 15 --no-pager"

echo "Done!"
