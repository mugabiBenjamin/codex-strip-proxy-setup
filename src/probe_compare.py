#!/usr/bin/env python3
"""Compare two probe responses for the keyless forwarding check.

Error bodies can carry request-scoped fields that legitimately change between
calls. Compare JSON after dropping those fields; fall back to a byte
comparison for non-JSON bodies. Status codes are checked by the caller.
"""
import json
from pathlib import Path
import sys

# Request-scoped fields that may differ between two identical requests.
VOLATILE = frozenset({'request_id', 'requestId', 'trace_id', 'traceId', 'created', 'created_at'})


def normalize(value):
    """Return value with volatile keys removed at every depth."""
    if isinstance(value, dict):
        return {key: normalize(item) for key, item in value.items() if key not in VOLATILE}
    if isinstance(value, list):
        return [normalize(item) for item in value]
    return value


def equivalent(left: bytes, right: bytes):
    """Return (equal, reason) for two response bodies."""
    try:
        left_json = json.loads(left)
        right_json = json.loads(right)
    except (ValueError, UnicodeDecodeError):
        return left == right, 'byte comparison'
    if normalize(left_json) == normalize(right_json):
        return True, 'normalized json comparison'
    return False, 'json bodies differ after removing volatile fields'


def main(argv):
    if len(argv) != 2:
        print('usage: probe_compare DIRECT_BODY PROXY_BODY', file=sys.stderr)
        return 2
    equal, reason = equivalent(Path(argv[0]).read_bytes(), Path(argv[1]).read_bytes())
    if not equal:
        print('STOP: probe bodies differ (' + reason + ')', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
