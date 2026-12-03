# Validation

This file separates what has been observed on a live installation from what the
repository's own checks prove. It is a snapshot, not a guarantee for other
machines.

## Live environment

| Item | Value |
| --- | --- |
| Host | Ubuntu 26.04.1 LTS, systemd user manager |
| Service | `codex-strip-proxy`, active and enabled |
| Listener | `127.0.0.1:8899`, owned by the service process |
| Proxy revision | pinned commit and SHA-256 recorded in `manifest.toml` |
| Codex provider | `AgentRouter`, `base_url = http://127.0.0.1:8899/v1` |

The live service was installed from the pinned upstream and the repository's
unit template. `request_dumping_disabled` is true and no `DUMP_DIR` is present
in the running environment.

## Verified live

| Check | Result |
| --- | --- |
| `bin/verify-proxy` | `PASS: local checks only` |
| Service state | loaded, active, running, enabled, no unexpected restarts |
| Process and listener | command matches the pinned arguments; single loopback listener |
| Hardening | `UMask=0077`, `NoNewPrivileges=yes`, request dumping disabled |
| Sanitizer | live proxy source passes extraction and execution |
| `bin/proxy-config --mode check` | selected provider already points at the proxy |
| Keyless forwarding probe | direct and proxied requests both return 401 with equivalent bodies |
| Authenticated turns | completed requests show `http=200` and a positive `stripped` count |
| Full desktop restart | configuration and service state persisted after a restart |

`stripped` counts vary by conversation. Earlier observations included 7, 10, and
12 fields, and later resumed traffic included 76, 5, and 79. These are records
from this machine, not expected values elsewhere.

## Package checks

| Check | Scope |
| --- | --- |
| `python3 -m unittest discover tests/` | unit and integration tests, including stubbed installer, probe, uninstall, checkout, and config paths |
| `bash ci/verify_files.sh --tracked` | every path in `manifest.toml` exists and is tracked |
| `bash -n` | every shell script parses |
| `py_compile` | every Python module, CLI, and test parses |
| Documentation examples | Bash blocks parse; the JSON example loads |

The test suite asserts that the manifest owns exactly the tracked files, so an
unregistered shipped file fails the run.

## What CI proves

The inventory job checks package completeness and repository consistency at a
commit. It does not hash contents, prove that upstream is safe, prove that a
clean-machine install succeeds, or prove that an authenticated turn completes.

## Not claimed

- No complete fresh installation has been run on a clean machine; the live
  service predates parts of the current orchestration.
- Ubuntu 24.04 compatibility is based on prerequisites, not a live test on that
  release.
- No new authenticated model test was run solely to validate these documents;
  the recorded traffic above is the evidence.
- `bin/verify-proxy` sends no API requests, restarts nothing, and does not treat
  old log lines as proof of a new completed turn.
- No guarantee is made for other relays, future payload shapes, profile or
  override setups, or WebSocket transport.
- ShellCheck is not part of these checks; `bash -n` validates syntax, not style
  or semantics.
