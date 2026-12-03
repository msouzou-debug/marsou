#!/usr/bin/env bash
# Makes ePulse reachable on the internal network over plain HTTP, port 8085 (as eFinance on 8081 and
# eSocial on 8083). Run by the owner:  sudo bash publish-http.sh
# It adds ONE nginx site file for ePulse, checks the whole nginx configuration and reloads nginx only if the
# check passes. It changes two lines in ePulse's settings file and restarts only ePulse's web service.
# Passwords cross the internal network unencrypted until the TLS address replaces this one.
set -euo pipefail
[ "$(id -u)" -eq 0 ] || { echo "Run with sudo."; exit 1; }
PORT="${1:-8085}"
ENVF="${ENVF:-/etc/epulse/epulse.env}"; TPL="${TPL:-/opt/epulse/current/deploy/nginx-epulse.conf}"
AVAIL="${AVAIL:-/etc/nginx/sites-available/epulse}"; ENABLED="${ENABLED:-/etc/nginx/sites-enabled/epulse}"
IP="${IP:-$(hostname -I | awk '{print $1}')}"
# Internal port of ePulse's own web service, from its settings file. nginx must forward to this one and no other.
IPORT="$(grep -oP '^EPULSE_PORT=\K[0-9]+' "$ENVF" 2>/dev/null || echo 5113)"

echo "1/5 Checks"
[ -f "$ENVF" ] && [ -f "$TPL" ] || { echo "ePulse is not installed here."; exit 1; }
if [ ! -e "$AVAIL" ] && ss -ltn 2>/dev/null | grep -q ":$PORT "; then echo "Port $PORT is already in use. Stopping, nothing changed."; exit 1; fi

echo "2/5 nginx site file for ePulse (port $PORT, plain HTTP)"
sed -e "s/^\( *\)listen 8448 ssl;.*/\1listen $PORT;/" -e "/server_name pulse\.shso\.online/d" -e "/ssl_certificate/d" \
    -e "/Plain HTTP instead/d" -e "/# listen 8085;/d" \
    -e "s|proxy_pass http://127.0.0.1:[0-9]*;.*|proxy_pass http://127.0.0.1:$IPORT;|" "$TPL" > "$AVAIL"
grep -q "listen $PORT;" "$AVAIL" && grep -q "proxy_pass http://127.0.0.1:$IPORT;" "$AVAIL" || { rm -f "$AVAIL"; echo "The site file did not come out right. Stopping, nothing changed."; exit 1; }
[ -e "$ENABLED" ] || ln -s "$AVAIL" "$ENABLED"

echo "3/5 Checking the whole nginx configuration"
if ! ${NGINX_TEST:-nginx -t}; then
  rm -f "$ENABLED" "$AVAIL"
  echo "nginx refused the configuration. ePulse's site file was removed again; nginx was NOT reloaded."; exit 1
fi

echo "4/5 ePulse settings: address and sign-in cookie for plain HTTP"
cp -p "$ENVF" "$ENVF.before-http"
sed -i "s|^PUBLIC_URL=.*|PUBLIC_URL=http://$IP:$PORT|; s|^COOKIE_SECURE=.*|COOKIE_SECURE=0|" "$ENVF"
${RESTART:-systemctl restart epulse}

echo "5/5 Reloading nginx (open connections of the other sites are not cut)"
${RELOAD:-systemctl reload nginx}
sleep 4
if curl --noproxy '*' -fsS "http://127.0.0.1:$PORT/api/health"; then
  echo; echo "ePulse answers at  http://$IP:$PORT"
  echo "From another PC on the network or VPN, open that address. If it does not open there, the network firewall"
  echo "does not let port $PORT through: ask the IT Department."
else
  echo; echo "ePulse did not answer on port $PORT. Look at /var/log/nginx/error.log and /var/log/epulse/web.log."
fi
echo "ΜΟΝΟ αν χρειαστεί (αναίρεση):"
echo "  sudo rm -f $ENABLED $AVAIL && sudo nginx -t && sudo systemctl reload nginx && sudo cp -p $ENVF.before-http $ENVF && sudo systemctl restart epulse"
