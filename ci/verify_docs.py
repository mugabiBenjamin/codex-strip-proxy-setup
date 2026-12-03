#!/usr/bin/env python3
"""Check documentation code blocks and relative links.

Every ```bash block must parse with `bash -n`, every ```json block must load
with the standard JSON parser, and every relative Markdown link must resolve
within the repository. Run with no arguments to check the tracked Markdown
files, or pass paths explicitly.
"""
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
BLOCK = re.compile(r'```(bash|json)\n(.*?)```', re.S)
LINK = re.compile(r'\[[^\]]*\]\(([^)\s]+)\)')


def check_text(name, text):
    """Return a list of problems found in one Markdown document."""
    problems = []
    for index, (language, body) in enumerate(BLOCK.findall(text), 1):
        if language == 'json':
            try:
                json.loads(body)
            except ValueError as error:
                problems.append(f'{name}: json block {index}: {error}')
            continue
        with tempfile.NamedTemporaryFile('w', suffix='.sh', delete=False) as handle:
            handle.write(body)
            path = handle.name
        result = subprocess.run(['bash', '-n', path], capture_output=True, text=True)
        Path(path).unlink()
        if result.returncode != 0:
            problems.append(f'{name}: bash block {index}: {result.stderr.strip()}')
    for target in LINK.findall(text):
        if target.startswith(('http://', 'https://', 'mailto:', '#')):
            continue
        relative = target.split('#', 1)[0]
        if relative and not (ROOT / relative).exists():
            problems.append(f'{name}: link target does not exist: {target}')
    return problems


def markdown_files():
    """Return tracked Markdown files, falling back to the working tree."""
    try:
        output = subprocess.check_output(
            ['git', '-C', str(ROOT), 'ls-files', '*.md'], text=True)
    except (OSError, subprocess.CalledProcessError):
        return sorted(ROOT.glob('*.md'))
    return [ROOT / name for name in output.splitlines()]


def main(argv):
    paths = [Path(item) for item in argv] or markdown_files()
    problems = []
    for path in paths:
        problems.extend(check_text(path.name, path.read_text()))
    for problem in problems:
        print(problem, file=sys.stderr)
    if problems:
        print(f'STOP: {len(problems)} documentation problem(s).', file=sys.stderr)
        return 1
    print(f'OK: {len(paths)} documentation file(s) checked.')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
