"""Model backends (gpt-oss-20b on vLLM) and sandboxes for generated code."""

import hashlib
import json
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .runner import run_job


class LLMServiceError(RuntimeError):
    """The model service failed in a way that affects every call (auth, bad request, unreachable)."""


RETRIES = 8
FAILURES_BEFORE_STOP = 25  # consecutive rejected requests that mean the setup is wrong, not one request


def retry_delay(exc, attempt: int) -> float:
    """Seconds to wait: the server's Retry-After if given, else exponential backoff, capped at 2 minutes."""
    header = exc.headers.get("Retry-After") if getattr(exc, "headers", None) else None
    try:
        return min(120.0, max(1.0, float(header)))
    except (TypeError, ValueError):
        return min(120.0, 2 ** attempt * 5)


@dataclass
class LLMRequest:
    tag: str
    developer: str
    user: str
    schema: dict
    reasoning: str = "medium"
    temperature: float = 0.3
    max_reasoning_tokens: int = 4096
    max_output_tokens: int = 4096
    nonce: str = ""

    def key(self, model_tag: str) -> str:
        return hashlib.sha256(json.dumps([model_tag, asdict(self)], sort_keys=True).encode()).hexdigest()

    def payload(self) -> dict:
        data = asdict(self)
        data["seed"] = int(hashlib.sha256((self.nonce or "0").encode()).hexdigest()[:8], 16) if self.nonce else None
        return data


class BudgetExceeded(LLMServiceError):
    """The next batch would take the build past its spending limit."""


class ModalVLLM:
    """gpt-oss-20b in vLLM on Modal GPUs, with a spending limit. Needs an open `app.run()` context.

    Batches go out one wave at a time (one batch per container). Before each wave the estimated cost is checked
    against the budget, so the build stops before it overspends instead of after.
    """

    STARTUP_GUESS_SECONDS = 6 * 60  # boot + load before the first measurement, plus scale-down

    def __init__(self, containers: int = 1, chunk: int = 128, budget_usd: float = 0.0, rate: float | None = None,
                 spent=lambda: 0.0, record=lambda gpu, seconds, usd: None, log=print):
        from .modal_app import CACHE_DIR, GPU_RATES, GPUS, MODEL, REVISION, Writer, weights

        self.tag = f"vllm-modal:{MODEL}@{REVISION}"
        self.model_name = f"{MODEL}@{REVISION}"
        self.chunk, self.containers = chunk, containers
        self.batch_size = chunk * containers  # the driver sends one wave per call, so nothing is lost on a stop
        self.budget, self.rate, self.spent, self.record, self.log = budget_usd, rate, spent, record, log
        self.first_rate = rate or GPU_RATES.get(GPUS[0], GPU_RATES["H100"])
        self.seconds_per_chunk = None
        self.started = set()
        self.writer = Writer.with_options(max_containers=containers, volumes={CACHE_DIR: weights})()

    def _check_budget(self, chunks: int):
        if not self.budget:
            return
        spent = self.spent()
        per_chunk = self.seconds_per_chunk or 0
        startup = 0 if self.started else self.STARTUP_GUESS_SECONDS * min(chunks, self.containers)
        estimate = (startup + per_chunk * chunks) * self.first_rate / 3600
        if spent + estimate > self.budget:
            raise BudgetExceeded(f"spent ${spent:.2f} of the ${self.budget:.2f} budget; the next batch would cost "
                                 f"about ${estimate:.2f}. Raise --budget-usd to continue.")

    def __call__(self, requests: list[LLMRequest]) -> list[dict]:
        from .modal_app import gpu_rate

        payloads = [r.payload() for r in requests]
        chunks = [payloads[i:i + self.chunk] for i in range(0, len(payloads), self.chunk)]
        replies = []
        for start in range(0, len(chunks), self.containers):
            wave = chunks[start:start + self.containers]
            self._check_budget(len(wave))
            calls = [self.writer.generate.spawn(chunk) for chunk in wave]
            for call in calls:
                out = call.get()
                seconds = out["seconds"] + out["startup_seconds"]
                rate = self.rate or gpu_rate(out["gpu"])
                if out["startup_seconds"]:
                    self.started.add(out["gpu"])
                    self.first_rate = rate
                self.seconds_per_chunk = out["seconds"] if self.seconds_per_chunk is None else \
                    max(self.seconds_per_chunk, out["seconds"])
                self.record(out["gpu"], seconds, seconds * rate / 3600)
                replies += out["replies"]
            if self.budget:
                self.log(f"    GPU spend so far: ${self.spent():.2f} of ${self.budget:.2f}")
        return replies


REASONING_TAGS = re.compile(r"<(reasoning|think|thinking)>.*?</\\1>", re.DOTALL | re.IGNORECASE)


def extract_json(text: str) -> str:
    """Return the JSON object in a reply. Some hosts (e.g. Bedrock) prepend reasoning or stray text."""
    text = REASONING_TAGS.sub("", text or "").strip()
    decoder = json.JSONDecoder()
    for start in [i for i, char in enumerate(text) if char == "{"]:
        try:
            value, end = decoder.raw_decode(text, start)
        except ValueError:
            continue
        if isinstance(value, dict) and not text[end:].strip().strip("`").strip():
            return text[start:end]
    return text


class OpenAICompatible:
    """Any OpenAI-compatible server, such as `vllm serve openai/gpt-oss-20b` on your own GPU."""

    def __init__(self, base_url: str, model: str = "openai/gpt-oss-20b", api_key: str = "EMPTY", concurrency: int = 32,
                 json_mode: str = "schema", service_tier: str | None = None):
        self.url = base_url.rstrip("/") + "/chat/completions"
        self.model, self.key, self.concurrency = model, api_key, concurrency
        # "schema" sends response_format=json_schema. "prompt" relies on the schema in the instructions:
        # some hosts (Bedrock) loop when they enforce the schema on gpt-oss.
        self.json_mode = json_mode
        # Bedrock service tier ("flex" is discounted, lower priority). It doesn't change the model's answers, so it
        # is not part of the cache key.
        self.service_tier = service_tier
        self.lock = threading.Lock()
        self.failures_in_a_row = 0
        self.tag = f"openai:{base_url}:{model}" + ("" if json_mode == "schema" else f":{json_mode}")
        self.model_name = model

    def _request_error(self, message: str) -> dict:
        with self.lock:
            self.failures_in_a_row += 1
            if self.failures_in_a_row >= FAILURES_BEFORE_STOP:
                raise LLMServiceError(f"{self.failures_in_a_row} requests in a row were rejected; last: {message}")
        # finish_reason "error…" is never cached, so a rerun retries this request.
        return {"text": "", "finish_reason": f"error: {message}", "reasoning_tokens": 0, "output_tokens": 0}

    def _one(self, request: LLMRequest) -> dict:
        body = {
            "model": self.model,
            "messages": [{"role": "system", "content": request.developer},
                         {"role": "user", "content": request.user}],
            "temperature": request.temperature,
            "reasoning_effort": request.reasoning,
            "max_tokens": request.max_reasoning_tokens + request.max_output_tokens,
        }
        if self.service_tier:
            body["service_tier"] = self.service_tier
        if self.json_mode == "schema":
            body["response_format"] = {"type": "json_schema",
                                       "json_schema": {"name": "reply", "schema": request.schema, "strict": True}}
        seed = request.payload()["seed"]
        if seed is not None:
            body["seed"] = seed
        payload = json.dumps(body).encode()
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {self.key}"}
        for attempt in range(RETRIES):
            try:
                with urlopen(Request(self.url, payload, headers), timeout=900) as response:
                    data = json.load(response)
                break
            except HTTPError as exc:
                detail = exc.read().decode(errors="replace")[:500]
                if exc.code in (408, 409, 429) or exc.code >= 500:  # throttled or temporary: wait and retry
                    if attempt + 1 < RETRIES:
                        time.sleep(retry_delay(exc, attempt))
                        continue
                    raise LLMServiceError(f"{self.url} kept answering HTTP {exc.code} after {RETRIES} tries: "
                                          f"{detail}") from exc
                if exc.code in (401, 403):  # the key or account is wrong: every call would fail
                    raise LLMServiceError(f"{self.url} answered HTTP {exc.code}: {detail}") from exc
                # Any other 4xx is about this one request (too long, rejected content, …): report it as a
                # failed reply so the slot is repaired, unless every request is failing the same way.
                return self._request_error(f"HTTP {exc.code}: {detail}")
            except (URLError, TimeoutError, ConnectionError) as exc:
                if attempt + 1 < RETRIES:
                    time.sleep(min(120, 2 ** attempt * 5))
                    continue
                raise LLMServiceError(f"cannot reach {self.url}: {exc}") from exc
        with self.lock:
            self.failures_in_a_row = 0
        choice = data["choices"][0]
        message = choice["message"]
        usage = data.get("usage") or {}
        details = usage.get("completion_tokens_details") or {}
        return {"text": extract_json(message.get("content") or ""), "finish_reason": choice.get("finish_reason"),
                "reasoning_tokens": details.get("reasoning_tokens", 0),
                "output_tokens": usage.get("completion_tokens", 0),
                "input_tokens": usage.get("prompt_tokens", 0)}

    def __call__(self, requests: list[LLMRequest]) -> list[dict]:
        with ThreadPoolExecutor(self.concurrency) as pool:
            return list(pool.map(self._one, requests))


class LocalSandbox:
    """Runs generated code on this machine. Only for development and tests."""

    def __init__(self, workers: int | None = None):
        self.workers = workers or max(2, (os.cpu_count() or 4) - 1)
        print("warning: running generated code locally, without network isolation", file=sys.stderr)

    def __call__(self, jobs: list[dict]) -> list[dict]:
        with ThreadPoolExecutor(self.workers) as pool:
            return list(pool.map(run_job, jobs))


class ModalSandbox:
    """Runs generated code in Modal containers with networking blocked."""

    def __init__(self, chunk: int = 25):
        from .modal_app import run_jobs

        self.run_jobs, self.chunk = run_jobs, chunk

    def __call__(self, jobs: list[dict]) -> list[dict]:
        chunks = [jobs[i:i + self.chunk] for i in range(0, len(jobs), self.chunk)]
        return [result for chunk in self.run_jobs.map(chunks) for result in chunk]
