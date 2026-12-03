#!/usr/bin/env bash
# Remove the codex-strip-proxy user service and restore the direct provider URL.
# Dry-run by default: nothing changes unless --apply is given and confirmed.
set -euo pipefail

fail() { printf 'STOP: %s\n' "$*" >&2; exit 1; }
usage() { printf 'Usage: bash installer/uninstall.sh [--apply] [--purge] [--dry-run]\n'; }

apply=false
purge=false
for argument in "$@"; do
    case "$argument" in
        --apply) apply=true ;;
        --purge) purge=true ;;
        --dry-run) apply=false ;;
        -h|--help) usage; exit 0 ;;
        *) usage >&2; exit 2 ;;
    esac
done
if [[ "$purge" == true && "$apply" != true ]]; then
    usage >&2
    printf 'STOP: --purge requires --apply.\n' >&2
    exit 2
fi

[[ "$EUID" -ne 0 ]] || fail 'Run as your desktop user, without sudo.'

HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PACKAGE_ROOT="$(cd -- "$HERE/.." && pwd)"
DIR="$HOME/.local/share/codex-strip-proxy"
STATE="$HOME/.local/state/codex-strip-proxy"
UNIT="$HOME/.config/systemd/user/codex-strip-proxy.service"
CFG="${CODEX_HOME:-$HOME/.codex}/config.toml"

act() {
    if [[ "$apply" == true ]]; then
        printf '+ %s\n' "$*"
        "$@"
    else
        printf 'would %s\n' "$*"
    fi
}

# Refuse anything the installer would not have created.
if [[ -L "$UNIT" ]]; then
    fail "service file is a symlink, refusing to touch it: $UNIT"
fi
if [[ -e "$UNIT" && ! -f "$UNIT" ]]; then
    fail "service file is not a regular file, refusing to touch it: $UNIT"
fi
if [[ -f "$UNIT" ]] && ! grep -q 'codex_strip_proxy.py' "$UNIT"; then
    fail "service file does not reference the installed proxy: $UNIT"
fi

if [[ "$apply" == true ]]; then
    printf 'This will remove the codex-strip-proxy user service'
    [[ "$purge" == true ]] && printf ', its checkout, and its state'
    printf ' and restore the direct provider URL.\n'
    read -r -p 'Type confirm to continue: ' answer
    [[ "$answer" == confirm ]] || fail 'Cancelled; nothing changed.'
    if [[ "$purge" == true ]]; then
        read -r -p "Type purge to also delete $DIR and $STATE: " answer
        [[ "$answer" == purge ]] || fail 'Cancelled; nothing changed.'
    fi
fi

# Restore the provider URL first so a refusal leaves the service untouched.
if [[ -f "$CFG" ]]; then
    if [[ "$apply" == true ]]; then
        printf '+ restoring the selected provider URL in %s\n' "$CFG"
        /usr/bin/python3 "$PACKAGE_ROOT/bin/proxy-config" --config "$CFG" --mode restore
    else
        printf 'would restore the selected provider URL in %s\n' "$CFG"
    fi
else
    printf 'no Codex config at %s; skipping the provider URL restore\n' "$CFG"
fi

if [[ -f "$UNIT" ]]; then
    act systemctl --user disable --now codex-strip-proxy
    act rm -f "$UNIT"
    act systemctl --user daemon-reload
else
    printf 'no service unit at %s\n' "$UNIT"
fi

if [[ "$purge" == true ]]; then
    act rm -rf "$DIR" "$STATE"
fi

if [[ "$apply" == true ]]; then
    printf '\nUninstalled. Codex configuration backups are kept.\n'
else
    printf '\nDry run only. Re-run with --apply to make these changes.\n'
fi
