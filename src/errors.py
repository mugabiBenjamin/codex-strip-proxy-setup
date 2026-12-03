#!/usr/bin/env python3
"""Shared user-facing error contract for the package command-line entry points.

Expected failures are reported as a single ``STOP:`` line on stderr with exit
status 1. Usage mistakes handled by argparse exit with status 2. Unexpected
exceptions let the traceback through so defects stay visible instead of being
disguised as operator errors.
"""
import subprocess
import sys
import tomllib

EXIT_OK = 0
EXIT_REFUSED = 1
EXIT_USAGE = 2

# Failures an operator can act on. A blank message is never silent: the type
# name is used when the exception has no text.
_HANDLED = (
    OSError,
    ValueError,
    KeyError,
    StopIteration,
    subprocess.CalledProcessError,
    tomllib.TOMLDecodeError,
)


class UserError(Exception):
    """An expected refusal whose message is meant for the operator."""


def fail(message):
    """Raise a UserError with an operator-facing message."""
    raise UserError(message)


def describe(error):
    """Return a one-line explanation for a handled exception."""
    if isinstance(error, subprocess.CalledProcessError):
        command = error.cmd
        if isinstance(command, (list, tuple)):
            command = ' '.join(str(part) for part in command)
        return f'command failed with status {error.returncode}: {command}'.rstrip(': ')
    return str(error) or type(error).__name__


def run_cli(main):
    """Run a zero-argument main callable and map expected failures to STOP lines."""
    try:
        return main()
    except UserError as error:
        print('STOP: ' + describe(error), file=sys.stderr)
        return EXIT_REFUSED
    except _HANDLED as error:
        print('STOP: ' + describe(error), file=sys.stderr)
        return EXIT_REFUSED
