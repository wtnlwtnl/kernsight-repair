"""Reap sandbox grandchildren on Linux when the container's init does not.

Run as 'python scripts/sandbox_series.py scripts/profile_run.py ...'.
This small supervisor is outside the timed program. It does not alter any
sandbox option. Wait for the experiment and all orphaned descendants.
"""

from __future__ import annotations

import ctypes
import os
import sys


def supervise(arguments):
    if sys.platform != "linux" or not arguments:
        raise SystemExit("Expected on Linux: sandbox_series.py SCRIPT [arguments ...]")
    # PR_SET_CHILD_SUBREAPER affects only this process and orphan adoption
    # in its own descendant tree. Do this before creating any workers.
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.prctl(36, 1, 0, 0, 0) != 0:
        err = ctypes.get_errno()
        raise OSError(err, os.strerror(err))
    primary = os.fork()
    if primary == 0:
        os.execv(sys.executable, [sys.executable, *arguments])
    adopted = 0
    result = None
    while True:
        try:
            pid, status = os.wait()
        except ChildProcessError:
            break
        if pid == primary:
            result = os.waitstatus_to_exitcode(status)
        else:
            adopted += 1
    if result is None:
        raise RuntimeError("No experiment exit status")
    print(f"Reaped {adopted} orphaned experiment descendants.", file=sys.stderr)
    return result if result >= 0 else 128 - result


if __name__ == "__main__":
    raise SystemExit(supervise(sys.argv[1:]))
