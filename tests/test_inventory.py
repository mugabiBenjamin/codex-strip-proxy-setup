"""Assert that manifest.toml owns exactly the files tracked in this repository."""
import subprocess
import sys
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import manifest


class InventoryTests(unittest.TestCase):
    def tracked_files(self):
        try:
            output = subprocess.check_output(
                ['git', '-C', str(ROOT), 'ls-files'], text=True)
        except (OSError, subprocess.CalledProcessError):
            self.skipTest('not a Git work tree')
        return output.splitlines()

    def test_manifest_owns_every_tracked_file(self):
        self.assertEqual(sorted(manifest.OWNED_FILES), sorted(self.tracked_files()))

    def test_owned_files_are_unique(self):
        self.assertEqual(len(manifest.OWNED_FILES), len(set(manifest.OWNED_FILES)))

    def test_documentation_is_registered(self):
        for name in ('README.md', 'VALIDATION.md', 'W11_agentRouter_guide.md', 'opencode_proxy.md'):
            self.assertIn(name, manifest.OWNED_FILES)


if __name__ == '__main__':
    unittest.main(verbosity=2)
