"""Tests for src/proxy_checkout.py against disposable Git repositories."""
import hashlib
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
import sys
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.proxy_checkout import ensure_checkout

PROXY = 'codex_strip_proxy.py'


def git(path, *args):
    return subprocess.run(['git', '-C', str(path), *args], check=True,
                          capture_output=True, text=True).stdout.strip()


def make_origin(path):
    """Create a repository with two commits and return (first, second, digests)."""
    path.mkdir()
    subprocess.run(['git', 'init', '--quiet', str(path)], check=True)
    git(path, 'config', 'user.email', 'test@example.com')
    git(path, 'config', 'user.name', 'Test')
    (path / PROXY).write_text('version one\n')
    git(path, 'add', '.')
    git(path, 'commit', '--quiet', '-m', 'one')
    first = git(path, 'rev-parse', 'HEAD')
    first_digest = hashlib.sha256(b'version one\n').hexdigest()
    (path / PROXY).write_text('version two\n')
    git(path, 'commit', '--quiet', '--all', '-m', 'two')
    second = git(path, 'rev-parse', 'HEAD')
    second_digest = hashlib.sha256(b'version two\n').hexdigest()
    return first, second, first_digest, second_digest


class ProxyCheckoutTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='strip-proxy-checkout-test-')
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.first, self.second, self.first_digest, self.second_digest = make_origin(self.base / 'origin')
        self.origin = self.base / 'origin'
        self.target = self.base / 'install'

    def test_fresh_clone_lands_on_the_pinned_commit(self):
        status = ensure_checkout(self.target, str(self.origin), self.second, self.second_digest)
        self.assertEqual(status, 'cloned')
        self.assertEqual(git(self.target, 'rev-parse', 'HEAD'), self.second)
        self.assertEqual((self.target / PROXY).read_text(), 'version two\n')

    def test_second_run_reports_already_current(self):
        ensure_checkout(self.target, str(self.origin), self.second, self.second_digest)
        status = ensure_checkout(self.target, str(self.origin), self.second, self.second_digest)
        self.assertEqual(status, 'already-current')

    def test_clean_older_checkout_is_advanced_to_the_pin(self):
        self.assertEqual(
            ensure_checkout(self.target, str(self.origin), self.first, self.first_digest),
            'cloned')
        self.assertEqual(
            ensure_checkout(self.target, str(self.origin), self.second, self.second_digest),
            'checked-out')
        self.assertEqual(git(self.target, 'rev-parse', 'HEAD'), self.second)
        self.assertEqual((self.target / PROXY).read_text(), 'version two\n')

    def test_unknown_revision_is_refused_and_checkout_preserved(self):
        ensure_checkout(self.target, str(self.origin), self.first, self.first_digest)
        with self.assertRaisesRegex(ValueError, r'is not available from origin'):
            ensure_checkout(self.target, str(self.origin), '0' * 40, self.second_digest)
        self.assertEqual(git(self.target, 'rev-parse', 'HEAD'), self.first)

    def test_dirty_checkout_is_refused_and_preserved(self):
        ensure_checkout(self.target, str(self.origin), self.second, self.second_digest)
        (self.target / PROXY).write_text('local edit\n')
        with self.assertRaisesRegex(ValueError, r'local changes: .*codex_strip_proxy\.py'):
            ensure_checkout(self.target, str(self.origin), self.second, self.second_digest)
        self.assertEqual((self.target / PROXY).read_text(), 'local edit\n')

    def test_other_origin_is_refused(self):
        ensure_checkout(self.target, str(self.origin), self.second, self.second_digest)
        other = self.base / 'other'
        other.mkdir()
        subprocess.run(['git', 'init', '--quiet', str(other)], check=True)
        with self.assertRaisesRegex(ValueError, r'different origin:'):
            ensure_checkout(self.target, str(other), self.second, self.second_digest)

    def test_checksum_mismatch_is_refused(self):
        with self.assertRaisesRegex(ValueError, r'checksum differs from the audited version'):
            ensure_checkout(self.target, str(self.origin), self.second, '0' * 64)

    def test_symlinked_target_is_refused(self):
        real = self.base / 'real'
        real.mkdir()
        self.target.symlink_to(real, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, r'proxy path is a symlink: '):
            ensure_checkout(self.target, str(self.origin), self.second, self.second_digest)

    def test_non_git_directory_is_refused(self):
        self.target.mkdir()
        with self.assertRaisesRegex(ValueError, r'not a Git checkout: '):
            ensure_checkout(self.target, str(self.origin), self.second, self.second_digest)


if __name__ == '__main__':
    unittest.main(verbosity=2)
