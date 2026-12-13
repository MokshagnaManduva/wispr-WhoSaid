#!/usr/bin/env bash
# Opens the WhoSaid app on this Mac as https://whosaid.com (instead of http://localhost:3080).
#
#  ! WARNING ! whosaid.com is a real internet domain that we probably do not own. This script makes THIS laptop
#  ! (and nothing else) answer whosaid.com itself: while it is set up, this Mac cannot reach the real whosaid.com
#  ! site, and nobody else's computer or phone is affected. Use it only for the event, on a laptop where you do not
#  ! need the real site, and run `scripts/whosaid_dot_com.sh undo` straight afterwards.
#
# A browser allows the microphone only on https:// (or http://localhost and http://*.localhost), so whosaid.com
# needs three things, and each needs your password (sudo or a macOS prompt):
#   1. /etc/hosts:  two lines (marked "# whosaid-dot-com") that send whosaid.com and www.whosaid.com to this Mac.
#   2. A certificate for whosaid.com, made here with openssl (it is not a certificate authority, so it cannot vouch
#      for any other site), trusted for that one name, for SSL only, in YOUR login keychain (Chrome and Safari).
#   3. A small container listening on 127.0.0.1:443 that takes the https connection and passes it on to the app
#      already running on http://localhost:$APP_PORT. It runs the app's own image (Python, no downloads).
# Nothing in the app or its data changes. Everything made lives in ~/.whosaid-dot-com and is removed by `undo`.
#
# No setup? http://whosaid.localhost:3080 already works in Chrome with the microphone (any *.localhost name is this
# computer and counts as secure).
#
# Usage:  scripts/whosaid_dot_com.sh            show what would change, change nothing
#         scripts/whosaid_dot_com.sh setup      do it (asks first; needs your password)
#         scripts/whosaid_dot_com.sh undo       remove all of it again (asks first; needs your password)
#         scripts/whosaid_dot_com.sh status     what is set up right now
# Settings (environment): APP_PORT=3080 (where the app answers on this Mac), WHOSAID_DIR=~/.whosaid-dot-com,
# PROXY_PORT=443, PROXY_BIND=127.0.0.1, PROXY_NAME=whosaid-dot-com. Only for testing the pieces without sudo: `cert` and `proxy` do
# steps 2 (without the keychain) and 3 alone, and `proxy-stop` stops the container.
set -euo pipefail

NAMES=(whosaid.com www.whosaid.com)
MARK='# whosaid-dot-com'
APP_PORT="${APP_PORT:-3080}"
DIR="${WHOSAID_DIR:-$HOME/.whosaid-dot-com}"
PROXY_PORT="${PROXY_PORT:-443}"
PROXY_NAME="${PROXY_NAME:-whosaid-dot-com}"
PROXY_BIND="${PROXY_BIND:-127.0.0.1}"
HOSTS=/etc/hosts
KEYCHAIN="$HOME/Library/Keychains/login.keychain-db"
CERT="$DIR/whosaid.com.crt"
KEY="$DIR/whosaid.com.key"
OPENSSL="$(command -v openssl)"

say() { printf '%s\n' "$*"; }
warn() {
  say ""
  say "  WARNING: whosaid.com is a real internet domain. While this is set up, this Mac cannot open the real"
  say "  whosaid.com. Only this laptop is affected. Run '$0 undo' after the event."
  say ""
}
confirm() { read -r -p "Type yes to go on: " a; [ "$a" = yes ] || { say "Nothing changed."; exit 1; }; }

app_image() {
  # The image of the running app (it has Python); else whosaid:latest.
  docker ps --format '{{.Image}} {{.Ports}}' | awk -v p=":$APP_PORT->" 'index($0, p) { print $1; exit }' | grep . || echo whosaid:latest
}

plan() {
  say "This would change, on this Mac only:"
  say "  1. $HOSTS: add (your password, sudo)"
  for ip in 127.0.0.1 ::1; do say "       $ip ${NAMES[*]} $MARK"; done
  say "     and clear the DNS cache (dscacheutil -flushcache; killall -HUP mDNSResponder)."
  say "  2. Make $CERT and its key (openssl, valid 1 year, not a CA, names: ${NAMES[*]})"
  say "     and trust it for SSL for whosaid.com only, in your login keychain (macOS asks for your password):"
  say "       security add-trusted-cert -r trustRoot -p ssl -s whosaid.com -k $KEYCHAIN $CERT"
  say "  3. Start container '$PROXY_NAME' from $(app_image): https on $PROXY_BIND:$PROXY_PORT -> http://localhost:$APP_PORT"
  say "     (docker run --restart no; it does not start again after a reboot)."
  say "Then open https://whosaid.com/home in Chrome. Undo: $0 undo"
}

make_cert() {
  mkdir -p "$DIR"; chmod 700 "$DIR"
  [ -s "$CERT" ] && [ -s "$KEY" ] && { say "Certificate already there: $CERT"; return; }
  local cfg="$DIR/openssl.cnf"
  cat > "$cfg" <<EOF
[req]
distinguished_name = dn
x509_extensions = ext
prompt = no
[dn]
CN = whosaid.com
O = WhoSaid on this laptop only
[ext]
basicConstraints = critical, CA:FALSE
keyUsage = critical, digitalSignature, keyEncipherment
extendedKeyUsage = serverAuth
subjectAltName = DNS:whosaid.com, DNS:www.whosaid.com
EOF
  "$OPENSSL" req -x509 -newkey rsa:2048 -sha256 -days 365 -nodes -keyout "$KEY" -out "$CERT" -config "$cfg" 2>/dev/null
  chmod 600 "$KEY"; chmod 644 "$CERT"
  say "Made $CERT"
}

write_proxy() {
  # A TLS front door in plain Python: decrypts, passes the bytes to the app, and back.
  cat > "$DIR/proxy.py" <<'EOF'
import asyncio, os, ssl
UP_HOST, UP_PORT = os.environ["UP_HOST"], int(os.environ["UP_PORT"])
ctx = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
ctx.load_cert_chain("/certs/whosaid.com.crt", "/certs/whosaid.com.key")

async def pipe(r, w):
    try:
        while data := await r.read(65536):
            w.write(data)
            await w.drain()
    except Exception:
        pass
    finally:
        try:
            w.close()
        except Exception:
            pass

async def handle(cr, cw):
    try:
        ur, uw = await asyncio.open_connection(UP_HOST, UP_PORT)
    except OSError:
        cw.write(b"HTTP/1.1 502 Bad Gateway\r\nContent-Type: text/plain\r\nConnection: close\r\n\r\n"
                 b"WhoSaid is not running on this computer (docker compose up).\n")
        cw.close()
        return
    await asyncio.gather(pipe(cr, uw), pipe(ur, cw))

async def main():
    server = await asyncio.start_server(handle, "0.0.0.0", 8443, ssl=ctx)
    print(f"https on 8443 -> http://{UP_HOST}:{UP_PORT}", flush=True)
    async with server:
        await server.serve_forever()

asyncio.run(main())
EOF
}

start_proxy() {
  write_proxy
  docker rm -f "$PROXY_NAME" >/dev/null 2>&1 || true
  if ! docker run -d --name "$PROXY_NAME" --restart no --no-healthcheck \
    -p "$PROXY_BIND:$PROXY_PORT:8443" \
    --add-host host.docker.internal:host-gateway \
    -e UP_HOST=host.docker.internal -e UP_PORT="$APP_PORT" \
    -v "$DIR:/certs:ro" --entrypoint python "$(app_image)" /certs/proxy.py >/dev/null; then
    docker rm -f "$PROXY_NAME" >/dev/null 2>&1 || true
    say "Docker could not open $PROXY_BIND:$PROXY_PORT. Turn on Docker Desktop > Settings > Advanced >"
    say "'Allow privileged port mapping', or run again with PROXY_BIND=0.0.0.0 (then other computers on this"
    say "network can reach the app on port $PROXY_PORT too, as they already can on $APP_PORT)."
    return 1
  fi
  sleep 2
  if curl -fsS --max-time 5 --resolve "whosaid.com:$PROXY_PORT:127.0.0.1" --cacert "$CERT" \
       "https://whosaid.com:$PROXY_PORT/api/status" >/dev/null; then
    say "Proxy up: https://whosaid.com:$PROXY_PORT answers with the app."
  else
    say "The proxy did not answer. Logs:"; docker logs "$PROXY_NAME" 2>&1 | tail -5 || true
    return 1
  fi
}

stop_proxy() { docker rm -f "$PROXY_NAME" >/dev/null 2>&1 && say "Stopped container $PROXY_NAME." || say "No container $PROXY_NAME."; }

flush_dns() { sudo dscacheutil -flushcache; sudo killall -HUP mDNSResponder 2>/dev/null || true; }

setup() {
  warn; plan; say ""; confirm
  command -v docker >/dev/null || { say "Docker is needed."; exit 1; }
  curl -fsS --max-time 5 "http://127.0.0.1:$APP_PORT/api/status" >/dev/null \
    || { say "The app is not answering on http://localhost:$APP_PORT. Start it first (PORT=$APP_PORT docker compose up -d)."; exit 1; }
  if lsof -nP -iTCP:"$PROXY_PORT" -sTCP:LISTEN >/dev/null 2>&1; then
    say "Something already listens on port $PROXY_PORT:"; lsof -nP -iTCP:"$PROXY_PORT" -sTCP:LISTEN; exit 1
  fi
  make_cert
  say "Trusting the certificate for whosaid.com (macOS asks for your password)..."
  security add-trusted-cert -r trustRoot -p ssl -s whosaid.com -k "$KEYCHAIN" "$CERT"
  if ! grep -q "$MARK" "$HOSTS"; then
    say "Adding whosaid.com to $HOSTS (sudo)..."
    sudo cp "$HOSTS" "$DIR/hosts.before"
    printf '127.0.0.1 %s %s\n::1 %s %s\n' "${NAMES[*]}" "$MARK" "${NAMES[*]}" "$MARK" | sudo tee -a "$HOSTS" >/dev/null
    flush_dns
  fi
  start_proxy
  say ""
  say "Done. Open https://whosaid.com/home in Chrome (quit and reopen Chrome if it still shows the real site)."
  say "The microphone, language and theme are asked again: whosaid.com is a new address for the browser."
  say "For calendar links on whosaid.com set PUBLIC_URL=https://whosaid.com in .env and restart the app (optional)."
  warn
}

undo() {
  say "This removes: the $MARK lines in $HOSTS, the whosaid.com certificate from your login keychain,"
  say "the container $PROXY_NAME and the folder $DIR."; confirm
  stop_proxy
  if grep -q "$MARK" "$HOSTS"; then
    say "Removing the whosaid.com lines from $HOSTS (sudo)..."
    sudo sed -i '' "/$MARK\$/d" "$HOSTS"
    flush_dns
  fi
  if [ -s "$CERT" ]; then
    security remove-trusted-cert "$CERT" 2>/dev/null || true
    local sha; sha="$("$OPENSSL" x509 -in "$CERT" -noout -fingerprint -sha1 | sed 's/.*=//; s/://g')"
    security delete-certificate -Z "$sha" "$KEYCHAIN" 2>/dev/null && say "Removed the certificate from the keychain." || true
  fi
  rm -rf "$DIR"
  say "Undone. whosaid.com is the real internet site again on this Mac (quit and reopen Chrome to forget the old answer)."
}

status() {
  grep "$MARK" "$HOSTS" >/dev/null && say "hosts:     whosaid.com -> this Mac" || say "hosts:     not changed"
  if [ -s "$CERT" ] && security find-certificate -a -Z "$KEYCHAIN" 2>/dev/null | grep -qi \
       "$("$OPENSSL" x509 -in "$CERT" -noout -fingerprint -sha1 | sed 's/.*=//; s/://g')"; then
    say "keychain:  certificate for whosaid.com trusted"
  else say "keychain:  no whosaid.com certificate"; fi
  docker ps --filter "name=^$PROXY_NAME\$" --format 'proxy:     {{.Names}} {{.Status}} {{.Ports}}' | grep . || say "proxy:     not running"
}

case "${1:-plan}" in
  plan) warn; plan ;;
  setup) setup ;;
  undo) undo ;;
  status) status ;;
  cert) make_cert ;;
  proxy) make_cert; start_proxy ;;
  proxy-stop) stop_proxy ;;
  *) say "Usage: $0 [plan|setup|undo|status]"; exit 2 ;;
esac
