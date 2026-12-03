"""Tests for src/service.py, the systemd query helpers."""
import sys
from pathlib import Path
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import service

SCRIPT = '/home/user/.local/share/codex-strip-proxy/codex_strip_proxy.py'


class QueryTests(unittest.TestCase):
    @mock.patch('src.service.subprocess.check_output')
    def test_query_parses_requested_properties(self, check_output):
        check_output.return_value = 'MainPID=4438\nActiveState=active\n'
        self.assertEqual(service.query(['MainPID', 'ActiveState']),
                         {'MainPID': '4438', 'ActiveState': 'active'})
        self.assertEqual(check_output.call_args[0][0], [
            'systemctl', '--user', 'show', 'codex-strip-proxy',
            '-p', 'MainPID', '-p', 'ActiveState'])

    def test_assert_property_accepts_match(self):
        service.assert_property({'CMask': '0077'}, 'CMask', '0077')

    def test_assert_property_reports_mismatch(self):
        with self.assertRaisesRegex(ValueError, r"Unexpected service ActiveState: 'inactive'"):
            service.assert_property({'ActiveState': 'inactive'}, 'ActiveState', 'active')


class PortFromCommandTests(unittest.TestCase):
    def test_reads_port_after_script(self):
        command = [b'/usr/bin/python3', b'-I', SCRIPT.encode(), b'9900',
                   b'https://agentrouter.org', b'']
        self.assertEqual(service.port_from_command(command, SCRIPT, 8899), 9900)

    def test_accepts_text_parts(self):
        command = ['/usr/bin/python3', '-I', SCRIPT, '9900', 'https://agentrouter.org', '']
        self.assertEqual(service.port_from_command(command, SCRIPT, 8899), 9900)

    def test_missing_script_uses_default(self):
        command = [b'/usr/bin/python3', b'-I', b'/other/proxy.py', b'9900', b'']
        self.assertEqual(service.port_from_command(command, SCRIPT, 8899), 8899)

    def test_non_numeric_port_uses_default(self):
        command = [b'/usr/bin/python3', b'-I', SCRIPT.encode(), b'https://agentrouter.org', b'']
        self.assertEqual(service.port_from_command(command, SCRIPT, 8899), 8899)

    def test_missing_port_uses_default(self):
        command = [b'/usr/bin/python3', b'-I', SCRIPT.encode(), b'']
        self.assertEqual(service.port_from_command(command, SCRIPT, 8899), 8899)


if __name__ == '__main__':
    unittest.main(verbosity=2)
