#!/usr/bin/env bash
# Orchestration only: sequence the reviewed install phases.
set -euo pipefail
umask 077
trap 'printf "Setup stopped during %s at line %s. Read the error above; partial files are retained.\n" "${phase:-startup}" "$LINENO" >&2' ERR

fail() { printf 'STOP: %s\n' "$*" >&2; exit 1; }
usage() { printf 'Usage: bash installer/setup.sh [--service-only]\n'; }

case "$#:${1-}" in
    0:) service_only=false ;;
    1:--service-only) service_only=true ;;
    1:-h|1:--help) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
esac

HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PACKAGE_ROOT="$(cd -- "$HERE/.." && pwd)"
export PACKAGE_ROOT

# Load shared values through src.manifest, the package's only manifest reader.
manifest_env="$(PYTHONPATH="$PACKAGE_ROOT" /usr/bin/python3 - <<'PY'
import shlex
from src import manifest
values = {
    'COMMIT': manifest.COMMIT,
    'SHA256': manifest.SHA256,
    'UPSTREAM': manifest.UPSTREAM,
    'REPO': manifest.REPOSITORY,
    'DEFAULT_PORT': manifest.DEFAULT_PORT,
}
for name, value in values.items():
    print(f'export {name}={shlex.quote(str(value))}')
PY
)"
eval "$manifest_env"

[[ "$EUID" -ne 0 ]] || fail 'Run as your desktop user, without sudo.'
PORT="${STRIP_PROXY_PORT:-$DEFAULT_PORT}"
[[ "$PORT" =~ ^[1-9][0-9]{3,4}$ ]] || fail 'STRIP_PROXY_PORT must be a decimal port from 1024 to 65535.'
(( PORT >= 1024 && PORT <= 65535 )) || fail 'Port is out of range.'

for file in "$HERE/prereqs.sh" "$HERE/service_install.sh" "$HERE/probe.sh" \
            "$PACKAGE_ROOT/bin/proxy-config" "$PACKAGE_ROOT/bin/verify-proxy" \
            "$PACKAGE_ROOT/templates/codex-strip-proxy.service.tmpl"; do
    [[ -f "$file" ]] || fail "Missing package file: $file"
done

DIR="$HOME/.local/share/codex-strip-proxy"
STATE="$HOME/.local/state/codex-strip-proxy"
UNIT="$HOME/.config/systemd/user/codex-strip-proxy.service"
TEMPLATE="$PACKAGE_ROOT/templates/codex-strip-proxy.service.tmpl"
export PORT UPSTREAM COMMIT SHA256 REPO DIR UNIT TEMPLATE

# Preview before downloading or changing anything. Does not print API keys.
# A service-only host has no Codex configuration to preview or edit.
if [[ "$service_only" == false ]]; then
    phase='configuration preview'
    /usr/bin/python3 "$PACKAGE_ROOT/bin/proxy-config" --port "$PORT" --mode check
fi

phase='prerequisites'
bash "$HERE/prereqs.sh"
phase='shipped-file inventory'
bash "$PACKAGE_ROOT/ci/verify_files.sh"

mkdir -p "$STATE" "$(dirname -- "$DIR")" "$(dirname -- "$UNIT")"
RUN="$(mktemp -d "$STATE/setup-XXXXXXXX")"
export RUN
printf 'Setup evidence directory: %s\n' "$RUN"

phase='proxy download and service install'
bash "$HERE/service_install.sh"
phase='keyless forwarding probe'
bash "$HERE/probe.sh"

phase='service verification'
/usr/bin/python3 "$PACKAGE_ROOT/bin/verify-proxy" --port "$PORT" --service-only \
    | tee "$RUN/service-check.json"

if [[ "$service_only" == true ]]; then
    printf '\nProxy service installed and locally checked. Saved evidence: %s\n' "$RUN"
    printf 'Continue with the OpenCode setup and authenticated checks in opencode_proxy.md.\n'
else
    phase='provider URL update'
    /usr/bin/python3 "$PACKAGE_ROOT/bin/proxy-config" --port "$PORT" --mode apply \
        | tee "$RUN/config-change.json"
    phase='final verification'
    /usr/bin/python3 "$PACKAGE_ROOT/bin/verify-proxy" --port "$PORT" \
        | tee "$RUN/final-check.json"
    printf '\nInstalled and locally checked. Saved evidence: %s\n' "$RUN"
    printf 'Complete the authenticated Codex and desktop restart checks in README.md.\n'
fi
