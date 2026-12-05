"""Command line: qgen ingest | plan | generate | export | build | status | review."""

import argparse
import contextlib
import json
import os
import sys
from pathlib import Path

from .config import DEFAULT_OUT, TRACKS, WORK
from .ingest import build_packs, load_skills
from .state import State


def selected_keys(args) -> list[tuple[str, str]]:
    keys = []
    for track in args.track or TRACKS:
        for skill in load_skills(track):
            if not args.skill or skill["skill_id"] in args.skill:
                keys.append((track, skill["skill_id"]))
    if args.skill:
        unknown = set(args.skill) - {k[1] for k in keys}
        if unknown:
            raise SystemExit(f"unknown skill(s): {', '.join(sorted(unknown))}")
    return keys[:args.limit] if args.limit else keys


def load_packs(args, keys) -> dict:
    work = args.work
    missing = [k for k in keys if not (work / "packs" / k[0] / f"{k[1]}.json").exists()]
    if missing:
        build_packs(work)
    return {k: json.loads((work / "packs" / k[0] / f"{k[1]}.json").read_text(encoding="utf-8")) for k in keys}


@contextlib.contextmanager
def backends(args, state: State):
    """Yields (llm, sandbox). Opens a Modal app run when either uses Modal."""
    from .backends import LocalSandbox, ModalSandbox, ModalVLLM, OpenAICompatible

    uses_modal = args.llm == "modal" or args.sandbox == "modal"
    if args.llm == "modal":
        os.environ["QGEN_MODAL_GPUS"] = args.gpu  # read when qgen.modal_app defines the GPU worker
    with contextlib.ExitStack() as stack:
        if uses_modal:
            import modal

            from .modal_app import app

            stack.enter_context(modal.enable_output())
            stack.enter_context(app.run())
        if args.llm == "modal":
            llm = ModalVLLM(containers=args.gpus, budget_usd=args.budget_usd, rate=args.gpu_rate,
                            spent=lambda: state.total_spend("modal"),
                            record=lambda gpu, seconds, usd: state.add_spend("modal", gpu, seconds, usd))
        else:
            if not args.base_url:
                raise SystemExit("--llm openai needs --base-url, for example http://gpu-box:8000/v1")
            key = os.environ.get("QGEN_LLM_API_KEY") or "EMPTY"
            llm = OpenAICompatible(args.base_url, args.model, api_key=key, concurrency=args.concurrency,
                                   json_mode=args.json_mode, service_tier=args.service_tier)
        sandbox = ModalSandbox() if args.sandbox == "modal" else LocalSandbox()
        yield llm, sandbox


def cmd_ingest(args):
    (args.work / "passages.sqlite3").unlink(missing_ok=True)  # always re-read the lesson files
    build_packs(args.work)


def run_stages(args, plan=True, generate=True, export=False):
    from .pipeline import Driver, run_plans, run_slots

    keys = selected_keys(args)
    packs = load_packs(args, keys)
    state = State(args.work / "build.sqlite3")
    try:
        with backends(args, state) as (llm, sandbox):
            driver = Driver(llm, sandbox, state)
            if plan:
                run_plans(driver, state, packs)
            if generate and args.retry_failed:
                with state.conn:
                    for track, skill_id in keys:
                        state.conn.execute(
                            """UPDATE slots SET status = 'pending', attempts = 0, replacements = 0, defects = '[]',
                               draft = NULL, result = NULL, flags = '[]'
                               WHERE status = 'failed' AND track = ? AND skill_id = ?""", (track, skill_id))
            if generate:
                run_slots(driver, state, packs, only=set(args.slot or []), human_review=args.human_review)
            print(f"Model tokens this run: {driver.tokens:,}")
        if export:
            from .export import export_all

            export_all(state, built_packs(args, state, keys), args.out)
    finally:
        state.close()


def built_packs(args, state: State, keys) -> dict:
    """The selected skills plus every skill already built, so one run never drops another run's items."""
    built = {tuple(row) for row in state.conn.execute("SELECT DISTINCT track, skill_id FROM slots")}
    return load_packs(args, sorted(set(keys) | built))


def cmd_export(args):
    from .export import export_all

    state = State(args.work / "build.sqlite3")
    try:
        export_all(state, built_packs(args, state, selected_keys(args)), args.out)
    finally:
        state.close()


def cmd_status(args):
    state = State(args.work / "build.sqlite3")
    try:
        plans = state.conn.execute("SELECT status, COUNT(*) FROM plans GROUP BY status").fetchall()
        print("Plans:", {s: n for s, n in plans} or "none")
        rows = state.conn.execute(
            "SELECT track, format, status, COUNT(*) FROM slots GROUP BY track, format, status ORDER BY 1, 2, 3"
        ).fetchall()
        for track, fmt, status, count in rows:
            print(f"  {track:<5} {fmt:<9} {status:<13} {count}")
        print("Slots:", state.counts() or "none")
        calls, out, inp, measured = state.conn.execute(
            "SELECT COUNT(*), COALESCE(SUM(output_tokens), 0), COALESCE(SUM(input_tokens), 0), "
            "SUM(input_tokens > 0) FROM calls").fetchone()
        print(f"Model calls: {calls:,}; output tokens: {out:,}; input tokens: {inp:,} "
              f"(recorded for {measured or 0:,} calls)")
        if args.price_in is not None and args.price_out is not None:
            cost = inp / 1e6 * args.price_in + out / 1e6 * args.price_out
            print(f"Model spend at ${args.price_in}/${args.price_out} per 1M tokens: ${cost:.2f}")
        print(f"Modal GPU spend (estimated): ${state.total_spend('modal'):.2f}")
    finally:
        state.close()


def cmd_reset(args):
    """Forget the plan and items of the selected skills, so the next build plans them again from scratch."""
    if not args.skill:
        raise SystemExit("name the skills to reset with --skill (repeatable)")
    keys = selected_keys(args)
    state = State(args.work / "build.sqlite3")
    try:
        with state.conn:
            for track, skill_id in keys:
                slots = state.conn.execute("DELETE FROM slots WHERE track = ? AND skill_id = ?", (track, skill_id))
                state.conn.execute("DELETE FROM plans WHERE track = ? AND skill_id = ?", (track, skill_id))
                print(f"{track}/{skill_id}: removed the plan and {slots.rowcount} items")
    finally:
        state.close()


def cmd_review(args):
    state = State(args.work / "build.sqlite3")
    try:
        for slot_id in args.ids:
            rows = state.conn.execute("SELECT status FROM slots WHERE id = ?", (slot_id,)).fetchone()
            if not rows:
                print(f"{slot_id}: no such slot", file=sys.stderr)
                continue
            if args.action == "approve":
                state.update_slot(slot_id, status="approved", flags=[])
            elif args.action == "reject":
                state.update_slot(slot_id, status="failed", defects=[f"rejected by reviewer: {args.note or ''}"])
            else:
                state.update_slot(slot_id, status="repairing", attempts=0,
                                  defects=[f"reviewer feedback: {args.note or 'rewrite this item'}"])
            print(f"{slot_id}: {args.action}")
    finally:
        state.close()


def main(argv=None):
    parser = argparse.ArgumentParser(prog="qgen", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    def common(p, model=False):
        p.add_argument("--work", type=Path, default=WORK, help="state, passage index and skill packs")
        p.add_argument("--track", action="append", choices=TRACKS, help="repeatable; default every track")
        p.add_argument("--skill", action="append", help="graph skill id; repeatable")
        p.add_argument("--limit", type=int, default=0, help="only the first N selected skills")
        if model:
            p.add_argument("--llm", choices=["modal", "openai"], default="modal",
                           help="modal: vLLM on Modal (default); openai: an OpenAI-compatible vLLM server")
            p.add_argument("--gpu", default="A100-40GB,A100-80GB,H100",
                           help="for --llm modal: GPU types in order of preference; Modal takes the first available")
            p.add_argument("--gpus", type=int, default=1, help="for --llm modal: vLLM containers to run in parallel")
            p.add_argument("--budget-usd", type=float, default=30.0,
                           help="for --llm modal: stop before total GPU spend (across runs) passes this; 0 = no limit")
            p.add_argument("--gpu-rate", type=float,
                           help="for --llm modal: USD per GPU-hour, if Modal's prices differ from the built-in ones")
            p.add_argument("--base-url", help="for --llm openai: the API base URL, e.g. http://localhost:8000/v1")
            p.add_argument("--model", default="openai/gpt-oss-20b", help="for --llm openai: the model name")
            p.add_argument("--slot", action="append", help="only these slot ids (repeatable), for small tests")
            p.add_argument("--retry-failed", action="store_true",
                           help="give failed slots a fresh start (new drafts and redesigns) in this run")
            p.add_argument("--human-review", action="store_true",
                           help="hold flagged items for a person instead of approving them after the automatic review")
            p.add_argument("--json-mode", choices=["schema", "prompt"], default="schema",
                           help="for --llm openai: schema sends response_format; prompt only puts the schema in "
                                "the instructions (use for Bedrock)")
            p.add_argument("--service-tier", choices=["flex", "default", "priority"],
                           help="for --llm openai on Bedrock: flex is discounted and lower priority; omit for the "
                                "provider's default")
            p.add_argument("--concurrency", type=int, default=32,
                           help="for --llm openai: requests in flight at once")
            p.add_argument("--sandbox", choices=["modal", "local"], default="modal",
                           help="where generated code runs; local is for development only")

    p = sub.add_parser("ingest", help="build the passage index and skill packs")
    p.add_argument("--work", type=Path, default=WORK)
    p.set_defaults(func=cmd_ingest)
    p = sub.add_parser("plan", help="plan 16 slots per skill")
    common(p, model=True)
    p.set_defaults(func=lambda a: run_stages(a, plan=True, generate=False))
    p = sub.add_parser("generate", help="draft, verify and repair planned slots")
    common(p, model=True)
    p.set_defaults(func=lambda a: run_stages(a, plan=False, generate=True))
    p = sub.add_parser("build", help="plan, generate and export")
    common(p, model=True)
    p.add_argument("--out", type=Path, default=DEFAULT_OUT)
    p.set_defaults(func=lambda a: run_stages(a, plan=True, generate=True, export=True))
    p = sub.add_parser("export", help="write the bank, JSON and reports")
    common(p)
    p.add_argument("--out", type=Path, default=DEFAULT_OUT)
    p.set_defaults(func=cmd_export)
    p = sub.add_parser("status", help="counts by track, format and status")
    p.add_argument("--work", type=Path, default=WORK)
    p.add_argument("--price-in", type=float, help="USD per 1M input tokens, to show the model bill")
    p.add_argument("--price-out", type=float, help="USD per 1M output tokens, to show the model bill")
    p.set_defaults(func=cmd_status)
    p = sub.add_parser("reset", help="forget a skill's plan and items so the next build redoes it")
    common(p)
    p.set_defaults(func=cmd_reset)
    p = sub.add_parser("review", help="approve, reject or redo items")
    p.add_argument("action", choices=["approve", "reject", "redo"])
    p.add_argument("ids", nargs="+")
    p.add_argument("--note", help="reason or feedback for the next draft")
    p.add_argument("--work", type=Path, default=WORK)
    p.set_defaults(func=cmd_review)

    args = parser.parse_args(argv)
    from .backends import LLMServiceError

    try:
        args.func(args)
    except LLMServiceError as exc:
        print(f"qgen: the model service failed, so the build stopped: {exc}", file=sys.stderr)
        print("Finished work is saved; rerun the same command after fixing it.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
