#!/usr/bin/env bash
# Clone/validate the pinned proxy, render and install its user service.
set -euo pipefail

fail() { printf 'STOP: %s\n' "$*" >&2; exit 1; }
for name in PORT UPSTREAM COMMIT SHA256 REPO DIR UNIT RUN TEMPLATE; do
    [[ -n "${!name:-}" ]] || fail "service_install.sh requires $name."
done

PACKAGE_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
mkdir -p "$(dirname -- "$DIR")" "$(dirname -- "$UNIT")"

# Clone or validate the pinned checkout through src.proxy_checkout. Expected
# failures raise ValueError and are reported as a STOP line.
checkout_status="$(PYTHONPATH="$PACKAGE_ROOT" /usr/bin/python3 - "$DIR" "$REPO" "$COMMIT" "$SHA256" <<'PY'
import sys
from src.errors import run_cli
from src.proxy_checkout import ensure_checkout

def main():
    print(ensure_checkout(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]))
    return 0

sys.exit(run_cli(main))
PY
)"
printf 'Proxy checkout: %s\n' "$checkout_status"
git -C "$DIR" log -1 --format='%H %s' | tee "$RUN/revision.txt"
printf '\nRead the entire script below before continuing:\n'
cat "$DIR/codex_strip_proxy.py"
printf '\nThis installs a user service, then changes only the selected provider URL after the proxy passes a forwarding test.\n'
read -r -p 'Continue with this reviewed script? [y/N] ' answer
[[ "$answer" == y || "$answer" == Y ]] || fail 'Cancelled before service/config changes.'

PYTHONPATH="$PACKAGE_ROOT" /usr/bin/python3 - "$TEMPLATE" "$RUN/codex-strip-proxy.service" "$PORT" "$UPSTREAM" <<'PY'
from pathlib import Path
import sys
from src.template import render
Path(sys.argv[2]).write_text(render(Path(sys.argv[1]), {'PORT': int(sys.argv[3]), 'UPSTREAM': sys.argv[4]}))
PY

if [[ -e "$UNIT" || -L "$UNIT" ]]; then
    [[ -f "$UNIT" && ! -L "$UNIT" ]] || fail 'Existing service file is not a regular file.'
    # Ignore only ExecStart quoting added for home directories containing spaces.
    /usr/bin/python3 - "$UNIT" "$RUN/codex-strip-proxy.service" <<'PY'
from pathlib import Path
import sys
def normalized(path):
    return Path(path).read_text().replace('"%h/.local/share/codex-strip-proxy/codex_strip_proxy.py"', '%h/.local/share/codex-strip-proxy/codex_strip_proxy.py')
if normalized(sys.argv[1]) != normalized(sys.argv[2]):
    sys.exit('STOP: Existing unit differs; it was not overwritten. Review it manually.')
PY
fi
[[ -z "$(systemctl --user show codex-strip-proxy -p DropInPaths --value)" ]] || fail 'Service drop-ins exist; review them before running this installer.'
listeners="$(ss -H -ltnp "sport = :$PORT")"
if [[ -n "$listeners" ]]; then
    systemctl --user is-active --quiet codex-strip-proxy || fail "Port $PORT is occupied; no process was stopped."
    pid="$(systemctl --user show codex-strip-proxy -p MainPID --value)"
    [[ -f "$UNIT" && "$pid" != 0 && "$listeners" == *"pid=$pid,"* ]] || fail 'Listener is not owned by the expected service.'
    # The final health check will validate its address, command and environment.
fi
systemd-analyze --user verify "$RUN/codex-strip-proxy.service"
if [[ ! -e "$UNIT" ]]; then
    (set -o noclobber; cat "$RUN/codex-strip-proxy.service" > "$UNIT")
fi
systemctl --user daemon-reload
systemctl --user enable --now codex-strip-proxy

ready=false
for attempt in {1..30}; do
    if systemctl --user is-active --quiet codex-strip-proxy &&
       /usr/bin/python3 - "$PORT" <<'PY'
import socket, sys
try:
    with socket.create_connection(('127.0.0.1', int(sys.argv[1])), timeout=1):
        pass
except OSError:
    sys.exit(1)
PY
    then ready=true; break; fi
    sleep 1
done
[[ "$ready" == true ]] || fail 'Proxy did not become ready within 30 attempts. Check its journal.'
