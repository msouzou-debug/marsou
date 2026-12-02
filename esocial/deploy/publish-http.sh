#!/usr/bin/env bash
# Makes eSocial reachable on the internal network over plain HTTP, port 8083 (owner's choice for the testing
# period, 02/12/2026; eFinance runs the same way on 8081). Run by the owner:  sudo bash publish-http.sh
# It adds ONE nginx site file for eSocial, checks the whole nginx configuration and reloads nginx only if the
# check passes. It changes two lines in eSocial's settings file and restarts only eSocial's web service.
# Passwords cross the internal network unencrypted until the TLS address replaces this one.
set -euo pipefail
[ "$(id -u)" -eq 0 ] || { echo "Run with sudo."; exit 1; }
PORT="${1:-8083}"
ENVF="${ENVF:-/etc/esocial/esocial.env}"; TPL="${TPL:-/opt/esocial/current/deploy/nginx-esocial.conf}"
AVAIL="${AVAIL:-/etc/nginx/sites-available/esocial}"; ENABLED="${ENABLED:-/etc/nginx/sites-enabled/esocial}"
IP="${IP:-$(hostname -I | awk '{print $1}')}"

echo "1/5 Checks"
[ -f "$ENVF" ] && [ -f "$TPL" ] || { echo "eSocial is not installed here."; exit 1; }
if [ ! -e "$AVAIL" ] && ss -ltn 2>/dev/null | grep -q ":$PORT "; then echo "Port $PORT is already in use. Stopping, nothing changed."; exit 1; fi

echo "2/5 nginx site file for eSocial (port $PORT, plain HTTP)"
sed -e "s/^\( *\)listen 8446 ssl;.*/\1listen $PORT;/" -e "/server_name social\.shso\.online/d" -e "/ssl_certificate/d" \
    -e "/Plain HTTP instead/d" -e "/# listen 8083;/d" "$TPL" > "$AVAIL"
grep -q "listen $PORT;" "$AVAIL" || { rm -f "$AVAIL"; echo "The site file did not come out right. Stopping, nothing changed."; exit 1; }
[ -e "$ENABLED" ] || ln -s "$AVAIL" "$ENABLED"

echo "3/5 Checking the whole nginx configuration"
if ! ${NGINX_TEST:-nginx -t}; then
  rm -f "$ENABLED" "$AVAIL"
  echo "nginx refused the configuration. eSocial's site file was removed again; nginx was NOT reloaded."; exit 1
fi

echo "4/5 eSocial settings: address and sign-in cookie for plain HTTP"
cp -p "$ENVF" "$ENVF.before-http"
sed -i "s|^PUBLIC_URL=.*|PUBLIC_URL=http://$IP:$PORT|; s|^COOKIE_SECURE=.*|COOKIE_SECURE=0|" "$ENVF"
${RESTART:-systemctl restart esocial}

echo "5/5 Reloading nginx (open connections of the other sites are not cut)"
${RELOAD:-systemctl reload nginx}
sleep 4
if curl --noproxy '*' -fsS "http://127.0.0.1:$PORT/api/health"; then
  echo; echo "eSocial answers at  http://$IP:$PORT"
  echo "From another PC on the network or VPN, open that address. If it does not open there, the network firewall"
  echo "does not let port $PORT through: ask the IT Department."
else
  echo; echo "eSocial did not answer on port $PORT. Look at /var/log/nginx/error.log and /var/log/esocial/web.log."
fi
echo "ΜΟΝΟ αν χρειαστεί (αναίρεση):"
echo "  sudo rm -f $ENABLED $AVAIL && sudo nginx -t && sudo systemctl reload nginx && sudo cp -p $ENVF.before-http $ENVF && sudo systemctl restart esocial"
