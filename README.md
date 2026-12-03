# codex-strip-proxy on Ubuntu

Codex sends OpenAI Responses traffic to AgentRouter. AgentRouter is
Azure-backed, and replaying conversation state can trigger cross-resource Azure
errors. `codex-strip-proxy` removes the resource-bound fields
(`previous_response_id`, item `id`, `encrypted*`) before forwarding.

This repository pins one audited upstream commit, installs it as a hardened
systemd user service, changes only the selected provider's `base_url`, and
verifies the result. The proxy source is not vendored; its SHA-256 is checked.
Profiles, config overrides, and WebSocket transport are not supported.

## Prerequisites

| Requirement | Detail |
| --- | --- |
| Ubuntu | 24.04 or newer with a working systemd user manager |
| Python | `/usr/bin/python3` 3.11+ with `tomllib` |
| Tools | `git`, `curl`, `iproute2` (`ss`); install with `sudo apt install git python3 curl iproute2` |
| Codex | Selected provider points at `https://agentrouter.org/v1` |
| Account | AgentRouter API key available to Codex (not handled here) |
| User | Run as your desktop user, never with `sudo` |

An OpenCode-only host needs no Codex configuration; see
[`opencode_proxy.md`](opencode_proxy.md).

```bash
bash ./installer/prereqs.sh
```

## Install

```bash
git clone https://github.com/mugabiBenjamin/codex-strip-proxy-setup.git
cd codex-strip-proxy-setup
bash ci/verify_files.sh --tracked
/usr/bin/python3 -m unittest discover tests/
bash ./installer/setup.sh
```

`setup.sh` previews the provider, checks prerequisites and inventory, clones and
checksums the pinned proxy, and prints its full source. Type `y` only after
reading it. It then installs the service, requires a keyless 401 from the direct
and proxied endpoints, applies the URL change, and saves evidence under
`~/.local/state/codex-strip-proxy/setup-*/`.

### Options

```bash
# Another unprivileged port
STRIP_PROXY_PORT=9900 bash ./installer/setup.sh

# Service only, for OpenCode without Codex
bash ./installer/setup.sh --service-only
```

`verify-proxy` infers the port from the running service; `proxy-config` needs
`--port 9900` when applying or checking that port. Check a busy port with
`ss -ltnp 'sport = :8899'`.

## Verify

### A. Service and local checks

```bash
/usr/bin/python3 ./bin/verify-proxy
systemctl --user status codex-strip-proxy --no-pager
ss -ltnp 'sport = :8899'
```

Expect `PASS: local checks only`, `active (running)`, `enabled`, and one
listener on `127.0.0.1:8899`. The verifier sends no API requests and always
reports the authenticated-turn and desktop-restart checks as `false`.

### B. Forwarding without a key

```bash
curl -q --silent --show-error --include --connect-timeout 10 --max-time 45 \
  --header 'Content-Type: application/json' --data '{}' \
  https://agentrouter.org/v1/responses

curl -q --silent --show-error --include --noproxy '*' --connect-timeout 10 --max-time 45 \
  --header 'Content-Type: application/json' --data '{}' \
  http://127.0.0.1:8899/v1/responses
```

Both must return 401 with equivalent bodies. Do not add `--fail`; 401 is the
expected keyless result.

### C. Authenticated turns and a full restart

1. Quit the desktop app with its Quit action (not `pkill -f codex`), then reopen
   it with the same credentials and confirm the provider URL:

   ```bash
   /usr/bin/python3 ./bin/proxy-config --mode check
   ```

2. Watch new log entries while you test:

   ```bash
   tail -n 0 -F "$HOME/.local/state/codex-strip-proxy/proxy.log"
   ```

3. Create harmless files, open that directory in Codex, and send both prompts:

   ```bash
   mkdir -p "$HOME/codex-strip-proxy-test"
   head -c 17 /dev/zero | tr '\0' x > "$HOME/codex-strip-proxy-test/small.txt"
   head -c 1024 /dev/zero | tr '\0' x > "$HOME/codex-strip-proxy-test/medium.txt"
   head -c 4096 /dev/zero | tr '\0' x > "$HOME/codex-strip-proxy-test/large.txt"
   ```

   - "Use a shell tool to list the files in this directory and their byte sizes.
     Do not modify anything."
   - "Which of those files is the largest?"

Expect `current_url` and `target_url` at the local proxy, correct tool output,
`http=200` lines, a positive strip count when replay state is present, and no
Azure resource error.

## Upgrade

```bash
git pull --ff-only
bash ./installer/setup.sh
```

A clean checkout on the expected origin is advanced to the newly pinned
revision; local changes are never discarded. If an existing unit differs from
the template, the installer leaves it alone. Move it aside deliberately and
reinstall:

```bash
systemctl --user disable --now codex-strip-proxy
mv ~/.config/systemd/user/codex-strip-proxy.service \
   ~/.config/systemd/user/codex-strip-proxy.service.old
systemctl --user daemon-reload
bash ./installer/setup.sh
```

## Uninstall

```bash
bash ./installer/uninstall.sh                 # dry run, changes nothing
bash ./installer/uninstall.sh --apply         # type confirm
bash ./installer/uninstall.sh --apply --purge # also remove checkout and state
```

Uninstall restores the direct provider URL first, then stops and removes the
service. Configuration backups are never deleted.

## Troubleshooting

| Symptom | Cause | Action |
| --- | --- | --- |
| `service is not installed` | Installer has not run | Run `bash installer/setup.sh` |
| `service is not running` | Stopped or crashed | `systemctl --user start codex-strip-proxy` |
| `config not found` | Wrong `CODEX_HOME` | Set `CODEX_HOME` or pass `--config` |
| `invalid TOML in ...` | Broken config | Fix it; backups are beside it |
| `existing checkout has local changes` | Edited checkout | Review or discard with Git |
| `Expected 401 from both probes` | Upstream or proxy failure | Compare bodies in the evidence directory |
| `Port ... occupied` | Another process listens | Choose another port |
| Codex works, log is empty | Provider URL bypasses the proxy | `proxy-config --mode apply` |
| 503 with `http=503` | Model or upstream channel unavailable | Confirm the model ID in AgentRouter |

## Guides

- [`W11_agentRouter_guide.md`](W11_agentRouter_guide.md): Windows 11, WSL2,
  Ubuntu, and the Codex desktop app.
- [`opencode_proxy.md`](opencode_proxy.md): OpenCode on the same proxy.
- [`VALIDATION.md`](VALIDATION.md): observed results and scope.
