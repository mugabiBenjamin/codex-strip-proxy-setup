# OpenCode on the codex-strip-proxy service

This guide points OpenCode at AgentRouter through the local codex-strip-proxy
service on Ubuntu. Use it when you run OpenCode instead of, or alongside, the
Codex desktop app.

For installing, upgrading, and uninstalling the service itself, see
[`README.md`](README.md). This guide covers the OpenCode-specific configuration
and tests.

## 1. Architecture

```text
OpenCode
  |
  |  opencode.json: provider baseURL = http://127.0.0.1:8899/v1
  v
codex-strip-proxy (systemd user service, loopback only)
  |
  |  removes previous_response_id, item id, encrypted* fields
  v
https://agentrouter.org/v1
```

OpenCode speaks the OpenAI Responses API through `@ai-sdk/openai`. The proxy
listens only on `127.0.0.1:8899`; nothing is exposed on the network.

## 2. Prerequisites

- Ubuntu with a working systemd user manager (native Ubuntu or WSL2).
- `/usr/bin/python3` 3.11+, `git`, `curl`, and `iproute2`.
- An AgentRouter API key and a model your account can use.
- OpenCode installed for your user.

## 3. Install or verify the proxy

If the proxy is already installed and healthy, skip to section 4.

On a host with no Codex configuration, install the service only:

```bash
git clone https://github.com/mugabiBenjamin/codex-strip-proxy-setup.git
cd codex-strip-proxy-setup
bash ci/verify_files.sh --tracked
/usr/bin/python3 -m unittest discover tests/
bash ./installer/setup.sh --service-only
```

Confirm the service and its listener:

```bash
/usr/bin/python3 ./bin/verify-proxy --service-only
ss -ltnp 'sport = :8899'
```

Expect `PASS: local checks only` and a single listener owned by the proxy on
`127.0.0.1:8899`.

To use a different port, install and configure with the same value:

```bash
STRIP_PROXY_PORT=9900 bash ./installer/setup.sh --service-only
```

Then replace `8899` with `9900` in `opencode.json`.

## 4. Store the API key

Keep the key in an environment variable that OpenCode inherits. Add it to your
shell configuration:

```bash
printf '\nexport CODEX_GATEWAY_API_KEY="%s"\n' '<agentrouter-api-key>' >> ~/.bashrc
source ~/.bashrc
```

Confirm it is present without printing the value:

```bash
[[ -n "$CODEX_GATEWAY_API_KEY" ]] && echo 'key is set'
```

Do not put the key directly in `opencode.json`, shell history, screenshots, or
source control.

## 5. Create the OpenCode configuration

Create the configuration directory and file:

```bash
mkdir -p ~/.config/opencode
```

Write `~/.config/opencode/opencode.json`:

```json
{
  "$schema": "https://opencode.ai/config.json",
  "provider": {
    "AgentRouter-openai-gateway": {
      "npm": "@ai-sdk/openai",
      "name": "AgentRouter via Codex Strip Proxy",
      "options": {
        "baseURL": "http://127.0.0.1:8899/v1",
        "apiKey": "{env:CODEX_GATEWAY_API_KEY}"
      },
      "models": {
        "gpt-5.6-sol": {
          "name": "GPT-5.6 Sol"
        },
        "gpt-6.1-sol": {
          "name": "GPT-6.1 Sol"
        }
      }
    }
  },
  "model": "AgentRouter-openai-gateway/gpt-6.1-sol"
}
```

Key settings:

| Setting | Meaning |
| --- | --- |
| `npm` | `@ai-sdk/openai` selects the Responses API implementation |
| `options.baseURL` | Sends requests to the local proxy |
| `options.apiKey` | Reads the key from the environment; it is not the key itself |
| `models` | Registers the model identifiers your account supports |
| `model` | Sets the default model |

Do not use `@ai-sdk/openai-compatible` here; it speaks Chat Completions, not the
Responses API. Do not edit `~/.codex/config.toml` for OpenCode; that file
belongs to Codex.

Validate the JSON before starting OpenCode:

```bash
/usr/bin/python3 -m json.tool ~/.config/opencode/opencode.json >/dev/null \
  && echo 'valid JSON'
```

## 6. Model identifiers

The two identifiers in the example were tested against this proxy. AgentRouter's
catalogue can change, so confirm that each identifier is available to your
account. An unavailable model can return HTTP 503 even when the proxy and
authentication are correct.

To add a model, register it under `models` with the provider's exact identifier
and optionally a display name. Keep the default `model` pointing at an entry
that exists.

## 7. Start OpenCode and authenticate

```bash
opencode
```

The default model should read `GPT-6.1 Sol`. Connect the provider:

```text
/connect
```

Select `AgentRouter-openai-gateway`, choose API-key authentication, and enter
your AgentRouter key. The key is stored in OpenCode's credential store. Repeat
this step if OpenCode ever reports a missing token (`未提供令牌`) and the proxy
log shows `http=401`.

## 8. Confirm model discovery

Inside OpenCode:

```text
/models
```

Both `AgentRouter-openai-gateway/gpt-5.6-sol` and
`AgentRouter-openai-gateway/gpt-6.1-sol` should be listed and selectable.

If they are missing, confirm the file is at `~/.config/opencode/opencode.json`,
the key is `"provider"` (singular), the identifiers are spelled exactly, the
JSON is valid, and OpenCode was restarted.

## 9. Test authenticated traffic

In a second Ubuntu terminal, watch new log lines:

```bash
tail -n 0 -F "$HOME/.local/state/codex-strip-proxy/proxy.log"
```

In OpenCode, send a short prompt, then a follow-up in the same conversation.
Expect:

- A normal response in OpenCode.
- `http=200` lines in the proxy log.
- A positive `stripped` count once the conversation carries replay state.
- No Azure cross-resource error.

A single test is not enough to prove stripping works; the follow-up turn is what
carries prior response state.

## 10. Read the proxy log

```text
2026-11-17 10:12:43 /v1/responses http=200 stripped=13 req=119096B
```

| Field | Meaning |
| --- | --- |
| `http=200` | Upstream request succeeded |
| `http=401` | No valid credential reached AgentRouter |
| `http=503` | Model or upstream channel unavailable, or a bad model ID |
| `stripped=N` | Resource-bound fields removed from that request |

`stripped=0` is normal on a first turn and is not an error. The count varies by
conversation.

## 11. Troubleshooting

| Symptom | Cause | Action |
| --- | --- | --- |
| `opencode: command not found` | OpenCode not on `PATH` | Install OpenCode for your user and reopen the shell |
| Models do not appear | Wrong file, key, or identifier | Check `opencode.json`, validate JSON, restart |
| `未提供令牌` and `http=401` | OpenCode has no credential | Run `/connect` and supply the key |
| `http=401` after connecting | Key not passed upstream | Recheck `CODEX_GATEWAY_API_KEY` and the `/connect` entry |
| `http=503` | Model unavailable | Confirm the model ID in your AgentRouter account |
| OpenCode cannot connect | Proxy stopped or on another port | `verify-proxy --service-only`, then `ss -ltnp 'sport = :8899'` |
| OpenCode works, log is empty | `baseURL` bypasses the proxy | Use `http://127.0.0.1:8899/v1` |
| `service is not installed` | Service was never installed | `bash installer/setup.sh --service-only` |
| `service is not running` | WSL restarted or service stopped | `systemctl --user start codex-strip-proxy` |

## 12. Checklist

- [ ] The proxy service is installed and reports `PASS: local checks only`.
- [ ] One listener exists on `127.0.0.1:8899`.
- [ ] `CODEX_GATEWAY_API_KEY` is set for the shell that starts OpenCode.
- [ ] `~/.config/opencode/opencode.json` is valid and points at the proxy.
- [ ] `/connect` completed for `AgentRouter-openai-gateway`.
- [ ] `/models` lists the registered identifiers.
- [ ] A prompt and a follow-up both return `http=200`.
- [ ] No Azure cross-resource error appears.

## 13. Maintenance

- Keep the key private and out of configuration files.
- Keep the proxy on loopback; never bind it to a public interface.
- After `wsl --shutdown`, start Ubuntu and let the user service come up before
  using OpenCode.
- Update the checkout and re-run the installer before changing the proxy
  revision, so the service template and the proxy stay in sync.
- Treat repeated 503 responses as an upstream or model problem first.
