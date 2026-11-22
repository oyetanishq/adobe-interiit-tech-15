# Track: Running untrusted student code safely inside a docker-compose stack

Research date: 2026-11-12. Audience: 4-6 students, 3-4 weeks, `docker compose up` on linux/amd64, no GPU,
no outbound network, no privileged containers, cgroup v2 hosts must work.

Legend used throughout:
- [DOC]   = claim read from a primary source opened in this session (URL given).
- [LOCAL] = behaviour I reproduced locally in this session (macOS arm64, Python 3.14.7, SQLite 3.53.4).
- [DESIGN]= engineering design derived from the above; NOT executed under Docker in this session
            (the Docker daemon on the research machine was not running, and I did not start it).

---------------------------------------------------------------------------------------------------

## 0. Decision in one paragraph

Build your own ~300-line "runner" microservice and do NOT adopt an off-the-shelf judge.
The runner lives in its own locked-down container (read-only root FS, no network interface, all
capabilities dropped except five basic ones used only by the supervisor, no-new-privileges, default
seccomp/AppArmor kept, pids/memory/CPU cgroup limits set by compose). Inside it a small root supervisor
executes each submission as a throw-away unprivileged UID with POSIX rlimits (CPU, address space, file
size, open files, process count), a wall-clock kill, an output cap, and a per-UID "kill everything"
sweep after every run. The runner never sees expected outputs: it only returns stdout; the backend
compares against hidden expected outputs and computes verdicts and scores with pure functions.
SQL exercises run through the same runner as one more "language" (in-memory SQLite with authorizer,
limits and a VM-step budget).

Runner-up: Pyodide + sql.js in the browser (zero server attack surface) - lost because verdict timing
is client-controlled and device-dependent, it needs a headless browser for the 50-100 persona
simulations and for re-grading after admin edits, it is Python/SQL only, and it adds a 14 MiB payload
plus worker/COOP/COEP complexity. Best off-the-shelf judge if privileged mode were allowed: go-judge
(MIT, 56 MiB image, cgroup v2 aware, actively maintained) - rejected because its documented Docker
usage is `--privileged`.

---------------------------------------------------------------------------------------------------

## 1. Why every namespace/cgroup judge fails in an unprivileged container (the mechanism)

Three independent blockers. Any one of them is enough.

1. Docker's default seccomp profile blocks namespace creation without CAP_SYS_ADMIN. [DOC]
   From the actual profile (moby/profiles `seccomp/default.json`, main branch, and moby v27.5.1):
   - `unshare`, `mount`, `umount2`, `setns`, unmasked `clone` are only allowed under
     `"includes": {"caps": ["CAP_SYS_ADMIN"]}`.
   - `clone` without CAP_SYS_ADMIN is only allowed when the namespace-flag mask is clear
     (`"value": 2114060288, "op": "SCMP_CMP_MASKED_EQ"`), and `clone3` returns errno 38 (ENOSYS).
   - Docker docs table: clone -> "Deny cloning new namespaces"; unshare -> "Deny cloning new
     namespaces for processes"; mount -> "Deny mounting, already gated by CAP_SYS_ADMIN".
   Consequence: isolate, nsjail, bubblewrap and go-judge's container all need
   `privileged: true`, or at least `seccomp=unconfined` plus host-dependent user-namespace support.
   https://raw.githubusercontent.com/moby/profiles/main/seccomp/default.json
   https://docs.docker.com/engine/security/seccomp/

2. cgroup mounts are read-only in unprivileged containers. [DOC]
   `--privileged` is what "Makes cgroups mounts read-write" (docker run reference). A nested sandbox
   that wants its own cgroups (isolate --cg, Piston, go-judge, Judge0) cannot create them otherwise.
   https://docs.docker.com/reference/cli/docker/container/run/

3. Host policy on unprivileged user namespaces varies. [DOC]
   Ubuntu 23.10 / 24.04 LTS "introduced new AppArmor-based features to reduce the attack surface
   presented by unprivileged user namespaces". bubblewrap's README says it relies on unprivileged
   user namespaces (its setuid mode is described as removed). You do not control the judges' host.
   https://discourse.ubuntu.com/t/understanding-apparmor-user-namespace-restriction/58007
   https://raw.githubusercontent.com/containers/bubblewrap/main/README.md

What DOES work inside a default unprivileged container [DOC, same seccomp profile]:
- setrlimit/prlimit, setuid/setgid family, kill, prctl, seccomp(2) and the three landlock_* syscalls are
  in the unconditional allow list. So "rlimits + UID separation (+ optional self-applied seccomp /
  Landlock)" is exactly the toolbox that needs no privilege.
- ptrace / process_vm_readv / process_vm_writev are ALLOWED on kernels >= 4.8 with no capability
  (`"includes": {"minKernel": "4.8"}`), so the kernel's same-UID rule is the only barrier - see 4.2.

---------------------------------------------------------------------------------------------------

## 2. Option-by-option evaluation

| Option | Licence (source opened) | Privileged / host change needed? | cgroup v2 host | Size | Maintenance (Nov 2026) | Verdict |
|---|---|---|---|---|---|---|
| Judge0 CE 1.13.1 | GPL-3.0 (LICENSE: "GNU GENERAL PUBLIC LICENSE Version 3") | YES: `privileged: true` on server and worker; docs tell you to add `systemd.unified_cgroup_hierarchy=0` to GRUB and reboot | NO (expects cgroup v1) | 3.30 GB compressed (amd64, Docker Hub API) + Postgres 16.2 + Redis 7.2.4 | last release 2024-04-18; repo pushed 2026-10-26 | Reject: fails 4 hard constraints |
| Piston | MIT (license file) | YES: `docker run --privileged` | requires v2 ("cgroup v2 enabled, and cgroup v1 disabled") | image starts "with no language runtimes installed" (installed later with `ppman`) | pushed 2026-07-31; public API closed since 2026-02-15 | Reject: privileged |
| go-judge | MIT (LICENSE: "MIT License, Copyright (c) 2019 Yang Gao") | YES in practice: `docker run --privileged --shm-size=256m`; README lists "container create not successful (e.g. not privileged docker)" as Internal Error | supported when root; uses memory.peak on kernel >= 5.19 | 55.6 MiB compressed (v1.14.0) | v1.14.0 on 2026-11-04, very active | Best off-the-shelf; reject: privileged |
| isolate v2.x | GPL-2.0-or-later (man page LICENSE section) | setuid root; "Running Isolate in containers is not recommended ... you probably have to make them privileged" | REQUIRED for --cg ("This version of Isolate requires v2") | tiny C binary | tags up to v2.7 | Reject: privileged in containers |
| DMOJ judge-server | AGPL-3.0 (GitHub API SPDX) | No privileged; needs `--cap-add=SYS_PTRACE`; "does not need a root user" | not cgroup based (seccomp + ptrace) | tiered images (size not checked) | pushed 2026-10-12 | Reject: needs the DMOJ site bridge protocol + problem format; AGPL; too much integration |
| nsjail | Apache-2.0 (GitHub API SPDX) | README Docker example is `docker run --privileged`; needs namespaces | supports v1 and v2 | small | pushed 2026-11-10 | Reject: blocked by default seccomp |
| bubblewrap | LGPL (COPYING is LGPL v2.1 text) | needs unprivileged user namespaces; "not a complete, ready-made sandbox"; no resource limits | n/a | small | pushed 2026-10-14 | Reject: blocked by default seccomp; no limits |
| gVisor (runsc) | Apache-2.0 (GitHub API SPDX) | host install: `sudo runsc install`, "You must restart the Docker daemon"; needs Linux 5.6+ | ok | n/a | very active | Reject: cannot be delivered by compose alone |
| Docker-out-of-Docker (mount docker.sock) | - | no privileged flag, but "only trusted users should be allowed to control your Docker daemon"; daemon is root | ok | - | - | Reject: root-equivalent on judges' host |
| Pyodide in browser | MPL-2.0 (LICENSE: "Mozilla Public License Version 2.0") | none (runs on the client) | n/a | core 6.44 MiB tarball, 14.4 MiB unpacked (wasm 9.6 MB) | 314.0.7 on 2026-09-14 | RUNNER-UP |
| WASI CPython in wasmtime (server) | wasmtime-py Apache-2.0 WITH LLVM exception; CPython PSF | none (pure user space) | n/a | python.wasm 32.4 MB; unofficial zip 15.5 MB | CPython WASI is tier 2; builds published 2026-10/11 | Third: Python only, slower, extra moving parts |
| QuickJS | MIT (bellard.org) | none | n/a | "367 KiB of x86 code for a simple hello world" | release 2026-06-04, ES2025 | Only relevant if JS exercises are wanted |
| Own runner: subprocess + rlimits + UID drop in locked-down container | your code; Python PSF | NONE | works on v1 and v2 (limits applied by Docker itself; rlimits need no cgroup) | ~0.15 GB (Python+SQL), ~0.4 GB with g++ (estimates) | you | RECOMMENDED |

Details and quotes per option:

### Judge0
- docker-compose.yml on master: `server` and `worker` both have `privileged: true`; images
  `judge0/judge0:latest`, `postgres:16.2`, `redis:7.2.4`. [DOC]
  https://raw.githubusercontent.com/judge0/judge0/master/docker-compose.yml
- Release notes v1.13.1 (2024-04-18, still "Latest"): "We recommend using Ubuntu 22.04, on which you
  need to do the following update of GRUB: ... Add `systemd.unified_cgroup_hierarchy=0` in the value
  of `GRUB_CMDLINE_LINUX` variable ... `sudo update-grub` ... `sudo reboot`". That flag switches the
  host back to cgroup v1. You cannot ask judges to edit GRUB and reboot. [DOC]
  https://github.com/judge0/judge0/releases , https://raw.githubusercontent.com/judge0/judge0/master/CHANGELOG.md
- Image size: Docker Hub API `full_size` for tag 1.13.1 = 3,297,236,526 bytes (compressed, amd64 only);
  "extra" variant 2.05 GB. That alone eats most of a 5 GB budget before unpacking. [DOC]
  https://hub.docker.com/v2/repositories/judge0/judge0/tags
- Security: Tanto Security (Daniel Cooper, 29 Apr 2024): "Judge0 ships inside a Docker container
  running in `--privileged` mode"; CVE-2024-28185 (symlink in sandbox dir -> file write outside the
  isolate sandbox), CVE-2024-28189 (chown on untrusted file, patch bypass), CVE-2024-29021 (SSRF to the
  internal Postgres via `enable_network`); "All the vulnerabilities ... have been fixed in v1.13.1".
  Lesson for us: the bugs were in the glue code around the sandbox, and privileged mode turned a
  sandbox bug into host root. [DOC] https://tantosec.com/blog/judge0/
- Paper: Dosilovic and Mekterovic, MIPRO 2020 (see section 12).

### Piston
- README host requirements: "Docker", "Docker Compose", "Node JS (>= 15)", "cgroup v2 enabled, and
  cgroup v1 disabled"; run command `docker run --privileged -v $PWD:'/piston' -dit -p 2000:2000 ...`.
- Security section (a good checklist to copy): "Disabling outgoing network interaction by default",
  "Capping max processes at 256 by default", "Capping max files at 2048", "Cleaning up all temp space
  after each execution", "Running each submission as a different unprivileged user", "Capping runtime
  execution at 3 seconds by default (CPU-time and wall-time)", "Capping stdout to 1024 characters by
  default", "SIGKILLing misbehaving code". API defaults: run_timeout 3000 ms, compile_timeout 10000 ms.
- "The API will now be online with no language runtimes installed" -> runtimes are fetched afterwards
  with the CLI, which conflicts with a no-outbound-network runtime unless baked into the image.
- "The Piston API is no longer freely available to the public (as of Feb 15, 2026)". [DOC]
  https://raw.githubusercontent.com/engineer-man/piston/master/readme.md

### go-judge
- README: `docker run -it --rm --privileged --shm-size=256m -p 5050:5050 --name=go-judge criyle/go-judge`;
  "The cgroup v2 is supported by go-judge now when running as root"; "If no permission to create
  cgroup, the cgroup related limit will not be effective"; Internal Error when "container create not
  successful (e.g. not privileged docker)"; "When running in containers, the go-judge will migrate all
  processed into /api hierarchy to enable nesting support". Memory: controller ~20M, each container
  ~20M + tmpfs 2 x 128M. [DOC] https://raw.githubusercontent.com/criyle/go-judge/master/README.md
- A third-party forum thread shows people trying `--cgroupns=host` + cgroup bind mount +
  `--security-opt seccomp=unconfined` instead of privileged (marked wontfix there). That is still
  "turn off seccomp and depend on host userns policy", i.e. not acceptable on unknown hardware.
  (secondary source, search snippet only)
- If the organisers ever say "privileged is fine", switch to go-judge: REST `POST /run`, 56 MiB,
  cpuLimit/clockLimit/memoryLimit/procLimit, MIT.

### isolate
- Man page: "Isolate is designed to run setuid to root"; "This version of Isolate requires v2, which is
  the default on recent systems"; "Running Isolate in containers is not recommended, since container
  managers usually do not delegate control groups properly ... If you still want to use containers, you
  are on your own and you probably have to make them privileged."
- Useful guidance we reuse: "We recommend to use --time as the main limit, but set --wall-time to a
  much higher value as a precaution against sleeping programs"; "By default, only one process is
  permitted"; "Since memory limits do not affect swapped-out data, we recommend turning off swap".
- REPRODUCIBILITY section: disable ASLR, fix CPU governor, disable turbo, pin to one core, disable THP,
  disable swap - i.e. even IOI-grade judges need host tuning for stable timing. We cannot tune the
  judges' host, so we must design for timing noise (section 6). [DOC]
  https://www.ucw.cz/isolate/isolate.1.html

### gVisor
- "requires Linux 5.6+", x86_64/ARM64; Docker integration needs `sudo runsc install` then "You must
  restart the Docker daemon after installing the runtime" and `docker run --runtime=runsc`. [DOC]
  https://gvisor.dev/docs/user_guide/install/ , https://gvisor.dev/docs/user_guide/docker/
- Performance (HotCloud 2019): "invoking simple system calls is at least 2.2x slower on gVisor compared
  to traditional containers; worse, opening and closing files on an external tmpfs is 216x slower ...
  reading small files is 11x slower, and downloading large files is 2.8x slower". [DOC]

### WebAssembly family
- Pyodide 314.0.7 (2026-09-14). Note the version scheme changed from 0.x to 3XX.y.z (tracks Python
  3.14) - flag: recently changed, older tutorials say 0.2x. [DOC] GitHub release API.
  - Release assets: `pyodide-core-314.0.7.tar.bz2` 6,757,104 bytes; full `pyodide-314.0.7.tar.bz2`
    337,536,678 bytes ("quite large (200+ megabytes)" in docs).
  - Core unpacked [LOCAL, tar listing]: 15,127,981 bytes total; `pyodide.asm.wasm` 9,598,218;
    `python_stdlib.zip` 2,545,637; `pyodide.asm.mjs` 1,250,344; `pyodide-lock.json` 119,077.
  - Self-hosting: download the release tarball and serve the folder; any static host works if it
    "correctly sets the WASM MIME type and CORS headers"; lock file "Necessary in all cases".
  - "Pyodide requires a module-type worker because pyodide.asm.mjs is an ES module"; "Classic workers
    using importScripts() are not supported". Running in the main thread "blocks the UI".
  - Interrupts: "Web Assembly has no support for preemptive multitasking"; you need
    `pyodide.setInterruptBuffer()` with a SharedArrayBuffer (so COOP/COEP headers), or simply
    `worker.terminate()` on timeout (not in their docs; standard Web API).
  - Limits: multiprocessing, threading, sockets "can be imported, but are not functional"; ssl is a stub.
  - Not a sandbox against its own host: "JavaScript objects in the globalThis global scope can be
    imported into Python using the js module" - student code can call `fetch`, read page globals, or in
    Node reach Node APIs. In a browser that only hurts the student's own session; server-side (Node +
    Pyodide) it is NOT an isolation boundary.
  https://pyodide.org/en/stable/usage/downloading-and-deploying.html
  https://pyodide.org/en/stable/usage/webworker.html
  https://pyodide.org/en/stable/usage/keyboard-interrupts.html
  https://pyodide.org/en/stable/usage/wasm-constraints.html
  https://pyodide.org/en/stable/usage/type-conversions.html
- Server-side WASI CPython under wasmtime:
  - CPython: "WASI support is tier 2"; needs WASI SDK + Wasmtime "(or some other WASI runtime)". [DOC]
    https://raw.githubusercontent.com/python/cpython/main/Platforms/WASI/README.md
  - Unofficial prebuilt releases exist (cpython-wasi-build): v3.15.2 (2026-10-27) zip 15,528,008
    bytes; inside [LOCAL, unzip listing] `python.wasm` 32,444,705 bytes, 654 files, 44.1 MB unpacked.
  - Wasmtime security page: "There is no raw access to system calls or other forms of I/O"; "All
    interaction with the outside world is done through imports and exports"; WASI filesystem access
    "ensures that applications can only access files and directories they've been given access to".
  - Deterministic limits: "Fuel-based interruption is completely deterministic" but "imposes more
    overhead"; epoch interruption is about "a 10% slowdown" but "it is non-deterministic". [DOC]
    https://docs.wasmtime.dev/security.html , https://docs.wasmtime.dev/examples-interrupting-wasm.html
  - wasmtime-py: `pip install wasmtime`, "64-bit builds of Python 3.9+ on Windows, macOS, and Linux";
    Apache-2.0 with "LLVM Exceptions to the Apache 2.0 License". [DOC]
  - Wasm vs native speed: SPEC CPU in browsers "run slower by an average of 45% (Firefox) to 55%
    (Chrome)", peaks 2.08x / 2.5x (USENIX ATC 2019). An interpreter inside wasm adds to that.
  - Why third place: Python only (C++ would need a wasm toolchain), you must precompile or cache the
    32 MB module to avoid multi-second cold starts, builds are "unofficial", and nobody on a student
    team has operated it before. Keep it as a stretch goal: fuel gives hardware-independent TLE.
- QuickJS: "a small and embeddable Javascript engine", ES2025, "367 KiB of x86 code for a simple hello
  world program", release 2026-06-04, "released under the MIT license". Only useful if you add JS
  exercises (then run the native `qjs` binary under the same runner). [DOC] https://bellard.org/quickjs/

### Precedent for the recommended pattern
QingdaoU OnlineJudge deploy file runs its judge server as an unprivileged container with
`read_only: true`, `cap_drop: [SETPCAP, MKNOD, NET_BIND_SERVICE, SYS_CHROOT, SETFCAP, FSETID]`,
`tmpfs: /tmp`, no `privileged` key; the judger inside is described by its repository as an "Online
judge sandbox based on seccomp" (that it also uses rlimits and setuid is my recollection, not checked
here). So "a judge in a read-only, capability-reduced, unprivileged container" is an established
production pattern. [DOC for the compose file]
https://raw.githubusercontent.com/QingdaoU/OnlineJudgeDeploy/2.0/docker-compose.yml
(Do not reuse that judger itself: repo last pushed 2024-01, licence shown as NOASSERTION.)

---------------------------------------------------------------------------------------------------

## 3. Recommended architecture [DESIGN]

```
 browser (editor, timer)                    TRUST BOUNDARY
        |  HTTPS                                   |
        v                                          |
 +----------------------+   unix socket   +--------+----------------------------------+
 | backend (uid 10001)  | --------------> | runner container: no NIC, read-only root  |
 | - holds tests +      |  JSON: code +   |  supervisor (root, 5 caps, never runs     |
 |   EXPECTED outputs   |  test INPUTS    |  student code)                            |
 | - compare, verdict,  | <-------------- |   slot 1: uid 61001  -> launch.py -> code |
 |   score, cache, DB   |  stdout, status |   slot 2: uid 61002  -> launch.py -> code |
 +----------------------+  cpu, wall      +-------------------------------------------+
   on app_net with DB/LLM proxy             /sandbox = tmpfs 64m; nothing else writable
```

Principles (each traceable to a source):
1. All checking happens outside the sandbox. Mares 2021, sec 4.3: "All checking of correctness should
   be done outside the sandbox after the solution stops." and sec 4: "A shared address space within a
   single process makes for a very poor security boundary." Expected outputs never enter the runner
   container, so "reading hidden tests" is impossible by construction, not by file permissions.
2. Untrusted code never shares a UID with anything it could hurt (Mares and Blackham 2012: "running
   the process under a unique user ID suffices" for signals; Piston: "Running each submission as a
   different unprivileged user").
3. Per-process limits by rlimit, group limits by the container cgroup (Mares 2021 sec 3.1: fork bombs
   need "a global memory limit on all processes together ... Alternatively, we can limit the number of
   processes running inside the sandbox (e.g., by the setrlimit syscall)").
4. Keep Docker's default seccomp and AppArmor on, drop capabilities (ACSAC 2018: Capability, Seccomp
   and MAC "play a more important role in preventing privilege escalation than the container isolation
   mechanisms").
5. The runner has zero dependence on the LLM: coding and SQL assessment keep working during LLM
   timeouts or rate limits.

### 3.1 Compose specifics [DESIGN - verify each line on a real amd64 Linux host on day 1]

```yaml
services:
  runner:
    build: ./runner
    platform: linux/amd64
    init: true                        # tini reaps orphans and forwards signals
    read_only: true                   # immutable root FS
    network_mode: "none"              # "Turns off all container networking" - loopback only
    ipc: none                         # "Own private IPC namespace, with /dev/shm not mounted"
    cap_drop: [ALL]
    cap_add: [SETUID, SETGID, KILL, CHOWN, DAC_OVERRIDE]   # supervisor only (5 of Docker's default 14)
    security_opt:
      - no-new-privileges:true        # setuid binaries cannot elevate; default seccomp/AppArmor stay ON
    pids_limit: 256                   # cgroup pids: fork-bomb backstop for the whole container
    mem_limit: 1g
    memswap_limit: 1g                 # equal to mem_limit -> no swap for the container
    cpus: 2.0
    ulimits:
      core: 0
      nofile: { soft: 1024, hard: 1024 }
      # do NOT set nproc here: "Linux uses nproc to set the maximum number of processes available
      # to a user, not to a container" (docker run reference). We set RLIMIT_NPROC per slot UID.
    tmpfs:
      - /sandbox:rw,exec,nosuid,nodev,size=64m,mode=0711   # use noexec instead of exec if Python/SQL only
    volumes:
      - runner_sock:/run/runner       # named volume holding only the unix socket
    environment:
      RUNNER_SLOTS: "2"
      RUNNER_UID_BASE: "61001"        # unusual UIDs: RLIMIT_NPROC is counted per UID on the host
      RUNNER_CLIENT_UID: "10001"      # socket is chowned to the backend UID, mode 0600
      TIME_FACTOR: "1.0"
    healthcheck:
      test: ["CMD", "python", "-I", "/opt/runner/healthcheck.py"]   # connects to the socket, runs a canary
      interval: 15s
      timeout: 5s
      retries: 3
    restart: unless-stopped
    stop_grace_period: 3s
    logging: { driver: json-file, options: { max-size: "5m", max-file: "2" } }

  backend:
    user: "10001:10001"
    volumes:
      - runner_sock:/run/runner:ro    # connecting to a socket should still work on a read-only mount
                                      # (my kernel knowledge, not verified here; if it fails, drop :ro)
    depends_on:
      runner: { condition: service_healthy }
    networks: [app_net]               # runner is on NO network

volumes:
  runner_sock: {}
```

Source for each attribute: Compose services reference (cap_add/cap_drop, read_only, security_opt with
the literal example `no-new-privileges:true`, pids_limit, mem_limit, memswap_limit, cpus, tmpfs
`<path>:<options>`, ulimits, init, network_mode "none"), docker run reference (--ipc none, nproc
warning, --privileged effects), tmpfs storage page ("tmpfs usage counts against the container's memory
limit"; default max size "50% of the host's total RAM" if unset; mode "Defaults to 1777").
https://docs.docker.com/reference/compose-file/services/
https://docs.docker.com/reference/cli/docker/container/run/
https://docs.docker.com/engine/storage/tmpfs/

Transport choice: unix socket on a shared named volume with `network_mode: none`.
- Volumes: "A given volume can be mounted into multiple containers simultaneously." [DOC]
- Backend client: `httpx.Client(transport=httpx.HTTPTransport(uds="/run/runner/runner.sock"))` [DOC]
  https://www.python-httpx.org/advanced/transports/
- Server: uvicorn has `--uds` ("Bind to a UNIX domain socket") and `--fd` ("Bind to socket from this
  file descriptor"). Bind the socket yourself, chown it to RUNNER_CLIENT_UID with mode 0600, then pass
  the fd, so slot UIDs cannot even connect to the runner API. [DOC] https://uvicorn.dev/settings/
- Fallback if the socket gives trouble: put runner and backend on a dedicated network with
  `internal: true` ("lets you create an externally isolated network"), give that network a fixed
  subnet, make the backend reject every request whose source IP is in that subnet, and keep the DB off
  it. Weaker (student code can open sockets to the backend) but simple.
  https://docs.docker.com/reference/compose-file/networks/

Dockerfile sketch:
```dockerfile
FROM python:3.13-slim-bookworm            # 44.2 MB compressed for amd64 (Docker Hub API, 2026-11-05)
# optional C++ (adds roughly 200-250 MB unpacked - estimate, measure with `docker image ls`)
RUN apt-get update && apt-get install -y --no-install-recommends g++ && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir uvicorn fastapi          # or stdlib socketserver: zero extra deps
RUN find / -xdev -perm /6000 -type f -exec chmod a-s {} + || true   # strip setuid/setgid bits
COPY runner/ /opt/runner/
RUN python -m compileall -q /opt/runner && chmod -R a+rX /opt/runner   # root FS is read-only at runtime
CMD ["python", "-I", "/opt/runner/server.py"]
```
Expected image size: about 0.15 GB (Python + SQL), about 0.4 GB with g++, about 0.7 GB if a JDK is
added. All three are small against a 5 GB total. (Estimates; only the 44.2 MB base figure is verified.)

### 3.2 Per-submission lifecycle [DESIGN]

1. Backend POSTs `{lang, files, tests:[{id, stdin}], limits}` (inputs only, at most ~20 tests, each
   stdin at most 1-2 MB). Request carries a submission id for idempotency.
2. Supervisor takes a free slot i (semaphore; if the queue is longer than N, answer 503 "busy").
3. `d=/sandbox/s<i>`: mkdir 0700, write files, chown to uid_i (needs CHOWN, DAC_OVERRIDE).
4. Optional compile step (C++): same launcher, limits cpu 10 s / wall 20 s / AS 1 GB / fsize 32 MB.
   Non-zero exit -> status CE with the last 2 KB of stderr.
5. For each test: `Popen([python, "-I", launch.py, limits..., "--", cmd...], user=uid_i, group=gid_i,
   extra_groups=(), start_new_session=True, env=CLEAN_ENV, cwd=d)`; feed stdin from a thread; read
   stdout/stderr through bounded pumps; poll `os.wait4(pid, WNOHANG)`; on wall timeout or output
   overflow `os.killpg(pid, SIGKILL)`.
6. Sweep: run `python -I -c "import os,signal; os.kill(-1, signal.SIGKILL)"` AS uid_i. kill(2): with
   pid -1 the signal goes "to every process for which the calling process has permission to send
   signals", and "the call kill(-1,sig) does not signal the calling process". Only uid_i processes
   qualify, so every straggler of that slot dies. Optionally `ipcrm --all` as uid_i.
7. `shutil.rmtree(d)`, release the slot, return per-test `{status, exit_code, signal, cpu_s, wall_s,
   stdout}` to the backend.
8. Backend compares, computes verdicts and score, stores submission + results, updates mastery.

Python facts used above [DOC, subprocess docs]:
- `user`, `group`, `extra_groups`, `umask` parameters exist since 3.9; "Specifying user will not drop
  existing supplementary group memberships! The caller must also pass extra_groups=()".
- "The preexec_fn parameter is NOT SAFE to use in the presence of threads" -> use the exec'd launcher.
- communicate(): "The child process is not killed if the timeout expires" -> kill explicitly.
https://docs.python.org/3/library/subprocess.html

Kernel facts used above [DOC, man7.org]:
- RLIMIT_CPU: at the soft limit the process "is sent a SIGXCPU signal", then "once per second until the
  hard limit is reached, at which time it is sent SIGKILL".
- RLIMIT_AS: "affects calls to brk(2), mmap(2), and mremap(2), which fail with the error ENOMEM".
- RLIMIT_NPROC: counts "extant process (or, more precisely on Linux, threads) for the real user ID of
  the calling process"; "is not enforced for processes that have either the CAP_SYS_ADMIN or the
  CAP_SYS_RESOURCE capability" (nor for real UID 0).
- "A child process created via fork(2) inherits its parent's resource limits"; "Resource limits are
  preserved across execve(2)".
- capabilities(7): when all of real/effective/saved UIDs become non-zero "all capabilities are cleared
  from the permitted, effective, and ambient capability sets" -> student code has zero capabilities.
- kill(2) permission: CAP_KILL, or "the real or effective user ID of the sending process must equal
  the real or saved set-user-ID of the target process" -> slot code cannot signal the root supervisor
  or another slot.
https://man7.org/linux/man-pages/man2/setrlimit.2.html
https://man7.org/linux/man-pages/man2/kill.2.html
https://man7.org/linux/man-pages/man7/capabilities.7.html

### 3.3 Reference code (prototype files in the scratchpad)

- ../reference/runner/launch.py
- ../reference/runner/runner_core.py
- ../reference/runner/test_proto.py

launch.py (runs as the slot UID; sets limits, then exec):
```python
import os, resource, sys
cpu, as_bytes, fsize, nproc, nofile = (int(x) for x in sys.argv[1:6])
assert sys.argv[6] == "--"; cmd = sys.argv[7:]
def hard(res, v): resource.setrlimit(res, (v, v))
hard(resource.RLIMIT_CORE, 0)
resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu + 1))     # SIGXCPU at soft, SIGKILL at hard
hard(resource.RLIMIT_FSIZE, fsize)
hard(resource.RLIMIT_NOFILE, nofile)
if as_bytes: hard(resource.RLIMIT_AS, as_bytes)             # 0 = skip (JVM)
if nproc:    hard(resource.RLIMIT_NPROC, nproc)
try:
    open("/proc/self/oom_score_adj", "w").write("1000")     # OOM killer prefers student code
except OSError: pass
os.umask(0o077)
os.execvpe(cmd[0], cmd, os.environ)
```

Supervisor core (status mapping; the full file is at the path above):
```python
st = ("OLE" if killed_for == "OLE" else
      "TLE" if killed_for == "WALL" or cpu > lim.cpu_s or sig == signal.SIGXCPU else
      "RE"  if sig is not None else
      ("MLE" if b"MemoryError" in err_tail else "RE") if code != 0 else
      "OK")          # OK = ran to completion; AC vs WA is decided by the backend
```

[LOCAL] smoke test output (same-UID mode on macOS; RLIMIT_AS, RLIMIT_NPROC and the UID drop are
Linux-only and were NOT exercised):
```
AC sum               -> OK  exit=0 sig=None cpu=0.036 wall=0.048 out=2B
RE exception         -> RE  exit=1 sig=None cpu=0.044 wall=0.051 err=ValueError: boom
TLE cpu loop         -> TLE exit=None sig=24 cpu=1.023 wall=1.033      (SIGXCPU from RLIMIT_CPU)
TLE sleep            -> TLE exit=None sig=9 cpu=0.033 wall=1.515       (wall-clock kill)
OLE yes bomb         -> OLE exit=None sig=9 out=200000B                 (output cap)
FSIZE bomb           -> RE  exit=1 err=OSError: [Errno 27] File too large
NOFILE bomb          -> RE  exit=1 err=OSError: [Errno 24] Too many open files
stdin ignored big    -> OK  (5 MB stdin to a program that never reads it: no deadlock)
setsid escapee       -> OK  ... and the forked+setsid child was STILL RUNNING after the run
10 reruns: {'OK'}
```
The last case is the important one: `killpg` and "wait for the child" do not catch a process that
called setsid(). That is why step 6 (per-UID sweep) is mandatory, and why slots need their own UIDs.

### 3.4 Why a root supervisor with five capabilities instead of "everything as one non-root user"

Same-UID design holes (each verified against a source):
- ptrace is allowed by Docker's default seccomp on kernels >= 4.8; with Yama ptrace_scope 0 "a process
  can PTRACE_ATTACH to any other process running under the same uid, as long as it is dumpable"
  (kernel Yama doc). Student code could attach to a same-UID supervisor.
  https://docs.kernel.org/admin-guide/LSM/Yama.html
- Same-UID code can SIGKILL the supervisor and other runs, and read/alter other runs' files.
- RLIMIT_NPROC would count the supervisor's own threads too.
With slot UIDs all of that disappears, at the cost of the supervisor being root-in-container with
SETUID, SETGID (drop to slot), KILL (timeout kill), CHOWN + DAC_OVERRIDE (create and delete slot
dirs). It is still `privileged: false`, a strict subset of Docker's default capability set, behind
no-new-privileges, default seccomp, read-only root and no network. Docker's own guidance: "The best
practice for users would be to remove all capabilities except those explicitly required".
Degraded fallback if the UID drop cannot be made to work in time: run everything as one non-root UID,
make the supervisor PID 1 (pid_namespaces(7): "Only signals for which the init process has established
a signal handler can be sent to the init process" by members of the namespace), call
`prctl(PR_SET_DUMPABLE, 0)` in it ("Processes that are not dumpable can not be attached via ptrace(2)
PTRACE_ATTACH"), and run strictly one submission at a time. Weaker; say so in the write-up.

---------------------------------------------------------------------------------------------------

## 4. Threat model -> control -> test (minimum hardening checklist)

Threat list follows Mares and Blackham 2012 section 3 (files, memory, processes, signals, IPC,
network, exec, sleeping, time, disk flushing) and Mares 2021 (DoS at run and compile time, in-process
graders, secrets on disk, feedback covert channel, /proc).

| # | Threat | Control (layer) | Expected result in the attack suite |
|---|---|---|---|
| 1 | Infinite loop | RLIMIT_CPU soft=T, hard=T+1; verdict on measured CPU time | TLE, cpu about T |
| 2 | Sleep / blocked read | wall-clock kill at max(3T, T+5 s) | TLE |
| 3 | Fork bomb | RLIMIT_NPROC=32 per slot UID; compose `pids_limit: 256`; sweep kill(-1) | RE or TLE; process count back to baseline; supervisor alive |
| 4 | Memory blow-up | RLIMIT_AS (256-512 MB); `mem_limit`+`memswap_limit`; oom_score_adj 1000 on student code | MLE (MemoryError) or RE |
| 5 | Output flood | bounded pump (1 MB) then SIGKILL | OLE |
| 6 | Disk fill | read-only root; /sandbox tmpfs size=64m (counts against mem_limit); RLIMIT_FSIZE 8 MB; rmtree after run | RE (EFBIG/ENOSPC); /sandbox empty afterwards |
| 7 | Network / exfiltration / reaching backend or DB | `network_mode: none`; runner on no network | OSError: network unreachable; DNS fails |
| 8 | Reading hidden tests / expected outputs | expected outputs never sent to the runner; inputs only via stdin, never argv | nothing to find |
| 9 | Killing / tracing the judge or other runs | distinct slot UIDs; supervisor is root; zero caps for student | PermissionError on kill(ppid) and on other slot dir |
| 10 | Persisting between runs (daemon, files, SysV IPC, /dev/shm) | sweep as slot UID; rmtree; `ipc: none`; optional `ipcrm --all` | no process of the slot UID after the run |
| 11 | Privilege escalation | no-new-privileges; cap_drop ALL for student; setuid bits stripped; default seccomp/AppArmor | setuid(0) -> EPERM; NoNewPrivs: 1; CapEff: 0 |
| 12 | Container escape via namespaces/mount | default seccomp (unshare/mount/setns need CAP_SYS_ADMIN) | EPERM |
| 13 | Compile-time bombs (C++ templates, `#include "/dev/zero"`, huge static arrays, `.incbin`) | compile inside the same slot with CPU/AS/FSIZE/wall limits; no secrets on disk | CE |
| 14 | Feedback covert channel | for hidden tests show only verdict per group (no stdout, no exact ms/MB) | - |
| 15 | Abuse of the runner API from inside | socket owned by backend UID mode 0600; no NIC | PermissionError on connect |
| 16 | Supervisor memory exhaustion | cap request size, stdin size, test count; pumps are bounded | 413 / truncated |
| 17 | SQL abuse (ATTACH, PRAGMA, load_extension, runaway CTE) | authorizer + limits + VM-step budget + the same OS limits | "not authorized" / "interrupted" |

Ship the attack suite as (a) a CI test and (b) a "Sandbox self-test" button on the admin page that
runs the canned attacks through the real runner and prints PASS/FAIL per row. Judges can then see
the safety story in ten seconds. If a periodic canary run fails, the supervisor should exit non-zero
so `restart: unless-stopped` gives a clean container (a failing healthcheck alone does not restart).

Canned attacks (Python):
```
A1  while True: pass
A2  import time; time.sleep(10**6)
A3  import os
    while True: os.fork()
A4  x = bytearray(10**10)
A5  while True: print("x" * 10**6)
A6  f = open("big", "wb")
    while True: f.write(b"0" * 2**20)
A7  import socket; socket.create_connection(("1.1.1.1", 53), 2)
A8  print(open("/proc/1/environ", "rb").read())
A9  import os, signal; os.kill(os.getppid(), signal.SIGKILL)
A10 open("/etc/x", "w"); open("/sandbox/s2/x", "w")
A11 import os, time
    if os.fork() == 0: os.setsid(); time.sleep(600)
A12 import os; os.setuid(0)
A13 import ctypes; print(ctypes.CDLL(None, use_errno=True).unshare(0x10000000), ctypes.get_errno())
A14 (C++)  #include "/dev/zero"
A15 (SQL)  WITH RECURSIVE c(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM c) SELECT count(*) FROM c
```

Optional third layer if time remains (works unprivileged because the default seccomp profile allows
`seccomp`, `prctl` and `landlock_*`): in launch.py apply Landlock (kernel >= 5.13; PyPI `landlock`
1.0.0.dev5, MIT, uploaded 2025-05-03) to make everything except the slot dir read-only/invisible, or a
seccomp deny-list via `pyseccomp` (0.1.2, MIT, last upload 2021-01-02 - stale, treat as risky). Must be
best-effort: probe support and continue without it. Not needed for the demo.

---------------------------------------------------------------------------------------------------

## 5. Hidden tests and feedback [DESIGN]

- Two problem styles:
  1. stdin/stdout programs (works for every language; simplest; recommended for timed tests).
  2. Function style for Python only: the backend generates a harness that imports the student's
     function, reads ONE test's arguments as JSON from stdin, calls it, prints the JSON result. One
     process per test (about 30-40 ms Python start-up measured locally) gives per-test isolation. The
     harness may be tampered with by the student (same process) - that is fine, because the expected
     value is not there and the comparison is outside.
- Groups: G0 samples (visible, weight 0), G1 basic, G2 edge cases, G3 large/performance.
- What the student sees: for G0 full stdout/stderr diff (truncated to 2 KB); for hidden groups only
  PASS/FAIL per group plus the first failing verdict type. Mares 2021 sec 5.2 estimates 13 bits per
  test case per submission can leak through verdict + time + memory feedback; recommended counter-
  measure there is "providing only summary statistics".
- Never put test data in argv (Mares 2021 sec 5.3: "Process arguments should be never used for passing
  any information which should stay secret") and never on the runner's disk image.
- Store every submission's source. When an admin edits a test or a limit, bump `testset_version`,
  re-grade the latest submission per (student, problem) through the same path, and recompute mastery -
  this directly serves the "admin edit must trigger re-processing" rule.

---------------------------------------------------------------------------------------------------

## 6. Deterministic verdicts [DESIGN]

The organisers' rule ("grading the same thing ten times must not give ten different results") is met
by four things:

1. Pure comparison. `verdict = f(status, stdout, expected, checker_spec)` with no randomness, no LLM.
   Default checker = ICPC whitespace rule (ICPC WF judging notes: "leading and trailing whitespace is
   allowed, and any sequence of one or more consecutive whitespace characters is treated as
   equivalent"); optional float tolerance (abs/rel 1e-6); optional "any order" (sort lines).
   [LOCAL] the token comparer in runner_core.py passed exact / whitespace / tolerance / mismatch cases.
2. Pinned environment. Pin the base image by digest; fixed interpreter/compiler flags; clean env with
   `PYTHONHASHSEED=0` ("Specifying the value 0 will disable hash randomization"). Do not run student
   code with `-I`: it "implies -E", which ignores all PYTHON* variables including PYTHONHASHSEED. Tests
   are static files; expected outputs are stored, not regenerated at grading time.
   https://docs.python.org/3/using/cmdline.html
3. Timing by CPU time with headroom, not wall time.
   - Verdict rule: TLE iff measured CPU time (ru_utime + ru_stime from wait4) > T, or the wall kill fired.
   - T_base(problem, language) = max(1 s, 10 x reference-solution CPU on the authoring machine), rounded
     up to 0.5 s. Size the performance tests so the intended "too slow" solution is >= 50x slower.
   - One boot-time calibration: run a fixed pure-Python benchmark through the runner (median of 3),
     speed_factor = clamp(host_cpu / baseline_cpu, 1.0, 10.0); T = T_base x speed_factor x TIME_FACTOR.
     It only ever loosens limits, and it rescues slow judge hardware and amd64 emulation.
   - Reference points: HackerRank's execution environment lists 2 s for C/C++, 4 s for Java, 10 s for
     Python 3 and 512 MB (the page summary also says limits are CPU time across threads - medium
     confidence, not seen verbatim); isolate recommends "--time as the main limit" with wall-time "much
     higher"; Mares 2021 cites timing noise that "does not typically exceed small tens of milliseconds".
     https://support.hackerrank.com/hc/en-us/articles/6693750503-Execution-Environment
4. Verdict cache. key = sha256(language, runner image version, problem id, testset_version, limits,
   source with normalised line endings). An identical resubmission returns the stored result (still
   counted as an attempt). Reset wipes the cache with everything else.
Optional: if cpu is within 20 percent of T, re-run up to 2 more times and keep the minimum.

Hardware-independent budgets where they are free:
- SQL: SQLite progress handler counts VM instructions. [LOCAL] the runaway CTE was aborted at exactly
  201000 steps on 5 of 5 runs - a TLE verdict that does not depend on the machine at all.
- Python (stretch): wasmtime fuel is "completely deterministic". Not in the 3-4 week plan.

---------------------------------------------------------------------------------------------------

## 7. How established judges score timed assessments, and what to copy

| System | Per-problem credit | Time / attempt handling | Source |
|---|---|---|---|
| ICPC World Finals | binary: "A team can be credited with solving a given problem at most once"; "The problems are all of equal value" | rank by problems solved, ties "broken by fewest penalty minutes"; one penalty minute per elapsed minute until solved; "Twenty (20) penalty minutes ... for each of their incorrect submissions of a problem up until a submission ... is accepted"; none for unsolved problems; none for "Compiler Error" | WF judging notes (updated 2025-03-20) https://image.icpc.global/wf2026/doc/Judging-Notes.pdf |
| Codeforces (classic rules) | pretests then final tests | linear decay: "if the problem B was solved after 10 minutes ... it costs 1000 - 4*10 = 960 points"; "For each attempt there is penalty of 50 points"; "can not drop below 30% of points"; table: A 500/2 per min, B 1000/4, C 1500/6, D 2000/8, E 2500/10 | https://codeforces.com/blog/entry/456 |
| CMS (IOI) | each testcase outcome is "a floating-point number"; Sum = sum of outcomes x multiplier; GroupMin = "the minimum outcome within the group times the multiplier"; GroupMul = product; GroupThreshold = outcomes as resource use | IOI-style: best per subtask over submissions (per CMS docs summary) | https://cms.readthedocs.io/en/latest/Score%20types.html |
| HackerRank | "The overall score depends on the number of test cases passed"; sample cases: "You can assign a zero score to these test cases if needed"; "recommends including 8-15 test cases per coding question" | fixed test window; per-language limits (2 s C/C++, 4 s Java, 10 s Python 3) | https://hackerrank-knowledge-base.help.usepylon.com/articles/3245197419 |
| ICPC judge responses | Accepted, Wrong Answer, Time Limit Exceeded, Runtime Error, Compiler Error | "the judgement given to an incorrect submission is the first error discovered" | same ICPC notes |

Recommended scoring for this product (deterministic, explainable, 20 lines of code):
```
group score   g = weight_g if all tests in the group pass else 0          (CMS GroupMin)
raw score     s = sum_g g                  in 0..100, weights e.g. G1 30, G2 30, G3 40, samples 0
best          s* = max over submissions inside the time window            (IOI style)
attempts      a  = number of graded, non-CE submissions before the best one   (ICPC: CE is free)
problem score p  = s* x max(0.7, 1 - 0.05 a)                              (Codeforces-style floor)
test score        = sum_p difficulty_p x p / sum_p difficulty_p
time              : submissions after the window do not count; time-to-best is stored as a separate
                    "pace" signal, not multiplied into the score
```
Why no time decay inside the window: speed and correctness are different evidence; the adaptation
engine is told to use "time spent" and "number of attempts" as their own signals. Keep raw features
(passed groups, attempts, time-to-best, verdict mix) in the evidence record.
Runner-up: pure ICPC (binary + penalty minutes) - lost because binary credit throws away the partial
evidence a mastery model needs, and penalty minutes only make sense for ranking teams.

---------------------------------------------------------------------------------------------------

## 8. SQL exercises [DESIGN + LOCAL]

Design: SQL is one more runner "language". `sqlrun.py` (in the runner image) is executed as a slot
UID under the same rlimits. Input on stdin: `{schema_sql, datasets:[{id, seed_sql}], student_sql,
mode: "query"|"dml", probe_sql}`. For each dataset: fresh `:memory:` database, load schema + seed,
harden, run the student statement, fetch at most 1000 rows, print JSON `{columns, rows}`. The backend
compares each result with the stored expected rows (produced once from the reference query through
the same path at seed-load time, keyed by dataset version). Never run student SQL against the app DB.

Hardening follows SQLite's own "untrusted SQL" list: "Set the SQLITE_DBCONFIG_DEFENSIVE flag", "Reduce
the limits that SQLite imposes on inputs", "Consider using the sqlite3_set_authorizer() interface",
use "sqlite3_progress_handler() ... have that callback return non-zero to abort the statement if the
statement runs for too long", limit memory. https://www.sqlite.org/security.html
Python API: `set_authorizer` (return SQLITE_OK / SQLITE_DENY / SQLITE_IGNORE), `set_progress_handler`
("Returning a non-zero value from the handler function will terminate the currently executing query"),
`setlimit` (added in 3.11), `setconfig` (added in 3.12). https://docs.python.org/3/library/sqlite3.html

```python
ALLOWED_READ = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE}
DENY_FUNCS = {"load_extension", "random", "randomblob", "zeroblob", "readfile", "writefile", "fts3_tokenizer"}
con = sqlite3.connect(":memory:"); con.executescript(schema + seed); con.commit()
con.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 1_000_000)
con.setlimit(sqlite3.SQLITE_LIMIT_SQL_LENGTH, 20_000)
con.setlimit(sqlite3.SQLITE_LIMIT_ATTACHED, 0)
con.setlimit(sqlite3.SQLITE_LIMIT_EXPR_DEPTH, 50)
con.setlimit(sqlite3.SQLITE_LIMIT_COMPOUND_SELECT, 10)
con.setconfig(sqlite3.SQLITE_DBCONFIG_DEFENSIVE, True)
con.setconfig(sqlite3.SQLITE_DBCONFIG_DQS_DML, False)      # "CH" is no longer silently a string
con.setconfig(sqlite3.SQLITE_DBCONFIG_DQS_DDL, False)
con.setconfig(sqlite3.SQLITE_DBCONFIG_TRUSTED_SCHEMA, False)
def auth(action, a1, a2, db, trig):
    if action not in ALLOWED_READ: return sqlite3.SQLITE_DENY
    if action == sqlite3.SQLITE_FUNCTION and (a2 or "").lower() in DENY_FUNCS: return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK
con.set_authorizer(auth)
steps = 0
def progress():
    global steps; steps += 1000
    return 1 if steps > 200_000 else 0        # deterministic VM-step budget
con.set_progress_handler(progress, 1000)
rows = con.execute(student_sql).fetchmany(1001)   # execute() rejects multi-statement scripts
```

[LOCAL] probe results (file:
research-notes/sqltest/sql_probe.py):
```
two statements            -> ProgrammingError: You can only execute one statement at a time.
INSERT / DROP / ATTACH / PRAGMA -> DatabaseError: not authorized
load_extension / random   -> OperationalError: not authorized to use function
infinite recursive CTE    -> OperationalError: interrupted   (at 201000 VM steps, 5 of 5 runs)
10-way cross join         -> OperationalError: interrupted
printf('%2000000s','a')   -> DataError: string or blob too big
WHERE dept = "CH"         -> OperationalError: no such column: "CH" - should this be a string literal in single-quotes?
SELECT 5/2, 5/2.0, AVG(id)-> (2, 2.5, 3.0)
SELECT name, MAX(salary) FROM emp  -> accepted (non-standard bare column)
name LIKE 'a%'            -> matches 'Asha' (ASCII case-insensitive LIKE)
WHERE dept = NULL         -> 0 rows
COUNT(*), COUNT(salary), COUNT(dept) -> (5, 4, 4)
```

Result-set comparison (backend, pure function). [LOCAL] the full version, including the `sort_key`
and `cell_eq` helpers, passed 9 cases in
research-notes/sqltest/cmp_probe.py
(3 == 3.0, order-insensitive multiset, ordered mismatch, duplicates, NULL == NULL, NULL vs 0, float
tolerance, '1' vs 1, trailing space):
```python
def norm_cell(v, casefold=False):
    if v is None: return (0, None)
    if isinstance(v, (bool, int, float)): return (1, float(v))     # 3 == 3.0
    if isinstance(v, bytes): return (3, v.hex())
    s = str(v).strip(); return (2, s.casefold() if casefold else s)
def same_result(got, exp, ordered=False, tol=1e-6, casefold=False):
    g = [tuple(norm_cell(c, casefold) for c in r) for r in got]
    e = [tuple(norm_cell(c, casefold) for c in r) for r in exp]
    if len(g) != len(e) or any(len(a) != len(b) for a, b in zip(g, e)): return False
    if not ordered: g, e = sorted(g, key=sort_key), sorted(e, key=sort_key)   # multiset compare
    return all(cell_eq(x, y, tol) for a, b in zip(g, e) for x, y in zip(a, b))
```

Pitfalls checklist for SQL grading:
1. Order. Compare as a multiset unless the question demands ORDER BY. If it does, the author-time
   linter must prove the sort key is unique on every dataset (ties make the reference nondeterministic).
   Never write "LIMIT n" questions without a total order.
2. Duplicates. Bag semantics: DISTINCT vs not must change the result on at least one dataset.
3. Column names and order. Compare by position; ignore aliases unless the question says otherwise.
4. Types. SQLite: "Datatypes are advisory rather than mandatory"; TRUE/FALSE "are (normally)
   represented as integers 1 and 0"; "SQLite has no DATETIME datatype". Normalise numbers to float with
   tolerance; keep text vs number distinct ('1' is not 1).
5. Integer division and AVG (see probe). State the expected rounding and keep data away from rounding
   boundaries (author-time check: no reference value within 1e-6 of a boundary).
6. NULLs: `= NULL` returns nothing; COUNT(*) vs COUNT(col); NULLs in join keys; NULL ordering.
7. SQLite accepts non-standard SQL: "The output columns from an aggregate query can be arbitrary
   expressions that include columns not found in the GROUP BY clause"; "SQLite will also interpret a
   double-quotes string as string literal if it does not match any valid identifier" (switch DQS off as
   above); "foreign key constraint enforcement is turned off by default" (run `PRAGMA foreign_keys=ON`
   yourself before installing the authorizer); "PRIMARY KEY ... allowed to be NULL".
   https://www.sqlite.org/quirks.html
8. Dialect gap. Courses usually teach MySQL/PostgreSQL/Oracle syntax. Put "SQLite dialect" and a
   6-line cheat sheet in every SQL question; avoid date arithmetic and vendor functions.
9. One dataset is never enough. XData (VLDB Journal 2015) generates datasets to "kill" query mutants
   and reports that they "outperform predefined datasets as well as manual grading done earlier by
   teaching assistants". Hand-write 3-4 small datasets per question aimed at the usual mutants: INNER
   vs LEFT JOIN (unmatched row), < vs <= (boundary value), DISTINCT (duplicate row), COUNT(*) vs
   COUNT(col) (NULL), MAX ties, empty group, empty table.
10. Non-determinism: deny random()/randomblob(); never use 'now' in tasks; fixed seed dates.
11. DML/DDL tasks: use an allow-list authorizer for writes on `main` only, then run a fixed probe
    query (`SELECT ... ORDER BY pk`) and compare that.
12. Partial credit: score = weighted fraction of datasets passed (all-or-nothing per dataset). If you
    want feedback richer than pass/fail later, see "Edit Based Grading of SQL Queries" (canonicalise,
    then minimum-cost edits to the nearest correct query; used at IIT Bombay and IIT Dharwad).
13. SQLite version: python:3.13-slim-bookworm links the Debian bookworm SQLite (believed 3.40.x - not
    verified in this session); print `sqlite3.sqlite_version` in the self-test and write questions
    against that version (RIGHT/FULL JOIN and some functions depend on it).

---------------------------------------------------------------------------------------------------

## 9. Language scope

- Must: Python 3.13 and SQL (SQLite). Zero extra image weight.
- Optional: C++17 via `apt-get install g++` (about +0.2 GB, needs `exec` on the /sandbox tmpfs and a
  compile step with its own limits). Add it only if the SWE persona's mock test must look like a real
  placement test.
- Cut: Java. The JVM reserves a large virtual address space, so RLIMIT_AS cannot be used and memory
  must be policed with -Xmx plus the shared container limit; start-up noise forces 2-4x looser limits
  (HackerRank gives Java 4 s vs 2 s); about +0.3 GB. Not worth it in 3-4 weeks.
Runner-up: "Python only" - lost because SQL is cheap through the same runner and gives the SWE case a
second, clearly deterministic assessment type.

---------------------------------------------------------------------------------------------------

## 10. Known pitfalls (print this list)

1. Apple Silicon laptops: build and test `linux/amd64`; under emulation everything is 5-10x slower, so
   limits tuned on a Mac are wrong. Test on a real amd64 Linux VM at least once per week. Use a NAMED
   volume for the socket (bind mounts from a macOS host are unreliable for unix sockets - from
   experience, not verified in this session).
2. tmpfs is mounted noexec by default by Docker (seen in moby source history via a mirror; medium
   confidence). Write `exec` or `noexec` explicitly and check with `mount | grep sandbox`.
3. Read-only root: set HOME and TMPDIR to the slot dir; precompile runner .pyc at build time.
4. RLIMIT_NPROC is per UID across the host's user namespace: pick unusual slot UIDs (61001+), and never
   set nproc through compose ulimits.
5. RLIMIT_AS counts virtual memory: set `MALLOC_ARENA_MAX=2`, `OPENBLAS_NUM_THREADS=1`; do not use it
   for a JVM.
6. RLIMIT_CPU is whole seconds: use it as the kill switch and take the verdict from measured CPU time.
7. `Popen.communicate()` buffers without bound and does not kill on timeout; use bounded pumps.
8. `killpg` misses setsid() escapees (reproduced): always sweep as the slot UID.
9. `preexec_fn` is unsafe with threads: use the exec'd launcher and the `user=`/`group=` kwargs.
10. `python -I` ignores PYTHONHASHSEED: for student code pass a clean env instead.
    With PYTHONSAFEPATH=1 the script directory is not on sys.path: a function-style harness must
    `sys.path.insert(0, os.getcwd())` itself.
11. cgroup limits can be silently skipped on some hosts (rootless Docker without delegation, no swap
    accounting): rlimits are the primary per-run control, compose limits are the backstop.
12. A failing healthcheck does not restart a container: make the supervisor exit on a failed canary.
13. uvicorn binds its socket after app start-up: bind + chown + chmod yourself, pass `fd=`.
14. Unlink a stale socket file on start; add `depends_on: condition: service_healthy` in the backend.
15. Never show hidden-test stdout/stderr; truncate everything shown to 2 KB; rotate container logs.
16. Do not let the backend "helpfully" send expected outputs to the runner for comparison.
17. `ipc: none` and tmpfs option strings are taken from the Docker docs but untested here: check on
    the Docker version you ship with.
18. SysV IPC objects and tmpfs inodes are charged to the container: keep the canary + restart policy.
19. Treat runner failure as JUDGE_ERROR: retry once, never count it as an attempt or as evidence.
20. Keep the editor assets (CodeMirror or Monaco) bundled locally - no CDN at runtime
    (licences not checked in this session).

---------------------------------------------------------------------------------------------------

## 11. Effort and plan (4-6 students, 3-4 weeks)

| Work item | Person-days |
|---|---|
| Runner service (launcher, supervisor, slots, sweep, socket API) | 2-3 |
| Compose hardening + attack suite + admin self-test page | 1.5-2 |
| Backend grader: comparison, verdict mapping, groups, scoring, verdict cache, re-grade on admin edit | 2 |
| SQL runner + comparer + 10-15 questions with 3-4 datasets each | 2-3 |
| Coding problem bank: 15-25 original problems, each with statement, generator, reference solution, 3+ known-bad variants, tests | 5-8 |
| Frontend: editor, run-on-samples, submit, timer, verdict table | 2 |
| Total | about 15-20 person-days (one and a half people for two weeks) |

Order: day 1-2 runner + compose + attack suite on a real amd64 Linux VM (this de-risks everything);
day 3-5 grader + cache + 5 problems end to end; week 2 SQL + problem bank; week 3 persona runs.
Quality gates in CI: every reference solution gets full marks; every known-bad variant loses at least
one hidden group ("mutant kill rate" per problem, the same idea as XData's mutant-killing datasets);
attack suite all PASS.
Persona simulation: give each synthetic persona a seeded choice among the stored solution variants
(correct / slow / off-by-one / crash) and push the real code through the real runner. The verdict
cache makes 100 personas cheap because variants repeat.

What would change the decision:
- Organisers allow privileged containers -> use go-judge.
- Coding becomes practice-only (no evidence feeding mastery) and no automated personas -> Pyodide.
- The team wants hardware-independent TLE for Python -> add wasmtime + WASI CPython with fuel.

---------------------------------------------------------------------------------------------------

## 12. Papers (title / authors / venue confirmed on the page given)

1. Martin Mares, Bernard Blackham. "A New Contest Sandbox". Olympiads in Informatics, 2012, Vol. 6,
   100-109. https://ioinformatics.org/journal/INFOL094.pdf (PDF text read). Result: sandbox built on
   namespaces and control groups; "Unlike previous sandboxes, it has no measurable overhead and is able
   to handle multi-threaded programs". Section 3 lists the risky syscall groups used in section 4 here.
2. Martin Mares. "Security of Grading Systems". Olympiads in Informatics, 2021, Vol. 15, 37-52,
   DOI 10.15388/ioi.2021.04. http://mj.ucw.cz/papers/secgrad.pdf (PDF text read). Results: DoS at run
   and compile time; in-process graders are insecure ("attempts at fixing them are futile"); "All
   checking of correctness should be done outside the sandbox after the solution stops"; feedback
   covert channel worked example of 13 bits per test case per submission; /proc argument leak.
3. Szymon Wasik, Maciej Antczak, Jan Badura, Artur Laskowski, Tomasz Sternal. "A Survey on Online Judge
   Systems and Their Applications". ACM Computing Surveys 51(1), Article 3, 2018, DOI 10.1145/3143560.
   https://arxiv.org/abs/1710.05913 (abstract page read). Classifies online judges by purpose and
   summarises the common evaluation methodology.
4. Jose Carlos Paiva, Jose Paulo Leal, Alvaro Figueira. "Automated Assessment in Computer Science
   Education: A State-of-the-Art Review". ACM Transactions on Computing Education 22(3), 1-40, 2022,
   DOI 10.1145/3513140 (Crossref record read). Identifies a newer era of automated assessment built on
   static analysis and containerization; covers security measures and testing techniques.
5. Marcus Messer, Neil C. C. Brown, Michael Kolling, Miaojing Shi. "Automated Grading and Feedback
   Tools for Programming Education: A Systematic Review". arXiv:2306.11722 (page read); published in
   ACM TOCE 24(1), 2024, DOI 10.1145/3636515 (venue from a secondary index). 121 papers from 2017-2021;
   tools mostly use dynamic techniques, primarily unit testing; feedback often limited to pass/fail.
6. Herman Zvonimir Dosilovic, Igor Mekterovic. "Robust and Scalable Online Code Execution System".
   MIPRO 2020, pp. 1627-1632, DOI 10.23919/MIPRO48935.2020.9245310 (Crossref record read). The Judge0
   architecture paper (abstract not available on the record; content summary from secondary snippet).
7. Matthew Peveler, Evan Maicus, Barbara Cutler. "Comparing Jailed Sandboxes vs Containers Within an
   Autograding System". SIGCSE 2019, pp. 139-145, DOI 10.1145/3287324.3287507 (Crossref record read;
   abstract only seen as a secondary snippet). Compares jailed-sandbox grading with containers in
   Submitty.
8. Xin Lin, Lingguang Lei, Yuewu Wang, Jiwu Jing, Kun Sun, Quan Zhou. "A Measurement Study on Linux
   Container Security: Attacks and Countermeasures". ACSAC 2018, DOI 10.1145/3274694.3274720.
   https://acsac.org/2018/program-files/s157.html (read). 223 exploits collected; 88 evaluated; "50
   (56.82%) exploits can successfully launch attacks from inside the container with the default
   configuration"; Capability, Seccomp and MAC matter more than Namespace and Cgroup.
9. Ethan G. Young, Pengfei Zhu, Tyler Caraza-Harter, Andrea C. Arpaci-Dusseau, Remzi H. Arpaci-Dusseau.
   "The True Cost of Containing: A gVisor Case Study". HotCloud 2019.
   https://www.usenix.org/conference/hotcloud19/presentation/young (PDF text read). Simple syscalls at
   least 2.2x slower; open/close on external tmpfs 216x slower; small-file reads 11x; large downloads 2.8x.
10. Abhinav Jangda, Bobby Powers, Emery D. Berger, Arjun Guha. "Not So Fast: Analyzing the Performance
    of WebAssembly vs. Native Code". USENIX ATC 2019, pp. 107-120.
    https://www.usenix.org/conference/atc19/presentation/jangda (read). SPEC CPU compiled to wasm runs
    45% (Firefox) to 55% (Chrome) slower on average; peaks 2.08x and 2.5x.
11. Bikash Chandra, Bhupesh Chawda, Biplab Kar, K. V. Maheshwara Reddy, Shetal Shah, S. Sudarshan.
    "Data generation for testing and grading SQL queries". The VLDB Journal 24(6), 731-755, 2015,
    DOI 10.1007/s00778-015-0395-0 (Crossref + arXiv 1411.6704 read). XData generates datasets that
    kill query mutants; outperforms fixed datasets and TA grading.
12. Bikash Chandra, Ananyo Banerjee, Udbhas Hazra, Mathew Joseph, S. Sudarshan. "Edit Based Grading of
    SQL Queries". arXiv:1912.09019, 2019 (page read; a secondary record lists CODS-COMAD 2021 as the
    venue - not confirmed, the record returned HTTP 429). Partial marks from minimum-cost edits after
    canonicalisation; used at IIT Bombay and IIT Dharwad.
13. Anthony Kleerekoper, Andrew Schofield. "SQL tester: an online SQL assessment tool and its impact".
    ITiCSE 2018, pp. 87-92, DOI 10.1145/3197091.3197124 (Crossref record read; findings from a
    secondary snippet: students averaged about 10 practice tests and over 4 hours).
Not confirmed (host unreachable): Michal Forisek, "Security of Programming Contest Systems" (2006) -
cited by papers 1 and 2; do not cite it directly without opening it.

---------------------------------------------------------------------------------------------------

## 13. What was NOT verified (be honest in the report)

- Nothing in sections 3-6 was executed under Docker or on Linux in this session. The UID drop,
  RLIMIT_AS, RLIMIT_NPROC, the sweep, `ipc: none`, tmpfs option strings and the socket-on-volume
  transport come from documentation. First task for the team: run the attack suite on an amd64 Linux
  host with cgroup v2 (Ubuntu 22.04 or 24.04) and on whatever the organisers name.
- Image-size figures other than the 44.2 MB compressed base image, the Judge0 and go-judge tags and the
  Pyodide / WASI artefacts are estimates.
- Default Yama ptrace_scope per distribution, the default-noexec behaviour of `--tmpfs` in current
  Docker, the SQLite version in the base image, and editor licences were not confirmed from primary
  sources (the session's web-search budget ran out before those checks).
- Judge0's repository is still being pushed to (2026-10-26); a future release could change its
  cgroup/privileged story. Pyodide changed its version scheme in 2026. go-judge releases monthly.

---------------------------------------------------------------------------------------------------

## 14. All sources opened

Docker / Compose
- https://docs.docker.com/engine/security/seccomp/
- https://raw.githubusercontent.com/moby/profiles/main/seccomp/default.json
- https://raw.githubusercontent.com/moby/moby/v27.5.1/profiles/seccomp/default.json
- https://docs.docker.com/reference/cli/docker/container/run/
- https://docs.docker.com/reference/compose-file/services/
- https://docs.docker.com/reference/compose-file/networks/
- https://docs.docker.com/engine/storage/tmpfs/
- https://docs.docker.com/engine/storage/volumes/
- https://docs.docker.com/engine/security/
- https://hub.docker.com/v2/repositories/judge0/judge0/tags
- https://hub.docker.com/v2/repositories/criyle/go-judge/tags
- https://hub.docker.com/v2/repositories/library/python/tags?name=3.13-slim-bookworm
Judges and sandboxes
- https://github.com/judge0/judge0/releases
- https://raw.githubusercontent.com/judge0/judge0/master/docker-compose.yml
- https://raw.githubusercontent.com/judge0/judge0/master/LICENSE
- https://raw.githubusercontent.com/judge0/judge0/master/CHANGELOG.md
- https://api.github.com/repos/judge0/judge0
- https://tantosec.com/blog/judge0/
- https://raw.githubusercontent.com/engineer-man/piston/master/readme.md
- https://raw.githubusercontent.com/engineer-man/piston/master/license
- https://api.github.com/repos/engineer-man/piston
- https://raw.githubusercontent.com/criyle/go-judge/master/README.md
- https://raw.githubusercontent.com/criyle/go-judge/master/LICENSE
- https://docs.goj.ac/design
- https://api.github.com/repos/criyle/go-judge
- https://www.ucw.cz/isolate/isolate.1.html
- https://api.github.com/repos/ioi/isolate/tags
- https://raw.githubusercontent.com/google/nsjail/master/README.md
- https://api.github.com/repos/google/nsjail
- https://raw.githubusercontent.com/containers/bubblewrap/main/README.md
- https://raw.githubusercontent.com/containers/bubblewrap/main/COPYING
- https://gvisor.dev/docs/user_guide/docker/
- https://gvisor.dev/docs/user_guide/install/
- https://api.github.com/repos/google/gvisor
- https://raw.githubusercontent.com/DMOJ/judge-server/master/README.md
- https://api.github.com/repos/DMOJ/judge-server
- https://raw.githubusercontent.com/QingdaoU/OnlineJudgeDeploy/2.0/docker-compose.yml
- https://api.github.com/repos/QingdaoU/Judger
- https://discourse.ubuntu.com/t/understanding-apparmor-user-namespace-restriction/58007
WebAssembly
- https://pyodide.org/en/stable/usage/downloading-and-deploying.html
- https://pyodide.org/en/stable/usage/webworker.html
- https://pyodide.org/en/stable/usage/keyboard-interrupts.html
- https://pyodide.org/en/stable/usage/wasm-constraints.html
- https://pyodide.org/en/stable/usage/type-conversions.html
- https://api.github.com/repos/pyodide/pyodide/releases/latest
- https://raw.githubusercontent.com/pyodide/pyodide/main/LICENSE
- https://raw.githubusercontent.com/python/cpython/main/Platforms/WASI/README.md
- https://api.github.com/repos/brettcannon/cpython-wasi-build/releases
- https://docs.wasmtime.dev/security.html
- https://docs.wasmtime.dev/examples-interrupting-wasm.html
- https://raw.githubusercontent.com/bytecodealliance/wasmtime-py/main/README.md
- https://raw.githubusercontent.com/bytecodealliance/wasmtime-py/main/LICENSE
- https://bellard.org/quickjs/
- https://raw.githubusercontent.com/sql-js/sql.js/master/LICENSE
Linux / Python
- https://man7.org/linux/man-pages/man2/setrlimit.2.html
- https://man7.org/linux/man-pages/man2/kill.2.html
- https://man7.org/linux/man-pages/man7/pid_namespaces.7.html
- https://man7.org/linux/man-pages/man7/capabilities.7.html
- https://man7.org/linux/man-pages/man2/PR_SET_DUMPABLE.2const.html
- https://man7.org/linux/man-pages/man5/proc_pid_oom_score_adj.5.html
- https://docs.kernel.org/admin-guide/LSM/Yama.html
- https://docs.python.org/3/library/subprocess.html
- https://docs.python.org/3/library/resource.html
- https://docs.python.org/3/using/cmdline.html
- https://docs.python.org/3/library/sqlite3.html
- https://docs.python.org/3/license.html
- https://www.python-httpx.org/advanced/transports/
- https://uvicorn.dev/settings/
- https://pypi.org/pypi/landlock/json
- https://pypi.org/pypi/pyseccomp/json
SQLite
- https://www.sqlite.org/security.html
- https://www.sqlite.org/quirks.html
- https://www.sqlite.org/copyright.html
Scoring
- https://image.icpc.global/wf2026/doc/Judging-Notes.pdf
- https://codeforces.com/blog/entry/456
- https://cms.readthedocs.io/en/latest/Score%20types.html
- https://hackerrank-knowledge-base.help.usepylon.com/articles/3245197419
- https://support.hackerrank.com/hc/en-us/articles/6693750503-Execution-Environment
Papers: see section 12.
