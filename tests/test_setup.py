"""Exercise the setup entry point with a temporary home and stubbed services."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import tomllib
import unittest


ROOT = Path(__file__).resolve().parents[1]
CONFIG = b'''model_provider = "gateway"

[model_providers.gateway]
base_url = "https://agentrouter.org/v1" # preserve this comment
env_key = "TEST_API_KEY"
wire_api = "responses"
'''


@unittest.skipIf(os.geteuid() == 0, 'the installer requires an unprivileged user')
class SetupTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='strip-proxy-setup-test-')
        self.addCleanup(temporary.cleanup)
        base = Path(temporary.name)
        self.home = base / 'home'
        self.package = base / 'package'
        self.config = self.home / 'custom codex home' / 'config.toml'
        self.events = base / 'events'
        commands = base / 'commands'
        commands.mkdir()
        self.env = dict(os.environ, HOME=str(self.home), CODEX_HOME=str(self.config.parent),
                        EVENTS=str(self.events), PATH=f'{commands}:{os.environ["PATH"]}',
                        PYTHONDONTWRITEBYTECODE='1')
        self.env.pop('STRIP_PROXY_PORT', None)
        shipped_files = tomllib.loads((ROOT / 'manifest.toml').read_text())['package']['owned_files']
        for name in shipped_files:
            target = self.package / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, target)
        (self.package / 'installer/prereqs.sh').write_text(
            'printf "prereqs\\n" >> "$EVENTS"\n')
        (self.package / 'installer/service_install.sh').write_text(
            'printf "install %s\\n" "$PORT" >> "$EVENTS"\n')
        (self.package / 'bin/verify-proxy').write_text('''
import json
import os
from pathlib import Path
import sys
import tomllib

config = Path(os.environ['CODEX_HOME']) / 'config.toml'
url = 'missing'
if config.is_file():
    url = tomllib.loads(config.read_text())['model_providers']['gateway']['base_url']
with open(os.environ['EVENTS'], 'a') as log:
    print('verify', *sys.argv[1:], url, file=log)
print(json.dumps({'result': 'PASS: local checks only'}))
''')
        curl = commands / 'curl'
        curl.write_text('''#!/usr/bin/python3
import os
from pathlib import Path
import sys

args = sys.argv[1:]
assert args[0] == '-q'
url = args[-1]
local = url.startswith('http://127.0.0.1:')
if local:
    assert args[args.index('--noproxy') + 1] == '*'
with open(os.environ['EVENTS'], 'a') as log:
    print('probe', url, file=log)
Path(args[args.index('--output') + 1]).write_text('{"message":"missing token"}')
print(os.environ.get('TEST_PROXY_STATUS', '401') if local else '401', end='')
''')
        curl.chmod(0o700)

    def setup(self, *args, **overrides):
        return subprocess.run(
            ['bash', str(self.package / 'installer/setup.sh'), *args],
            cwd=self.package, env=dict(self.env, **overrides), capture_output=True,
            text=True, timeout=10)

    def write_config(self):
        self.config.parent.mkdir(parents=True)
        self.config.write_bytes(CONFIG)

    def evidence(self):
        state = self.home / '.local/state/codex-strip-proxy'
        return next(state.glob('setup-*'))

    def test_service_only_without_codex_config(self):
        result = self.setup('--service-only')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.events.read_text().splitlines(), [
            'prereqs',
            'install 8899',
            'probe https://agentrouter.org/v1/responses',
            'probe http://127.0.0.1:8899/v1/responses',
            'verify --port 8899 --service-only missing',
        ])
        self.assertFalse(self.config.parent.exists())
        self.assertTrue((self.evidence() / 'service-check.json').is_file())
        self.assertFalse((self.evidence() / 'config-change.json').exists())
        self.assertIn('opencode_proxy.md', result.stdout)

    def test_default_verifies_service_before_changing_only_the_provider_url(self):
        self.write_config()
        result = self.setup()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertLess(result.stdout.index('"mode": "check"'),
                        result.stdout.index('Setup evidence directory'))
        self.assertEqual(self.events.read_text().splitlines()[-2:], [
            'verify --port 8899 --service-only https://agentrouter.org/v1',
            'verify --port 8899 http://127.0.0.1:8899/v1',
        ])
        self.assertEqual(self.config.read_bytes(),
                         CONFIG.replace(b'https://agentrouter.org/v1', b'http://127.0.0.1:8899/v1'))
        change = json.loads((self.evidence() / 'config-change.json').read_text())
        self.assertEqual(Path(change['backup']).read_bytes(), CONFIG)
        self.assertTrue((self.evidence() / 'final-check.json').is_file())

    def test_default_requires_a_codex_config_before_installing(self):
        result = self.setup()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('existing regular file', result.stderr)
        self.assertFalse(self.events.exists())

    def test_service_only_uses_the_custom_port(self):
        result = self.setup('--service-only', STRIP_PROXY_PORT='9900')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.events.read_text().splitlines()[1:], [
            'install 9900',
            'probe https://agentrouter.org/v1/responses',
            'probe http://127.0.0.1:9900/v1/responses',
            'verify --port 9900 --service-only missing',
        ])

    def test_failed_forwarding_probe_leaves_codex_config_and_backups_alone(self):
        self.write_config()
        result = self.setup(TEST_PROXY_STATUS='503')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Expected 401 from both probes', result.stderr)
        self.assertEqual(self.config.read_bytes(), CONFIG)
        self.assertEqual(list(self.config.parent.iterdir()), [self.config])
        self.assertFalse((self.evidence() / 'service-check.json').exists())
        self.assertEqual((self.evidence() / 'probe-status.txt').read_text(),
                         'Unauthenticated direct=401 proxy=503\n')


if __name__ == '__main__':
    unittest.main(verbosity=2)
