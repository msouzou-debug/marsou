#!/usr/bin/env bash
# Copies the people of eSocial into ePulse: user name, name, e-mail and role. No password is copied. Each person
# gets a one-time password, printed once below, and must set their own at first sign-in.
# It only READS eSocial's database. Run by the owner:  sudo bash /opt/epulse/current/deploy/import-users.sh
set -euo pipefail
[ "$(id -u)" -eq 0 ] || { echo "Run with sudo."; exit 1; }
SRC_ENV="${1:-/etc/esocial/esocial.env}"; ENVF=/etc/epulse/epulse.env
[ -f "$SRC_ENV" ] && [ -f "$ENVF" ] || { echo "Both eSocial and ePulse must be installed on this server."; exit 1; }
export ESOCIAL_DB="$(grep -oP '^DATABASE_URL=\K.*' "$SRC_ENV")"
sudo -u epulse --preserve-env=ESOCIAL_DB bash -c "set -a; . $ENVF; set +a; cd /opt/epulse/current/backend && /opt/epulse/venv/bin/python -m app.users import-esocial \"\$ESOCIAL_DB\""
