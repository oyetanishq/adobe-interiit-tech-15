# C++ executor: pinned GCC 14 + the stdlib executor loop and C++ harness. Build context: apps/executor.
# Student programs are compiled and run as the "sandbox" user; the container has no network
# (docker-compose.yml: network_mode: none) and its /tmp must allow exec (compiled binaries).
FROM ubuntu:24.04
# Install, then drop (in the same layer, so the space is actually reclaimed) what compiling and
# running a single C++ file never uses: the C and LTO compilers, sanitizer runtimes, static
# libstdc++/libgomp archives, gprofng, docs, and Python's test/IDLE/ensurepip packages.
RUN apt-get update \
	&& apt-get install -y --no-install-recommends g++-14 libc6-dev python3 \
	&& rm -rf /var/lib/apt/lists/* \
	&& G=$(ls -d /usr/libexec/gcc/*/14) && L=$(ls -d /usr/lib/gcc/*/14) && A=$(dirname "$L" | xargs dirname | xargs basename) \
	&& rm -f "$G/cc1" "$G/lto1" "$G/g++-mapper-server" \
	&& rm -f "$L"/*san* "$L"/libstdc++.a "$L"/libstdc++exp.a "$L"/libstdc++fs.a "$L"/libsupc++.a "$L"/libgomp.a "$L"/libitm.a "$L"/libbacktrace.a "$L"/libgcov.a \
	&& rm -f /usr/lib/*-linux-gnu/lib*san.so* /usr/lib/*-linux-gnu/lib*san_* \
	&& rm -rf /usr/lib/*-linux-gnu/gprofng /usr/bin/*gprofng* /usr/share/doc /usr/share/man /usr/share/info /usr/share/lintian \
	&& rm -rf /usr/lib/python3.12/test /usr/lib/python3.12/idlelib /usr/lib/python3.12/ensurepip /usr/lib/python3.12/pydoc_data /usr/lib/python3.12/lib2to3 \
	&& printf '#include <bits/stdc++.h>\nint main(){std::vector<int> v{3,1,2}; std::sort(v.begin(), v.end()); std::printf("%%d\\n", v[0]);}\n' > /tmp/t.cpp \
	&& g++-14 -std=c++20 -O2 -Wall -o /tmp/t /tmp/t.cpp && test "$(/tmp/t)" = 1 && rm -f /tmp/t /tmp/t.cpp

COPY executor.py sandbox.py /app/executor/
COPY engines/cpp/ /app/executor/engines/cpp/
RUN useradd -r -u 10002 -M -s /usr/sbin/nologin sandbox \
	&& mkdir -p /jobs && chown 10001:10001 /jobs && chmod 0700 /jobs

ENV EXECUTOR_ENGINE=cpp \
	JOBS_DIR=/jobs \
	CXX=g++-14 \
	ENGINE_CMD="python3 /app/executor/engines/cpp/run.py" \
	ENGINE_ENV_PASSTHROUGH=CXX \
	SANDBOX_USER=sandbox \
	PYTHONDONTWRITEBYTECODE=1

# Smoke test: compile the CPP-01 reference solution and run it on a sample case.
RUN --mount=type=bind,source=smoke/cpp,target=/smoke \
	ENGINE_PARAMS="$(python3 -c "import json; print(json.dumps({'tests':[{'id':'s','group':'sample','input':open('/smoke/sample.in').read()}]}))")" \
	python3 /app/executor/executor.py run /smoke/solution.cpp /tmp/smoke \
	&& python3 -c "import json; m = json.load(open('/tmp/smoke/model.json')); assert m['compiled'] and m['tests'][0]['status'] == 'ok', m" \
	&& rm -rf /tmp/smoke /tmp/grader-work

CMD ["python3", "/app/executor/executor.py"]
