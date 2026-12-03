"""Tests for src/errors.py, the shared user-facing failure contract."""
import io
import subprocess
import sys
import tempfile
from contextlib import redirect_stderr
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.errors import EXIT_OK, EXIT_REFUSED, UserError, describe, fail, run_cli


class RunCliTests(unittest.TestCase):
    def call(self, main):
        stderr = io.StringIO()
        with redirect_stderr(stderr):
            status = run_cli(main)
        return status, stderr.getvalue()

    def test_success_passes_through(self):
        status, stderr = self.call(lambda: EXIT_OK)
        self.assertEqual(status, EXIT_OK)
        self.assertEqual(stderr, '')

    def test_user_error_becomes_stop_line(self):
        def main():
            fail('nothing to do')
        status, stderr = self.call(main)
        self.assertEqual(status, EXIT_REFUSED)
        self.assertEqual(stderr, 'STOP: nothing to do\n')

    def test_expected_oserror_becomes_stop_line(self):
        def main():
            raise FileNotFoundError(2, 'No such file or directory', '/tmp/x')
        status, stderr = self.call(main)
        self.assertEqual(status, EXIT_REFUSED)
        self.assertTrue(stderr.startswith('STOP: '))
        self.assertIn('/tmp/x', stderr)

    def test_called_process_error_names_command(self):
        def main():
            raise subprocess.CalledProcessError(7, ['systemctl', '--user', 'show', 'x'])
        status, stderr = self.call(main)
        self.assertEqual(status, EXIT_REFUSED)
        self.assertEqual(stderr, 'STOP: command failed with status 7: systemctl --user show x\n')

    def test_unexpected_exception_propagates(self):
        def main():
            raise RuntimeError('defect')
        with self.assertRaises(RuntimeError):
            self.call(main)

    def test_usage_system_exit_propagates(self):
        def main():
            raise SystemExit(2)
        with self.assertRaises(SystemExit) as caught:
            self.call(main)
        self.assertEqual(caught.exception.code, 2)

    def test_describe_falls_back_to_type_name(self):
        self.assertEqual(describe(ValueError()), 'ValueError')

    def test_user_error_is_an_exception(self):
        self.assertTrue(issubclass(UserError, Exception))


class CliExitCodeTests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run(
            ['/usr/bin/python3', str(ROOT / 'bin/proxy-config'), *args],
            capture_output=True, text=True, timeout=30)

    def test_missing_config_exits_one(self):
        with tempfile.TemporaryDirectory() as directory:
            result = self.run_cli('--config', str(Path(directory) / 'missing.toml'), '--mode', 'check')
        self.assertEqual(result.returncode, 1)
        self.assertIn('STOP: config not found:', result.stderr)
        self.assertNotIn('Traceback', result.stderr)

    def test_unknown_option_exits_two(self):
        result = self.run_cli('--bogus')
        self.assertEqual(result.returncode, 2)


if __name__ == '__main__':
    unittest.main(verbosity=2)
