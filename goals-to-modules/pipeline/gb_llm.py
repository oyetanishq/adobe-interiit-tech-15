"""LLM access for the proposal stages. Rule of the whole pipeline: THE LLM PROPOSES, CODE VALIDATES, A HUMAN ACCEPTS.

Modes (domain.toml [llm]):
  provider = "litellm"      model = "<any litellm model string>"   (needs `pip install litellm` and the provider's API key env var)
  provider = "prompt_pack"  (default) every prompt is written to work/prompts/<key>.txt; paste it into any chat model, save the reply to
                            work/responses/<key>.txt and re-run the same command - it picks the replies up.
Nothing here ever writes to skills.csv / edges.csv / unit_skill.csv: proposals go to *_proposed.csv files for review.
"""
import json, re, time
import os
from pathlib import Path


class LLM:
    def __init__(self, cfg, work):
        c = cfg.get("llm", {})
        self.provider = c.get("provider", "prompt_pack")
        self.model = c.get("model", "")
        self.api_key_env = c.get("api_key_env", "")
        self.check_api_key_env = c.get("check_api_key_env", self.api_key_env)
        self.temperature = c.get("temperature", 0)
        self.check_model = c.get("check_model", "")      # optional: a model from a DIFFERENT family answers the questions (used by `questions`)
        self.pause = c.get("pause_seconds", 0)           # free tiers: wait between calls so tokens-per-minute is not exceeded
        self.max_tokens = c.get("max_tokens", 4096)
        self.retries = c.get("retries", 6)
        self.extra = c.get("extra_body", {})              # e.g. { reasoning_effort = "none" } switches off hidden thinking on GLM / Qwen endpoints
        self.check_extra = c.get("check_extra_body", self.extra)   # settings for the checker model (default: same as the writer)
        self.api_base = c.get("api_base", "")             # OpenAI-style endpoint URL (ends with /v1); else the OPENAI_API_BASE env var is used
        self.check_api_base = c.get("check_api_base", "") # the checker model may live on a different endpoint
        self.work = Path(work)
        (self.work / "prompts").mkdir(parents=True, exist_ok=True)
        (self.work / "responses").mkdir(parents=True, exist_ok=True)
        self.pending = []
        if self.provider == "litellm":
            try:
                import litellm  # noqa
            except ImportError:
                print("litellm not installed -> falling back to prompt_pack mode"); self.provider = "prompt_pack"

    def discard(self, key):
        """remove a saved reply that turned out to be unusable, so the next run asks again"""
        rf = self.work / "responses" / f"{key}.txt"
        if rf.exists(): rf.unlink()

    def ask(self, key, system, user, model=None):
        pf, rf = self.work / "prompts" / f"{key}.txt", self.work / "responses" / f"{key}.txt"
        text = f"[SYSTEM]\n{system}\n\n[USER]\n{user}\n"
        if rf.exists() and pf.exists() and pf.read_text(encoding="utf8") != text:      # the question changed since this reply was saved: never reuse it
            (self.work / "responses" / "_stale").mkdir(parents=True, exist_ok=True); rf.replace(self.work / "responses" / "_stale" / rf.name)
            print(f"  {key}: prompt changed since the saved reply was written -> old reply moved to responses/_stale/ and will be asked again")
        pf.write_text(text, encoding="utf8")
        if rf.exists() and rf.read_text(encoding="utf8").strip():
            return rf.read_text(encoding="utf8")
        if rf.exists(): rf.unlink()                     # an empty saved reply is not a reply: ask again
        if self.provider != "litellm":
            self.pending.append(key); return None
        import litellm
        key_env = self.check_api_key_env if model else self.api_key_env
        api_key = None
        if key_env:
            api_key = os.environ.get(key_env, "").strip()
            if not api_key:
                raise SystemExit(f"Set {key_env} in this terminal before calling {model or self.model}.")
        for attempt in range(self.retries):
            try:
                kw = dict(model=model or self.model, temperature=self.temperature, max_tokens=self.max_tokens,
                          messages=[{"role": "system", "content": system}, {"role": "user", "content": user}])
                ex = self.check_extra if model else self.extra
                if ex: kw["extra_body"] = ex
                base = self.check_api_base if (model and self.check_api_base) else self.api_base
                if base: kw["api_base"] = base
                if api_key is not None:
                    kw["api_key"] = api_key
                r = litellm.completion(**kw)
                break
            except Exception as e:                      # 429 / rate limit / transient: back off and retry; anything else is a real error
                msg = str(e).lower()
                if attempt == self.retries - 1 or not any(k in msg for k in ("429", "rate limit", "rate_limit", "timeout", "temporarily", "overloaded")): raise
                wait = 20 * (attempt + 1); print(f"  {key}: rate limited, waiting {wait}s (try {attempt + 2}/{self.retries})"); time.sleep(wait)
        txt = r.choices[0].message.content or ""
        fin = getattr(r.choices[0], "finish_reason", "")
        if not txt.strip() or fin == "length":      # empty (the model spent its budget thinking) or cut off at max_tokens: never cache, say why
            print(f"  {key}: WARNING reply is {'empty' if not txt.strip() else 'cut off'} (finish_reason={fin!r}, {len(txt)} chars). Raise max_tokens or lower per_prompt; not saved.")
            if self.pause: time.sleep(self.pause)
            return txt
        if self.pause: time.sleep(self.pause)
        rf.write_text(txt, encoding="utf8")          # cached: re-runs cost nothing and are reproducible
        return txt

    def report(self):
        if self.pending:
            print(f"\n{len(self.pending)} prompt(s) waiting in {self.work/'prompts'} (no LLM configured).\n"
                  f"Run each through a model, save the reply as {self.work/'responses'}/<same name>.txt, then re-run this command.")


def parse_json(txt):
    """Pull the first JSON array/object out of a model reply (handles ``` fences and chatter)."""
    if not txt: return None
    t = re.sub(r"```(?:json)?", "", txt)
    for o, c in (("[", "]"), ("{", "}")):
        i, j = t.find(o), t.rfind(c)
        if i != -1 and j > i:
            try: return json.loads(t[i:j + 1])
            except json.JSONDecodeError: pass
    return None
