"""Print a .env file as shell `export` lines, for deploy.sh and setup-github.sh to eval.

Reads it the way compose and the api do (quotes kept literal, inline ` # comments` dropped) instead of running it as
shell code. Keys already set in the environment are skipped, so values given on the command line win.
"""

import os
import re
import shlex
import sys

for line in open(sys.argv[1], encoding="utf-8"):
    m = re.match(r"\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$", line)
    if not m or m.group(1) in os.environ:
        continue
    key, raw = m.groups()
    quoted = re.match(r"""(['"])(.*?)\1""", raw)
    value = quoted.group(2) if quoted else re.sub(r"\s+#.*$", "", raw).strip()
    print(f"export {key}={shlex.quote(value)}")
