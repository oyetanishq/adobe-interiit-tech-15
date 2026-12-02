# executor

One sandboxed container per engine, which runs a submission and reports what it measured (`model.json`, plus `preview.stl` for FreeCAD). It never sees the rubric or the expected answers: `apps/grader` scores the output. It uses only the standard library: `executor.py` (the job loop) and `sandbox.py` (limits, process groups, file sweeping), plus `engines/<engine>/`.

| Image | Engine | Size |
| --- | --- | --- |
| `Dockerfile.cpp` | g++ 14, without the C/LTO compilers, sanitizers or static archives | 294 MB |
| `Dockerfile.python` | Python 3.12 with pinned DuckDB, pandas, numpy and matplotlib (`requirements-python.txt`), without pip or test suites. Runs Python programs, SQL queries and notebooks | 404 MB |
| `Dockerfile.dwsim` | DWSIM 10.2.16, with the bundle trimmed and .NET invariant globalization | 409 MB |
| `Dockerfile.freecad` | FreeCAD 1.0, with a traced runtime and stripped symbols | 327 MB |
| `Dockerfile.openfoam` | OpenFOAM v2606, serial only, with a traced runtime | 346 MB |

`engines/python/run.py` picks one of three runners from the job's `runner` parameter:

- **`code`:** a stdin/stdout program, run once per test input like a C++ one. It runs with `python -I -S`, so only the standard library can be imported, even though pandas is installed.
- **`sql`:** one `SELECT` statement, run by `sql_kernel.py` in a fresh in-memory DuckDB once per dataset group. The CSV tables are loaded first. Then file and URL access, extension loading and spilling to disk are switched off, and `lock_configuration` stops the query from switching them back on. Anything other than a single `SELECT` is refused using DuckDB's own parser.
- **`notebook`:** an `.ipynb`, whose code cells `nb_kernel.py` runs in order in one process, like Jupyter's *Run all*. It records each cell's output, last value, error and matplotlib charts (as PNGs). Then it reports the variables the task names in `engine.extract` as plain JSON (numbers, text, lists, and DataFrames as tables). IPython magics (`%`, `!`) are refused.

Each runner runs the student's work as the sandbox user, in a private folder, and never sees the expected answers.

Playground runs (`params.playground`) use the same runners and sandbox, with two differences. Programs (C++ and Python) also report their stderr. SQL runs every statement in order (CREATE, INSERT, UPDATE, SELECT, …) in a throwaway in-memory database, and the same lockdown still blocks files, URLs and extensions.

The FreeCAD and OpenFOAM builds trace which files the engine really touches while running the reference models in `apps/executor/templates` (an extra build context named `templates`, also used by the DWSIM smoke test), and keep only those files. Each build ends with a smoke test that runs a reference solution through the real executor loop.

## Sandbox

Compose sets the container limits (`x-executor` in `docker-compose.yml`).

- **Container:** `network_mode: none`, a read-only root filesystem, a private `/tmp` (mode 0711), and an init process. Each container gets 1.5 CPUs, 3 GB of memory and 1024 processes.
- **Untrusted work:** runs as uid 10002, which cannot read `/jobs`, other jobs, test inputs or the parent's environment.
- **Each job:** has a time limit, and its process group is killed afterwards. Leftover files are swept, and outputs are copied without following symlinks.
- **Python:** threads for numpy and BLAS are pinned to 1. A notebook gets 1.5 GB of address space. A SQL query has no address-space limit, because DuckDB's allocator reserves virtual memory up front. Instead, DuckDB's own `memory_limit` (half the task's `memory_mb`) applies, under the container's cgroup limit.
- **OpenFOAM:** `allowSystemOperations 0` is baked into the image, and there is no compiler. Solvers come from an allowlist and run with `-noFunctionObjects`, and the cell count is capped before solving.

Scale an engine with `docker compose up -d --scale executor-cpp=3`.
