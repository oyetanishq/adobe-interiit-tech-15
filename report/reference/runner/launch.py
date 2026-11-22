#!/usr/bin/env python3
"""Launcher: runs INSIDE the sandbox UID. Sets rlimits, then exec()s the real command.
usage: launch.py CPU_S AS_BYTES FSIZE_BYTES NPROC NOFILE -- cmd args...
A value of 0 for AS_BYTES / NPROC means "do not set" (needed for JVM, or for local macOS smoke tests)."""
import os, resource, sys

cpu, as_bytes, fsize, nproc, nofile = (int(x) for x in sys.argv[1:6])
assert sys.argv[6] == "--"
cmd = sys.argv[7:]

def hard(res, value):
    resource.setrlimit(res, (value, value))

hard(resource.RLIMIT_CORE, 0)                        # no core dumps
resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu + 1))  # SIGXCPU at soft, SIGKILL at hard
hard(resource.RLIMIT_FSIZE, fsize)                   # max size of any file written
hard(resource.RLIMIT_NOFILE, nofile)
if as_bytes:
    hard(resource.RLIMIT_AS, as_bytes)               # malloc/mmap fail with ENOMEM above this
if nproc:
    hard(resource.RLIMIT_NPROC, nproc)               # fork/clone fail with EAGAIN above this (per real UID)
try:                                                 # make the kernel OOM killer prefer student code
    with open("/proc/self/oom_score_adj", "w") as f:
        f.write("1000")
except OSError:
    pass
os.umask(0o077)
os.execvpe(cmd[0], cmd, os.environ)
