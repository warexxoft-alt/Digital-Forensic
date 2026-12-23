#!/bin/sh
# Linux: only root (administrators) has full access; a locked service account can run the app.
# Usage: sudo sh scripts/harden.sh /opt/dfir_academy
set -eu
APP="${1:?application folder}"
[ -f "$APP/app.py" ] || { echo "Not the application folder: $APP" >&2; exit 1; }
id dfirsvc >/dev/null 2>&1 || useradd --system --create-home --home-dir /var/lib/dfirsvc --shell /usr/sbin/nologin dfirsvc
chown -R root:dfirsvc "$APP"
find "$APP" -path "$APP/.venv" -prune -o -type d -exec chmod 750 {} +
find "$APP" -path "$APP/.venv" -prune -o -type f -exec chmod 640 {} +
chown -R dfirsvc:dfirsvc "$APP/data"
chmod 700 "$APP/data"
echo "Done. Run the app as dfirsvc; its key is kept in /var/lib/dfirsvc/.dfir_academy/."
