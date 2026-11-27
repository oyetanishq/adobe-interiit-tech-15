# executor

One sandboxed container per engine, which runs a submission and reports what it measured (`model.json`, plus `preview.stl` for FreeCAD). It never sees the rubric or the expected answers: `apps/grader` scores the output. It uses only the standard library: `executor.py` (the job loop) and `sandbox.py` (limits, process groups, file sweeping), plus `engines/<engine>/`.

| Image | Engine | Size |
| --- | --- | --- |
| `Dockerfile.cpp` | g++ 14, without the C/LTO compilers, sanitizers or static archives | 294 MB |
| `Dockerfile.dwsim` | DWSIM 10.2.16, with the bundle trimmed and .NET invariant globalization | 409 MB |
| `Dockerfile.freecad` | FreeCAD 1.0, with a traced runtime and stripped symbols | 327 MB |
| `Dockerfile.openfoam` | OpenFOAM v2606, serial only, with a traced runtime | 346 MB |

The FreeCAD and OpenFOAM builds trace which files the engine really touches while running the reference models in `data/bank/templates` (an extra build context named `templates`, also used by the DWSIM smoke test), and keep only those files. Each build ends with a smoke test that runs a reference solution through the real executor loop.

## Sandbox

Compose sets the container limits (`x-executor` in `docker-compose.yml`).

- **Container:** `network_mode: none`, a read-only root filesystem, a private `/tmp` (mode 0711), and an init process. Each container gets 1.5 CPUs, 3 GB of memory and 1024 processes.
- **Untrusted work:** runs as uid 10002, which cannot read `/jobs`, other jobs, test inputs or the parent's environment.
- **Each job:** has a time limit, and its process group is killed afterwards. Leftover files are swept, and outputs are copied without following symlinks.
- **OpenFOAM:** `allowSystemOperations 0` is baked into the image, and there is no compiler. Solvers come from an allowlist and run with `-noFunctionObjects`, and the cell count is capped before solving.

Scale an engine with `docker compose up -d --scale executor-cpp=3`.
