"""Tests for src/probe_compare.py, the forwarding parity comparison."""
import json
import io
import subprocess
import sys
from contextlib import redirect_stdout
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.probe_compare import equivalent, main, normalize


class EquivalentTests(unittest.TestCase):
    def test_identical_json_is_equal(self):
        body = b'{"message": "missing token"}'
        self.assertEqual(equivalent(body, body), (True, 'normalized json comparison'))

    def test_volatile_fields_are_ignored(self):
        left = b'{"message": "x", "request_id": "aaa", "created": 1}'
        right = b'{"message": "x", "request_id": "bbb", "created": 2}'
        self.assertTrue(equivalent(left, right)[0])

    def test_volatile_fields_nested_are_ignored(self):
        left = json.dumps({'error': {'message': 'x', 'trace_id': 'a'}}).encode()
        right = json.dumps({'error': {'message': 'x', 'trace_id': 'b'}}).encode()
        self.assertTrue(equivalent(left, right)[0])

    def test_meaningful_difference_is_reported(self):
        equal, reason = equivalent(b'{"message": "x"}', b'{"message": "y"}')
        self.assertFalse(equal)
        self.assertIn('volatile', reason)

    def test_non_json_bodies_compare_as_bytes(self):
        self.assertEqual(equivalent(b'plain text', b'plain text'), (True, 'byte comparison'))
        self.assertEqual(equivalent(b'plain text', b'other text'), (False, 'byte comparison'))

    def test_normalize_leaves_scalars(self):
        self.assertEqual(normalize('x'), 'x')
        self.assertEqual(normalize(3), 3)


class MainTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='strip-proxy-probe-test-')
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)

    def write(self, name, body):
        path = self.base / name
        path.write_bytes(body)
        return path

    def test_equal_bodies_return_zero_and_say_nothing(self):
        left = self.write('left.json', b'{"a": 1}')
        right = self.write('right.json', b'{"a": 1}')
        self.assertEqual(main([str(left), str(right)]), 0)

    def test_different_bodies_return_one(self):
        left = self.write('left.json', b'{"a": 1}')
        right = self.write('right.json', b'{"a": 2}')
        with redirect_stdout(io.StringIO()):
            self.assertEqual(main([str(left), str(right)]), 1)

    def test_different_bodies_print_the_reason(self):
        left = self.write('left.json', b'{"a": 1}')
        right = self.write('right.json', b'{"a": 2}')
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            main([str(left), str(right)])
        self.assertIn('json bodies differ', stdout.getvalue())

    def test_wrong_argument_count_returns_usage(self):
        self.assertEqual(main([]), 2)

    def test_module_entry_point(self):
        left = self.write('left.json', b'{"a": 1}')
        right = self.write('right.json', b'{"a": 1}')
        result = subprocess.run(
            ['/usr/bin/python3', '-m', 'src.probe_compare', str(left), str(right)],
            cwd=ROOT, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == '__main__':
    unittest.main(verbosity=2)
