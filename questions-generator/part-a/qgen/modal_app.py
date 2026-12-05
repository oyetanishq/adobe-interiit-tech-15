"""Modal workers: gpt-oss-20b on vLLM, and a network-blocked CPU sandbox for generated code.

Only `modal` and the standard library are imported at module level, because Modal imports this file inside both
containers.
"""

import os

import modal

MODEL = "openai/gpt-oss-20b"
REVISION = "d666cf3b67006cf8227666739edf25164aaffdeb"
VLLM_VERSION = "0.18.1"
CACHE_DIR = "/model-cache"

# Modal tries these GPUs in order and takes the first it can allocate. All three run gpt-oss's MXFP4 weights in
# vLLM. The A10 is left out: 24 GB leaves too little room for 32k-token contexts and batching.
DEFAULT_GPUS = ("A100-40GB", "A100-80GB", "H100")
GPUS = [g.strip() for g in os.environ.get("QGEN_MODAL_GPUS", ",".join(DEFAULT_GPUS)).split(",") if g.strip()]

# Approximate Modal on-demand prices in USD per GPU-hour, used only for the build budget. Check
# https://modal.com/pricing and pass --gpu-rate to override.
GPU_RATES = {"H200": 4.54, "H100": 3.95, "A100-80GB": 2.50, "A100-40GB": 2.10, "L40S": 1.95, "A10": 1.10,
             "L4": 0.80, "T4": 0.59}
# Seconds a container stays up after its last call (billed); counted once per container start.
SCALEDOWN_SECONDS = 120

app = modal.App("qgen-question-bank")
weights = modal.Volume.from_name("qgen-model-cache", create_if_missing=True)

llm_image = (
    modal.Image.from_registry("nvidia/cuda:12.8.1-devel-ubuntu22.04", add_python="3.12")
    .entrypoint([])
    .uv_pip_install(f"vllm=={VLLM_VERSION}")
    .env({"HF_HOME": CACHE_DIR, "VLLM_LOGGING_LEVEL": "WARNING"})
    .add_local_python_source("qgen")
)

sandbox_image = (
    modal.Image.debian_slim(python_version="3.12")
    .uv_pip_install("numpy>=2,<3", "pandas>=2.2,<3", "duckdb>=1.1,<2", "matplotlib>=3.9,<4")
    .add_local_python_source("qgen")
)

EFFORT = {"low": "LOW", "medium": "MEDIUM", "high": "HIGH"}


def gpu_rate(device_name: str) -> float:
    """Price per hour for a CUDA device name such as 'NVIDIA A100-SXM4-40GB'. Unknown cards use the H100 price."""
    name = device_name.upper()
    if "A100" in name:
        return GPU_RATES["A100-80GB"] if "80" in name else GPU_RATES["A100-40GB"]
    for key in ("H200", "H100", "L40S", "A10", "L4", "T4"):
        if key in name:
            return GPU_RATES[key]
    return GPU_RATES["H100"]


@app.cls(image=llm_image, gpu=GPUS if len(GPUS) > 1 else GPUS[0], volumes={CACHE_DIR: weights},
         max_containers=1, scaledown_window=SCALEDOWN_SECONDS, timeout=3600)
class Writer:
    @modal.enter()
    def load(self):
        from time import perf_counter

        import torch
        from openai_harmony import HarmonyEncodingName, load_harmony_encoding
        from vllm import LLM

        started = perf_counter()
        properties = torch.cuda.get_device_properties(0)
        self.gpu = properties.name
        memory_gb = properties.total_memory / 1024 ** 3
        # About 13 GB of weights. 40 GB and up fits 32k contexts with room for batching; smaller cards get 16k.
        self.max_model_len = 32768 if memory_gb >= 38 else 16384
        self.encoding = load_harmony_encoding(HarmonyEncodingName.HARMONY_GPT_OSS)
        self.engine = LLM(model=MODEL, revision=REVISION, max_model_len=self.max_model_len,
                          gpu_memory_utilization=0.92, enable_prefix_caching=True)
        weights.commit()
        special = lambda text: self.encoding.encode(text, allowed_special="all")  # noqa: E731
        self.analysis_header = special("<|channel|>analysis<|message|>")
        self.final_header = special("<|end|><|start|>assistant<|channel|>final<|message|>")
        self.end = special("<|end|>")
        self.stops = self.encoding.stop_tokens_for_assistant_actions()
        self.load_seconds = perf_counter() - started
        self.reported_load = False
        print(f"gpt-oss-20b ready on {self.gpu} ({memory_gb:.0f} GB, context {self.max_model_len}) "
              f"after {self.load_seconds:.0f}s", flush=True)

    def _prefix(self, request):
        from openai_harmony import (Conversation, DeveloperContent, Message, ReasoningEffort, Role,
                                    SystemContent)

        system = SystemContent.new().with_reasoning_effort(getattr(ReasoningEffort, EFFORT[request["reasoning"]]))
        developer = DeveloperContent.new().with_instructions(request["developer"])
        conversation = Conversation.from_messages([
            Message.from_role_and_content(Role.SYSTEM, system),
            Message.from_role_and_content(Role.DEVELOPER, developer),
            Message.from_role_and_content(Role.USER, request["user"]),
        ])
        return self.encoding.render_conversation_for_completion(conversation, Role.ASSISTANT)

    def _room(self, prompt_tokens: int, wanted: int) -> int:
        """Never ask for more tokens than the context has left."""
        return max(16, min(wanted, self.max_model_len - prompt_tokens - 8))

    @modal.method()
    def generate(self, batch: list[dict]) -> dict:
        """Two passes per request: free reasoning in the analysis channel, then JSON in the final channel.

        Only the second pass is constrained by the JSON schema, so the grammar never restricts reasoning.
        Returns the replies plus the GPU name and seconds used, for the build budget.
        """
        from time import perf_counter

        from vllm import SamplingParams

        try:
            from vllm.sampling_params import StructuredOutputsParams

            constrain = lambda schema: {"structured_outputs": StructuredOutputsParams(json=schema)}  # noqa: E731
        except ImportError:  # older vLLM
            from vllm.sampling_params import GuidedDecodingParams

            constrain = lambda schema: {"guided_decoding": GuidedDecodingParams(json=schema)}  # noqa: E731

        started = perf_counter()
        prefixes = [self._prefix(r) + self.analysis_header for r in batch]
        thinking = self.engine.generate(
            [{"prompt_token_ids": p} for p in prefixes],
            sampling_params=[
                SamplingParams(temperature=r["temperature"], max_tokens=self._room(len(p), r["max_reasoning_tokens"]),
                               stop_token_ids=[*self.end, *self.stops], seed=r.get("seed"))
                for r, p in zip(batch, prefixes)
            ],
            use_tqdm=False,
        )
        finals = []
        for prefix, result in zip(prefixes, thinking):
            tokens = list(result.outputs[0].token_ids)
            while tokens and tokens[-1] in (*self.end, *self.stops):
                tokens.pop()
            # Keep room for the answer: drop the end of very long reasoning rather than overflow the context.
            tokens = tokens[:max(0, self.max_model_len - len(prefix) - len(self.final_header) - 1024)]
            finals.append(prefix + tokens + self.final_header)
        answers = self.engine.generate(
            [{"prompt_token_ids": p} for p in finals],
            sampling_params=[
                SamplingParams(temperature=r["temperature"], max_tokens=self._room(len(p), r["max_output_tokens"]),
                               stop_token_ids=self.stops, seed=r.get("seed"), **constrain(r["schema"]))
                for r, p in zip(batch, finals)
            ],
            use_tqdm=False,
        )
        replies = []
        for think, answer in zip(thinking, answers):
            out = answer.outputs[0]
            replies.append({
                "text": out.text,
                "finish_reason": out.finish_reason,
                "reasoning_tokens": len(think.outputs[0].token_ids),
                "output_tokens": len(out.token_ids),
            })
        elapsed = perf_counter() - started
        tokens = sum(r["reasoning_tokens"] + r["output_tokens"] for r in replies)
        print(f"batch of {len(batch)} on {self.gpu}: {tokens} tokens in {elapsed:.0f}s "
              f"({tokens / elapsed:.0f} tok/s)", flush=True)
        startup = 0.0 if self.reported_load else self.load_seconds + SCALEDOWN_SECONDS
        self.reported_load = True
        return {"replies": replies, "gpu": self.gpu, "seconds": elapsed, "startup_seconds": startup}


@app.function(image=sandbox_image, block_network=True, cpu=2.0, memory=4096, timeout=1800, max_containers=20)
def run_jobs(jobs: list[dict]) -> list[dict]:
    from qgen.runner import run_job

    return [run_job(job) for job in jobs]
