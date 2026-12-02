#!/usr/bin/env bash
# eSocial install / upgrade for the shared e-apps server. Run by the owner with sudo, from the
# unpacked release:   sudo bash /tmp/esocial-release/deploy/install.sh
#
# It touches only eSocial: its own user, folders, database, services. It does NOT reload nginx
# (shared by every app); the nginx step is printed at the end for the owner to run.
# NOT YET RUN ON THE REAL SERVER: read it before the first use.
set -euo pipefail
[ "$(id -u)" -eq 0 ] || { echo "Run with sudo."; exit 1; }

SRC="$(cd "$(dirname "$0")/.." && pwd)"
APP=/opt/esocial; ENVF=/etc/esocial/esocial.env; DATA=/var/lib/esocial; LOGS=/var/log/esocial; BK=/var/backups/esocial
STAMP="$(date +%Y%m%d_%H%M%S)"; REL="$APP/releases/$STAMP"
PY="$(command -v python3.11 || command -v python3.12 || command -v python3.13 || true)"
[ -n "$PY" ] || { echo "Python 3.11 or newer is needed."; exit 1; }

echo "1/8 Checking the release files"
(cd "$SRC" && sha256sum --quiet -c SHA256SUMS) || { echo "The release files do not match their fingerprints. Stopping."; exit 1; }
if [ -e "$APP/current/SHA256SUMS" ]; then
  (cd "$APP/current" && sha256sum --quiet -c SHA256SUMS) || { echo "The installed copy was changed by hand since the last install. Stopping: check before overwriting."; exit 1; }
fi
FREE_GB=$(df -BG --output=avail / | tail -1 | tr -dc 0-9)
[ "$FREE_GB" -ge 3 ] || { echo "Less than 3 GB free on /. Stopping."; exit 1; }

echo "2/8 User and folders"
id esocial >/dev/null 2>&1 || useradd --system --home "$APP" --shell /usr/sbin/nologin esocial
install -d -o esocial -g esocial "$APP" "$APP/releases" "$DATA" "$DATA/media" "$DATA/tmp" "$LOGS" "$BK"
install -d -o root -g esocial -m 750 /etc/esocial

FIRST=0
if [ ! -e "$ENVF" ]; then
  FIRST=1
  echo "3/8 First install: database and settings file"
  DBPASS="$(openssl rand -hex 24)"
  sudo -u postgres psql -v ON_ERROR_STOP=1 -qc "CREATE ROLE esocial LOGIN PASSWORD '$DBPASS'" 
  sudo -u postgres createdb -O esocial esocial
  install -o root -g esocial -m 640 "$SRC/deploy/esocial.env.example" "$ENVF"
  sed -i "s|^SECRET_KEY=.*|SECRET_KEY=$(openssl rand -hex 32)|; s|^DATABASE_URL=.*|DATABASE_URL=postgresql+psycopg://esocial:$DBPASS@127.0.0.1:5432/esocial|" "$ENVF"
  unset DBPASS
else
  echo "3/8 Backup before the upgrade"
  sudo -u esocial bash -c "set -a; . $ENVF; set +a; pg_dump \"\${DATABASE_URL/+psycopg/}\" --format=custom --file=$BK/before_$STAMP.dump"
fi
PREV="$(readlink -f "$APP/current" 2>/dev/null || true)"

echo "4/8 Copying the release"
install -d -o esocial -g esocial "$REL"
cp -r "$SRC/backend" "$SRC/frontend" "$SRC/deploy" "$SRC/SHA256SUMS" "$SRC/VERSION" "$SRC/README.md" "$REL/"
chown -R esocial:esocial "$REL"; chmod +x "$REL/deploy/"*.sh

echo "5/8 Python packages"
[ -x "$APP/venv/bin/python" ] || sudo -u esocial "$PY" -m venv "$APP/venv"
PROXY="$(grep -ioP '^https_proxy=\K.*' /etc/environment 2>/dev/null | tr -d '"' || true)"
sudo -u esocial env HTTPS_PROXY="$PROXY" "$APP/venv/bin/pip" install --quiet --disable-pip-version-check -r "$REL/backend/requirements.txt"

echo "6/8 Database changes and reference data"
RUN="set -a; . $ENVF; set +a; export FRONTEND_DIST=$REL/frontend/dist; cd $REL/backend"
sudo -u esocial bash -c "$RUN; $APP/venv/bin/alembic upgrade head && $APP/venv/bin/python -m app.seed --reference"

echo "7/8 Services (only eSocial's own)"
ln -sfn "$REL" "$APP/current"
grep -q '^FRONTEND_DIST=' "$ENVF" || echo "FRONTEND_DIST=$APP/current/frontend/dist" >> "$ENVF"
for u in esocial.service esocial-worker.service esocial-backup.service esocial-backup.timer; do install -m 644 "$REL/deploy/$u" "/etc/systemd/system/$u"; done
systemctl daemon-reload
if [ "$FIRST" -eq 1 ]; then
  echo
  echo "First install done, services NOT started yet. Next, by hand:"
  echo "  a) sudoedit $ENVF      (PUBLIC_URL, GRAPH_* mail, assistant, eArchive; see the comments in the file)"
  echo "  a2) first administrator (asks for a password, 12 characters or more):"
  echo "      sudo -u esocial bash -c 'set -a; . $ENVF; set +a; cd $APP/current/backend && $APP/venv/bin/python -m app.users add <user name> \"<full name>\" <e-mail> --roles admin,approver --local'"
  echo "  b) systemctl enable --now esocial esocial-worker esocial-backup.timer"
  echo "  c) curl --noproxy '*' -s http://127.0.0.1:5009/api/health"
  echo "  d) nginx: cp $REL/deploy/nginx-esocial.conf /etc/nginx/sites-available/esocial ; edit the port and name ;"
  echo "     ln -s /etc/nginx/sites-available/esocial /etc/nginx/sites-enabled/ ; nginx -t ; then reload nginx at a quiet moment"
  exit 0
fi
systemctl restart esocial esocial-worker

echo "8/8 Health check"
PORT="$(grep -oP '^ESOCIAL_PORT=\K[0-9]+' "$ENVF" || echo 5009)"
for i in 1 2 3 4 5 6; do sleep 2; curl --noproxy '*' -fsS "http://127.0.0.1:$PORT/api/health" && OK=1 && break || true; done
echo
if [ "${OK:-0}" -ne 1 ]; then echo "eSocial did not answer. Look at $LOGS/web.log, then use the restore line below."; fi
ls -1dt "$APP/releases"/* | tail -n +6 | xargs -r rm -rf --
echo "Installed version: $(cat "$REL/VERSION")"
echo "ΜΟΝΟ αν χρειαστεί (επαναφορά στην προηγούμενη έκδοση):"
echo "  sudo ln -sfn $PREV $APP/current && sudo -u esocial pg_restore --clean --if-exists -d \"\$(grep -oP '^DATABASE_URL=\\K.*' $ENVF | sed 's/+psycopg//')\" $BK/before_$STAMP.dump && sudo systemctl restart esocial esocial-worker"
