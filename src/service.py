#!/usr/bin/env python3
"""Query the installed codex-strip-proxy user service through systemd."""
import subprocess

UNIT = 'codex-strip-proxy'


def query(properties):
    """Return the requested `systemctl --user show` properties as a dict."""
    args = ['systemctl', '--user', 'show', UNIT]
    for prop in properties:
        args.extend(['-p', prop])
    output = subprocess.check_output(args, text=True)
    return dict(line.split('=', 1) for line in output.splitlines() if '=' in line)


def assert_property(service, key, expected):
    """Raise ValueError when a parsed service property differs from expected."""
    actual = service.get(key)
    if actual != expected:
        raise ValueError(f'Unexpected service {key}: {actual!r} (expected {expected!r})')


def port_from_command(command, script, default):
    """Return the port following script in a NUL-split process command line.

    Falls back to default when the command line does not carry a numeric port
    after the expected script path, so verification reports a mismatch rather
    than failing on parsing.
    """
    parts = [part.decode() if isinstance(part, bytes) else str(part) for part in command if part]
    try:
        return int(parts[parts.index(str(script)) + 1])
    except (ValueError, IndexError):
        return default
