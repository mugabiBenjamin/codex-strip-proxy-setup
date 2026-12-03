"""Tests for ci/verify_docs.py, the documentation example checker."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ci import verify_docs


class CheckTextTests(unittest.TestCase):
    def test_valid_blocks_and_links_pass(self):
        text = (
            '```bash\nprintf "%s\\n" ok\n```\n'
            '```json\n{"a": 1}\n```\n'
            '[README](README.md)\n'
        )
        self.assertEqual(verify_docs.check_text('sample.md', text), [])

    def test_invalid_bash_block_is_reported(self):
        problems = verify_docs.check_text('sample.md', '```bash\nif then\n```\n')
        self.assertEqual(len(problems), 1)
        self.assertIn('bash block 1', problems[0])

    def test_invalid_json_block_is_reported(self):
        problems = verify_docs.check_text('sample.md', '```json\n{"a": }\n```\n')
        self.assertEqual(len(problems), 1)
        self.assertIn('json block 1', problems[0])

    def test_missing_relative_link_is_reported(self):
        problems = verify_docs.check_text('sample.md', '[x](does-not-exist.md)\n')
        self.assertEqual(len(problems), 1)
        self.assertIn('does-not-exist.md', problems[0])

    def test_remote_and_anchor_links_are_ignored(self):
        self.assertEqual(verify_docs.check_text(
            'sample.md', '[a](https://example.com) [b](#section)\n'), [])


class RepositoryDocsTests(unittest.TestCase):
    def test_tracked_documentation_passes(self):
        self.assertEqual(verify_docs.main([]), 0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
