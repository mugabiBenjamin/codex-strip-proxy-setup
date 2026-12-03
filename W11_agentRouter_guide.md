# Codex on Windows 11 through WSL2

This guide connects the ChatGPT desktop app on Windows 11 to AgentRouter
through the codex-strip-proxy service running in Ubuntu on WSL2. Use it when
you want the Codex desktop app, not OpenCode.

For the shared install, verification, upgrade, and uninstall procedures, see
[`README.md`](README.md). This guide covers what is specific to Windows and
WSL2.

## 1. Architecture

```text
Windows 11
  ChatGPT desktop app / Codex
    |
    |  config.toml: base_url = http://127.0.0.1:8899/v1
    v
  WSL2 localhost forwarding
    |
    v
  Ubuntu (systemd user service: codex-strip-proxy)
    |
    |  removes previous_response_id, item id, encrypted* fields
    v
  https://agentrouter.org/v1
```

The proxy listens only on `127.0.0.1:8899` inside Ubuntu. WSL2 forwards
Windows `localhost` to it, so the desktop app and the service share one host
name without exposing the port on the network.

## 2. Prerequisites

- Windows 11 with virtualization enabled.
- PowerShell opened as Administrator for installation commands.
- An AgentRouter API key and a model the account can use.
- The ChatGPT desktop app installed on Windows.

## 3. Configure the API key in Windows

Store the key as a Windows user environment variable so the desktop app can
read it. Replace the placeholder with your own key.

```powershell
[Environment]::SetEnvironmentVariable(
    "CODEX_GATEWAY_API_KEY",
    "<agentrouter-api-key>",
    "User"
)
[Environment]::GetEnvironmentVariable("CODEX_GATEWAY_API_KEY", "User")
```

Do not paste the key into source control, screenshots, or chat.

## 4. Configure the Codex provider

Edit the Codex configuration on Windows:

```text
C:\Users\<windows-user>\.codex\config.toml
```

Keep any existing settings and make the selected provider match this block:

```toml
model_provider = "AgentRouter"

[model_providers.AgentRouter]
name = "AgentRouter"
base_url = "https://agentrouter.org/v1"
env_key = "CODEX_GATEWAY_API_KEY"
wire_api = "responses"
```

Notes:

- `env_key` names the environment variable; it is not the key itself.
- `wire_api` must be `responses`. The proxy does not support WebSockets.
- Keep a copy of the file before editing. The installer creates its own backup
  when it changes the URL.
- If you use profiles or another `CODEX_HOME`, identify the effective config
  first. This package refuses profile-based configurations.

## 5. Install WSL2 and Ubuntu

```powershell
wsl --install -d Ubuntu-24.04
wsl --list --verbose
wsl -d Ubuntu-24.04
```

Complete the first-launch Ubuntu user creation. If the distribution reports
version 1, convert it before continuing:

```powershell
wsl --set-version Ubuntu-24.04 2
```

WSL2 is required for the systemd user service and for localhost forwarding.

## 6. Enable systemd in Ubuntu

Check whether Ubuntu already runs systemd as PID 1 and whether the user manager
is reachable:

```bash
ps -p 1 -o comm=
systemctl --user show-environment >/dev/null
```

If PID 1 is not `systemd`, edit the WSL configuration:

```bash
sudo nano /etc/wsl.conf
```

Add the boot section, keeping any existing settings:

```ini
[boot]
systemd=true
```

Save, then restart WSL from PowerShell:

```powershell
wsl --shutdown
```

Reopen Ubuntu and verify:

```bash
systemd --version
systemctl --user status
```

`State: running` means the user manager is ready.

## 7. Install Linux tools

```bash
sudo apt update
sudo apt install git python3 curl iproute2
bash ./installer/prereqs.sh
```

The repository's prerequisite check also confirms Python 3.11+ with `tomllib`.

## 8. Clone into the Linux filesystem

Clone under the Ubuntu home directory, not under `/mnt/c`. A Windows-mounted
checkout can be stored with CRLF line endings, which breaks shell scripts with
errors such as `set: pipefail: invalid option name`.

```bash
cd ~
git clone https://github.com/mugabiBenjamin/codex-strip-proxy-setup.git
cd codex-strip-proxy-setup
git switch main
bash ci/verify_files.sh --tracked
/usr/bin/python3 -m unittest discover tests/
```

The inventory check must pass and the test suite must report no failures.

## 9. Point CODEX_HOME at the Windows configuration

The installer edits the configuration used by the desktop app. Point
`CODEX_HOME` at the Windows `.codex` directory for the current shell:

```bash
export CODEX_HOME="/mnt/c/Users/<windows-user>/.codex"
ls -l "$CODEX_HOME/config.toml"
/usr/bin/python3 ./bin/proxy-config --mode check
```

The preview is read-only. It should report provider `AgentRouter` and
`changed: false`.

To keep the setting across shells, add the export to `~/.bashrc` and reload it:

```bash
echo 'export CODEX_HOME="/mnt/c/Users/<windows-user>/.codex"' >> ~/.bashrc
source ~/.bashrc
```

Notes:

- Quit Codex before applying the change. The app can rewrite `config.toml`.
- The editor refuses symlinks, profiles, non-regular files, and concurrent
  changes.
- If the Windows-backed file fails the ownership or hard-link check, use a
  Linux-side `CODEX_HOME` or review the mount options before continuing.

## 10. Install the proxy

```bash
bash ./installer/setup.sh
```

The installer runs these phases and stops at the first failure:

1. Preview the provider and target URL.
2. Check prerequisites and the shipped-file inventory.
3. Clone the pinned proxy, verify its SHA-256, and print its full source.
4. Ask for approval: `Continue with this reviewed script? [y/N]`.
5. Install and start the hardened user service.
6. Require a keyless 401 from the direct and proxied endpoints.
7. Rewrite only the selected provider's `base_url` to
   `http://127.0.0.1:8899/v1`.
8. Run the read-only verifier and save evidence.

Enter `y` only after reviewing the printed source. Never run the installer with
`sudo`.

If port 8899 is busy, choose another unprivileged port and use it consistently:

```bash
ss -ltnp 'sport = :8899'
STRIP_PROXY_PORT=9900 bash ./installer/setup.sh
```

## 11. Verify the service and forwarding

```bash
/usr/bin/python3 ./bin/verify-proxy
systemctl --user status codex-strip-proxy --no-pager
ss -ltnp 'sport = :8899'
journalctl --user -u codex-strip-proxy -n 20 --no-pager
```

Expected:

- `PASS: local checks only`.
- `Active: active (running)` and `enabled`.
- One listener on `127.0.0.1:8899`.
- No request-dumping variable.

Check forwarding without a key. Both requests must return 401 with equivalent
bodies:

```bash
curl -q --silent --show-error --include --connect-timeout 10 --max-time 45 \
  --header 'Content-Type: application/json' --data '{}' \
  https://agentrouter.org/v1/responses

curl -q --silent --show-error --include --noproxy '*' --connect-timeout 10 --max-time 45 \
  --header 'Content-Type: application/json' --data '{}' \
  http://127.0.0.1:8899/v1/responses
```

## 12. Restart the desktop app completely

Closing a window may leave background processes running. Use the app's Quit
action, not `pkill -f codex`. Reopen it from the Start menu, then confirm the
configuration still points at the proxy:

```bash
export CODEX_HOME="/mnt/c/Users/<windows-user>/.codex"
/usr/bin/python3 ./bin/proxy-config --mode check
```

Start watching new log entries in another Ubuntu terminal:

```bash
tail -n 0 -F "$HOME/.local/state/codex-strip-proxy/proxy.log"
```

## 13. Functional test

Create harmless files in Ubuntu:

```bash
mkdir -p "$HOME/codex-strip-proxy-test"
head -c 17 /dev/zero | tr '\0' x > "$HOME/codex-strip-proxy-test/small.txt"
head -c 1024 /dev/zero | tr '\0' x > "$HOME/codex-strip-proxy-test/medium.txt"
head -c 4096 /dev/zero | tr '\0' x > "$HOME/codex-strip-proxy-test/large.txt"
```

Open that directory in Codex. From PowerShell you can open Explorer there:

```powershell
explorer.exe "\\wsl.localhost\Ubuntu\home\<ubuntu-user>\codex-strip-proxy-test"
```

In one chat, send:

1. "Use a shell tool to list the files in this directory and their byte sizes.
   Do not modify anything."
2. "Which of those files is the largest?"

Expected results:

- The tool call lists the three files with correct sizes.
- The follow-up identifies `large.txt` as the largest at 4,096 bytes.
- Both turns complete in the same conversation.
- No Azure cross-resource error appears.

## 14. Read the proxy log

Each line has this shape:

```text
2026-11-17 10:12:43 /v1/responses http=200 stripped=13 req=119096B
```

| Field | Meaning |
| --- | --- |
| `http=200` | The upstream request succeeded |
| `http=401` | No usable credential reached AgentRouter |
| `http=503` | Model or upstream channel unavailable, or a bad model ID |
| `stripped=N` | Fields removed from that request; `0` is normal |

`stripped` counts vary by conversation and are not a fixed target. A positive
count on a later turn shows replay state was removed. `stripped=0` alone is not
an error.

## 15. Troubleshooting

| Symptom | Cause | Action |
| --- | --- | --- |
| `set: pipefail: invalid option name` | CRLF checkout from `/mnt/c` | Clone under `~` and re-check out |
| `Cannot reach your user systemd manager` | systemd disabled | Set `[boot] systemd=true` and `wsl --shutdown` |
| `Port ... occupied` | Another process uses the port | `ss -ltnp 'sport = :8899'`, then choose another port |
| App returns 401 | Key not visible to the app | Recheck the Windows environment variable and `env_key` |
| App works, log is empty | App still uses the direct URL | Quit it, confirm `proxy-config --mode check`, reopen |
| `config not found` | Wrong `CODEX_HOME` | Export the Windows `.codex` path again |
| `invalid TOML in ...` | Broken config | Fix it; backups are next to the file |
| `existing checkout has local changes` | Edited checkout | Review or discard with Git |
| `service is not running` | WSL restarted or service stopped | `systemctl --user start codex-strip-proxy` |
| `DropInPaths` is not empty | Extra systemd overrides | Inspect and remove the drop-in before verifying |
| Windows cannot reach the proxy | WSL localhost forwarding failed | `wsl --shutdown`, reopen Ubuntu, recheck `ss` |
| `503` despite a working key | Model ID unavailable | Confirm the model in the AgentRouter account |

## 16. Upgrade and uninstall

Upgrade from the checkout:

```bash
git pull --ff-only
bash ./installer/setup.sh
```

A clean checkout is advanced to the newly pinned revision. Local changes are
never discarded. See [`README.md`](README.md) for the unit-file rollback steps.

Uninstall with a dry run first:

```bash
bash ./installer/uninstall.sh
bash ./installer/uninstall.sh --apply
```

## 17. Completion checklist

- [ ] WSL2 runs Ubuntu with systemd.
- [ ] Linux tools and the repository's prerequisites pass.
- [ ] The repository is cloned inside the Linux filesystem.
- [ ] `CODEX_HOME` points at the Windows configuration and the preview passes.
- [ ] The installer was reviewed and approved with `y`.
- [ ] `verify-proxy` reports `PASS: local checks only`.
- [ ] Both keyless probes return 401.
- [ ] The desktop app was fully restarted.
- [ ] Both prompts complete with correct tool output.
- [ ] New log lines show `http=200`.
- [ ] No Azure resource error appears.

## 18. Maintenance

- Keep the AgentRouter key private.
- Keep configuration backups until you are sure you no longer need them.
- Keep the proxy listening only on loopback.
- Start Ubuntu and let the user service start before using Codex after
  `wsl --shutdown`.
- Update the checkout before reinstalling so the installer and unit template
  match.
- Investigate repeated 503 responses as an upstream or model problem first.
