#!/usr/bin/env bash
# Remove só o PiMonitor, inclusive a pasta ~/pimonitor/config.
set -euo pipefail
sudo systemctl disable --now pimonitor-coletor 2>/dev/null || true
sudo rm -f /etc/systemd/system/pimonitor-coletor.service
sudo systemctl daemon-reload
docker rm -f pimonitor-web >/dev/null 2>&1 || true
docker images pimonitor-web --format '{{.Repository}}:{{.Tag}}' | xargs -r docker rmi >/dev/null
sudo rm -rf /run/pimonitor
rm -rf "$HOME/pimonitor"
echo "PiMonitor removido."
