#!/usr/bin/env python3
"""Prepare the installed proxy checkout at the exact audited revision."""
import hashlib
from pathlib import Path
import subprocess


def _git(directory, *args):
    """Run git in directory and return stripped stdout."""
    return subprocess.check_output(
        ['git', '-C', str(directory), *args], text=True).strip()


def _has_commit(directory, commit):
    """Return True when commit resolves inside directory."""
    return subprocess.run(
        ['git', '-C', str(directory), 'cat-file', '-e', f'{commit}^{{commit}}'],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0


def _fetch(directory):
    """Fetch origin, reporting a failure as an actionable refusal."""
    result = subprocess.run(['git', '-C', str(directory), 'fetch', '--quiet', 'origin'],
                            capture_output=True, text=True)
    if result.returncode != 0:
        raise ValueError(
            f'cannot fetch the pinned revision: {result.stderr.strip() or "git fetch failed"}')


def ensure_checkout(directory, repository, commit, sha256, filename='codex_strip_proxy.py'):
    """Clone the proxy or validate an existing checkout, then verify its checksum.

    Returns a short status: 'cloned' for a fresh checkout, 'already-current'
    when an existing checkout is already at the pinned revision, or
    'checked-out' when a clean existing checkout was advanced to it. Raises
    ValueError, without discarding anything, when the target is a symlink, is
    not a Git checkout, has another origin, has local changes, or needs a
    revision that origin does not provide. Raises ValueError when filename
    does not match sha256.
    """
    directory = Path(directory)
    if directory.is_symlink():
        raise ValueError(f'proxy path is a symlink: {directory}')
    if directory.exists() and not (directory / '.git').is_dir():
        raise ValueError(f'proxy path exists but is not a Git checkout: {directory}')

    if not directory.exists():
        subprocess.run(['git', 'clone', '--quiet', repository, str(directory)], check=True)
        subprocess.run(['git', '-c', 'advice.detachedHead=false', '-C', str(directory),
                        'checkout', '--quiet', '--detach', commit], check=True)
        status = 'cloned'
    else:
        origin = _git(directory, 'config', '--get', 'remote.origin.url')
        if origin != repository:
            raise ValueError(f'existing checkout has a different origin: {origin}')
        changes = _git(directory, 'status', '--porcelain', '--untracked-files=all')
        if changes:
            preview = ', '.join(changes.splitlines()[:5])
            raise ValueError(f'existing checkout has local changes: {preview}')
        head = _git(directory, 'rev-parse', 'HEAD')
        if head == commit:
            status = 'already-current'
        else:
            _fetch(directory)
            if not _has_commit(directory, commit):
                raise ValueError(f'pinned revision {commit} is not available from origin')
            subprocess.run(['git', '-c', 'advice.detachedHead=false', '-C', str(directory),
                            'checkout', '--quiet', '--detach', commit], check=True)
            status = 'checked-out'

    head = _git(directory, 'rev-parse', 'HEAD')
    if head != commit:
        raise ValueError(f'checkout is at {head}, not the pinned {commit}')
    digest = hashlib.sha256((directory / filename).read_bytes()).hexdigest()
    if digest != sha256:
        raise ValueError(f'{filename} checksum differs from the audited version')
    return status
