"""Exercise installer/probe.sh with a stubbed curl and disposable evidence."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
PROBE = ROOT / 'installer' / 'probe.sh'

CURL = '''#!/usr/bin/python3
import os
import sys
from pathlib import Path

args = sys.argv[1:]
url = args[-1]
local = url.startswith('http://127.0.0.1:')
out = Path(args[args.index('--output') + 1])
mode = os.environ.get('FAKE_MODE', 'ok')
if mode == 'direct-fail' and not local:
    sys.exit(7)
if mode == 'proxy-fail' and local:
    sys.exit(7)
if local and mode == 'body-differ':
    out.write_text('{"message": "other"}')
elif local and mode == 'volatile':
    out.write_text('{"message": "x", "request_id": "bbb"}')
elif not local and mode == 'volatile':
    out.write_text('{"message": "x", "request_id": "aaa"}')
else:
    out.write_text('{"message": "missing token"}')
print('503' if local and mode == 'status' else '401', end='')
'''


class ProbeScriptTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='strip-proxy-probe-script-test-')
        self.addCleanup(temporary.cleanup)
        base = Path(temporary.name)
        self.run_dir = base / 'run'
        self.run_dir.mkdir()
        commands = base / 'bin'
        commands.mkdir()
        curl = commands / 'curl'
        curl.write_text(CURL)
        curl.chmod(0o700)
        self.env = dict(os.environ, PATH=f'{commands}:{os.environ["PATH"]}',
                        RUN=str(self.run_dir), PORT='8899',
                        UPSTREAM='https://agentrouter.org')
        self.env.pop('FAKE_MODE', None)

    def probe(self, mode='ok'):
        return subprocess.run(['bash', str(PROBE)], env=dict(self.env, FAKE_MODE=mode),
                              capture_output=True, text=True, timeout=30)

    def test_matching_keyless_responses_pass(self):
        result = self.probe()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.run_dir / 'probe-status.txt').read_text(),
                         'Unauthenticated direct=401 proxy=401\n')

    def test_volatile_fields_are_accepted(self):
        result = self.probe('volatile')
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_direct_failure_names_the_upstream(self):
        result = self.probe('direct-fail')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Direct probe could not reach https://agentrouter.org', result.stderr)

    def test_proxy_failure_names_the_loopback(self):
        result = self.probe('proxy-fail')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Proxy probe could not reach 127.0.0.1:8899', result.stderr)

    def test_status_mismatch_names_both_statuses(self):
        result = self.probe('status')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Expected 401 from both probes (direct=401 proxy=503)', result.stderr)

    def test_body_mismatch_keeps_evidence(self):
        result = self.probe('body-differ')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Probe bodies differ', result.stderr)
        self.assertTrue((self.run_dir / 'direct-body.json').is_file())
        self.assertTrue((self.run_dir / 'proxy-body.json').is_file())


if __name__ == '__main__':
    unittest.main(verbosity=2)
