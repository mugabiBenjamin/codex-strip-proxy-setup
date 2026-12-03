#!/usr/bin/env bash
# Keyless forwarding check: direct upstream and local proxy must agree.
set -euo pipefail

fail() { printf 'STOP: %s\n' "$*" >&2; exit 1; }
for name in PORT UPSTREAM RUN; do
    [[ -n "${!name:-}" ]] || fail "probe.sh requires $name."
done
PACKAGE_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"

# Deliberately send no key. Do not use curl --fail: the expected 401 is an HTTP
# result. -q skips curlrc so a configured credential or --fail cannot mask it.
if ! direct_code="$(curl -q --silent --show-error --connect-timeout 10 --max-time 45 \
        --output "$RUN/direct-body.json" --write-out '%{http_code}' \
        --header 'Content-Type: application/json' --data '{}' "$UPSTREAM/v1/responses")"; then
    fail "Direct probe could not reach $UPSTREAM. Check network access and see $RUN/direct-body.json."
fi
if ! proxy_code="$(curl -q --silent --show-error --noproxy '*' --connect-timeout 10 --max-time 45 \
        --output "$RUN/proxy-body.json" --write-out '%{http_code}' \
        --header 'Content-Type: application/json' --data '{}' "http://127.0.0.1:$PORT/v1/responses")"; then
    fail "Proxy probe could not reach 127.0.0.1:$PORT. Check the service and see $RUN/proxy-body.json."
fi
printf 'Unauthenticated direct=%s proxy=%s\n' "$direct_code" "$proxy_code" | tee "$RUN/probe-status.txt"
[[ "$direct_code" == 401 && "$proxy_code" == 401 ]] \
    || fail "Expected 401 from both probes (direct=$direct_code proxy=$proxy_code). Config unchanged; inspect the saved results."
if ! reason="$(PYTHONPATH="$PACKAGE_ROOT" /usr/bin/python3 -m src.probe_compare \
        "$RUN/direct-body.json" "$RUN/proxy-body.json")"; then
    fail "Probe bodies differ (${reason:-no detail}). Config unchanged; inspect $RUN/direct-body.json and $RUN/proxy-body.json."
fi
