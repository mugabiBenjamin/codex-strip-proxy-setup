"""Exercise installer/uninstall.sh against a temporary home and stub systemctl."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
UNINSTALL = ROOT / 'installer' / 'uninstall.sh'

CONFIG = b'''model_provider = "gateway"

[model_providers.gateway]
base_url = "http://127.0.0.1:9900/v1"
env_key = "TEST_API_KEY"
wire_api = "responses"
'''

UNIT = '''[Service]
ExecStart=/usr/bin/python3 -I %h/.local/share/codex-strip-proxy/codex_strip_proxy.py 8899 https://agentrouter.org
'''

SYSTEMCTL = '''#!/usr/bin/python3
import os
import sys

with open(os.environ['EVENTS'], 'a') as log:
    print('systemctl', *sys.argv[1:], file=log)
'''


@unittest.skipIf(os.geteuid() == 0, 'the installer requires an unprivileged user')
class UninstallTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='strip-proxy-uninstall-test-')
        self.addCleanup(temporary.cleanup)
        base = Path(temporary.name)
        self.home = base / 'home'
        self.codex = self.home / '.codex'
        self.unit = self.home / '.config/systemd/user/codex-strip-proxy.service'
        self.checkout = self.home / '.local/share/codex-strip-proxy'
        self.state = self.home / '.local/state/codex-strip-proxy'
        self.events = base / 'events'
        commands = base / 'bin'
        commands.mkdir()
        systemctl = commands / 'systemctl'
        systemctl.write_text(SYSTEMCTL)
        systemctl.chmod(0o700)
        self.env = dict(os.environ, HOME=str(self.home), CODEX_HOME=str(self.codex),
                        EVENTS=str(self.events), PATH=f'{commands}:{os.environ["PATH"]}',
                        PYTHONDONTWRITEBYTECODE='1')
        self.write_config(CONFIG)
        self.unit.parent.mkdir(parents=True)
        self.unit.write_text(UNIT)
        self.checkout.mkdir(parents=True)
        (self.checkout / 'codex_strip_proxy.py').write_text('# proxy\n')
        self.state.mkdir(parents=True)
        (self.state / 'proxy.log').write_text('log\n')

    def write_config(self, body):
        self.codex.mkdir(parents=True, exist_ok=True)
        (self.codex / 'config.toml').write_bytes(body)

    def uninstall(self, *args, stdin=''):
        return subprocess.run(
            ['bash', str(UNINSTALL), *args], env=self.env, input=stdin,
            capture_output=True, text=True, timeout=30)

    def test_dry_run_changes_nothing(self):
        result = self.uninstall()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('would restore the selected provider URL', result.stdout)
        self.assertIn('would systemctl --user disable --now codex-strip-proxy', result.stdout)
        self.assertIn('Dry run only', result.stdout)
        self.assertEqual((self.codex / 'config.toml').read_bytes(), CONFIG)
        self.assertTrue(self.unit.is_file())
        self.assertFalse(self.events.exists())

    def test_apply_requires_the_confirmation_word(self):
        result = self.uninstall('--apply', stdin='yes\n')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Cancelled; nothing changed', result.stderr)
        self.assertEqual((self.codex / 'config.toml').read_bytes(), CONFIG)
        self.assertTrue(self.unit.is_file())

    def test_apply_restores_the_url_and_removes_the_unit(self):
        result = self.uninstall('--apply', stdin='confirm\n')
        self.assertEqual(result.returncode, 0, result.stderr)
        restored = (self.codex / 'config.toml').read_text()
        self.assertIn('base_url = "https://agentrouter.org/v1"', restored)
        self.assertFalse(self.unit.exists())
        self.assertTrue(self.checkout.is_dir())
        self.assertTrue(self.state.is_dir())
        events = self.events.read_text()
        self.assertIn('systemctl --user disable --now codex-strip-proxy', events)
        self.assertIn('systemctl --user daemon-reload', events)

    def test_foreign_unit_is_refused(self):
        self.unit.write_text('[Service]\nExecStart=/bin/true\n')
        result = self.uninstall('--apply', stdin='confirm\n')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('does not reference the installed proxy', result.stderr)
        self.assertTrue(self.unit.is_file())
        self.assertEqual((self.codex / 'config.toml').read_bytes(), CONFIG)

    def test_symlinked_unit_is_refused(self):
        target = self.unit.parent / 'elsewhere.service'
        target.write_text(UNIT)
        self.unit.unlink()
        self.unit.symlink_to(target)
        result = self.uninstall('--apply', stdin='confirm\n')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('service file is a symlink', result.stderr)
        self.assertTrue(self.unit.is_symlink())

    def test_unknown_option_exits_two(self):
        result = self.uninstall('--bogus')
        self.assertEqual(result.returncode, 2)

    def test_missing_unit_is_reported_and_config_still_restored(self):
        self.unit.unlink()
        result = self.uninstall('--apply', stdin='confirm\n')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('no service unit at', result.stdout)
        self.assertIn('base_url = "https://agentrouter.org/v1"',
                      (self.codex / 'config.toml').read_text())

    def test_purge_without_apply_is_a_usage_error(self):
        result = self.uninstall('--purge')
        self.assertEqual(result.returncode, 2)
        self.assertIn('--purge requires --apply', result.stderr)
        self.assertTrue(self.checkout.is_dir())

    def test_purge_requires_the_confirmation_word(self):
        result = self.uninstall('--apply', '--purge', stdin='confirm\nno\n')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Cancelled; nothing changed', result.stderr)
        self.assertTrue(self.checkout.is_dir())
        self.assertTrue(self.state.is_dir())
        self.assertEqual((self.codex / 'config.toml').read_bytes(), CONFIG)

    def test_purge_removes_checkout_and_state_but_keeps_backups(self):
        backup = self.codex / 'config.toml.bak.strip-proxy.20260101T000000.000000Z'
        backup.write_bytes(b'original\n')
        result = self.uninstall('--apply', '--purge', stdin='confirm\npurge\n')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(self.checkout.exists())
        self.assertFalse(self.state.exists())
        self.assertTrue(backup.is_file())
        self.assertFalse(self.unit.exists())


if __name__ == '__main__':
    unittest.main(verbosity=2)
