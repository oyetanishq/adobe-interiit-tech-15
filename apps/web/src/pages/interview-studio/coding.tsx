/**
 * A coding problem inside the interview room (room.tsx): the editor, "Run samples" and "Submit", and what the grader
 * found, in the room's dark look. Used by the DSA round and by the code tasks of JD and opportunity interviews; SQL and
 * notebook tasks still open in a tab.
 *
 * Submitting is the practice page's own: each submit is an attempt on the question, graded by its hidden tests, and
 * the interview counts the best one sent while the problem was open (run.check_task). A timed problem's time is
 * enforced here as on the server: when it runs out the editor locks, what was written since the last submit is
 * submitted, and the problem is closed with whatever scored best (or 0, with nothing sent).
 *
 * "Hint" asks Russell for a hint (room.tsx `askHint`, which sends the code as it stands); the button shows what the
 * next one costs. The room reads the code through `handle`, for a hint asked for out loud.
 *
 * Drafts are kept in this browser per interview, problem and language (`lb_iv:<session>:<problem>:<language>`), so a
 * reload keeps the code but a draft from the practice page never appears in an interview.
 */
import { lazy, type RefObject, Suspense, useCallback, useEffect, useRef, useState } from "react";
import { Lightbulb, Play, RotateCcw, Send } from "lucide-react";
import { LANGUAGE_LABEL, LANGUAGE_PREF, STAGE, startLanguage, store, TEMPLATES } from "@/lib/code-drafts";
import type { Current, InterviewView } from "@/lib/interview";
import { type AttemptView, type Language, learnApi } from "@/lib/learn";

const CodeEditor = lazy(() => import("@/components/code-editor"));

/** What the room reads from the pad: the code and its language as they stand */
export interface PadHandle {
	code(): string;
	language(): Language;
}

/** The hint button's state, from the room */
export interface HintState {
	used: number;
	costs: number[];
	busy: boolean;
	/** false without the model: no hints in this session */
	available: boolean;
	onHint(): void;
}

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));
const draftKey = (sid: number, qid: string, lang: Language) => `lb_iv:${sid}:${qid}:${lang}`;
const isTemplate = (code: string, lang: Language) => code.trim() === TEMPLATES[lang].trim();

const VERDICT: Record<string, string> = {
	accepted: "passed",
	wrong_answer: "wrong answer",
	time_limit_exceeded: "too slow",
	memory_limit_exceeded: "out of memory",
	runtime_error: "crashed",
	output_limit_exceeded: "too much output",
	not_run: "not run",
};
const verdict = (v: string) => VERDICT[v] ?? v.replaceAll("_", " ");

type Tests = NonNullable<NonNullable<NonNullable<AttemptView["result"]>["visual"]>["tests"]>;

/** How a graded submit went, in one line: "8 of 10 hidden tests · 80%" */
function submitSummary(a: AttemptView): string {
	const tests = a.result?.visual?.tests ?? [];
	const hidden = tests.filter((t) => !t.visible);
	const pct = a.result?.report?.percentage;
	const passed = hidden.filter((t) => t.verdict === "accepted").length;
	const parts = [hidden.length ? `${passed} of ${hidden.length} hidden tests` : null, pct !== undefined ? `${Math.round(pct)}%` : null];
	return parts.filter(Boolean).join(" · ") || "graded";
}

export function CodingPad({
	sid,
	cur,
	deadline,
	disabled,
	onDone,
	onFinal,
	onSkip,
	handle,
	hint,
}: {
	sid: number;
	cur: Current;
	handle: RefObject<PadHandle | null>;
	hint: HintState;
	/** a timed problem: when its time runs out (ms since the epoch) */
	deadline: number | null;
	disabled: boolean;
	/** "I'm done with this problem": has a submission been graded? (the room moves on when one has) */
	onDone: () => Promise<InterviewView | undefined>;
	/** the time is up: close the problem with what was submitted */
	onFinal: () => Promise<InterviewView | undefined>;
	onSkip: () => void;
}) {
	const qid = cur.shown.question_id ?? "";
	const languages = (cur.shown.languages ?? []).filter((l): l is Language => l === "cpp" || l === "python");
	const [language, setLanguage] = useState<Language>(() => startLanguage(languages.length ? languages : ["cpp", "python"]));
	const [code, setCodeState] = useState(() => store.get(draftKey(sid, qid, language)) ?? TEMPLATES[language]);
	const [docKey, setDocKey] = useState(0);
	const [attempt, setAttempt] = useState<AttemptView | null>(null); // the run or submit shown
	const [best, setBest] = useState<AttemptView | null>(null); // the best graded submit this time
	const [submits, setSubmits] = useState(0);
	const [error, setError] = useState<string | null>(null);
	const [note, setNote] = useState<string | null>(null);
	const [timeUp, setTimeUp] = useState(false);
	const [closing, setClosing] = useState(false);

	const codeRef = useRef(code);
	const langRef = useRef(language);
	const lastSent = useRef<string | null>(null); // the code of the last submit
	const inflight = useRef<Promise<AttemptView | null> | null>(null);
	const alive = useRef(true);
	useEffect(() => {
		alive.current = true;
		return () => {
			alive.current = false;
		};
	}, []);

	useEffect(() => {
		handle.current = { code: () => codeRef.current, language: () => langRef.current };
		return () => {
			handle.current = null;
		};
	}, [handle]);

	const setCode = (next: string) => {
		codeRef.current = next;
		setCodeState(next);
		store.set(draftKey(sid, qid, langRef.current), next);
	};

	const pick = (next: Language) => {
		if (next === language) return;
		store.set(LANGUAGE_PREF, next);
		langRef.current = next;
		setLanguage(next);
		const saved = store.get(draftKey(sid, qid, next)) ?? TEMPLATES[next];
		codeRef.current = saved;
		setCodeState(saved);
		setDocKey((k) => k + 1);
	};

	const reset = () => {
		if (!window.confirm("Replace your code with the starting template?")) return;
		setCode(TEMPLATES[langRef.current]);
		setDocKey((k) => k + 1);
	};

	/** Send the code to the grader and follow it until it's graded */
	const grade = useCallback(
		(mode: "run" | "submit"): Promise<AttemptView | null> => {
			const src = codeRef.current;
			const lang = langRef.current;
			const job = (async () => {
				setError(null);
				setNote(null);
				setAttempt({ id: 0, status: "pending", stage: "sending", run: mode === "run" });
				try {
					const { attempt_id } = await learnApi.code(qid, src, mode, lang);
					if (mode === "submit") {
						lastSent.current = src;
						setSubmits((n) => n + 1);
					}
					for (;;) {
						const a = await learnApi.attempt(attempt_id);
						if (!alive.current) return a;
						setAttempt(a);
						if (a.status !== "pending") {
							if (mode === "submit" && a.status === "graded") setBest((b) => (!b || (a.score ?? 0) >= (b.score ?? 0) ? a : b));
							return a;
						}
						await sleep(1200);
					}
				} catch (e) {
					if (alive.current) {
						setAttempt(null);
						setError(e instanceof Error ? e.message : "Couldn’t reach the grader");
					}
					return null;
				}
			})();
			inflight.current = job;
			void job.finally(() => {
				if (inflight.current === job) inflight.current = null;
			});
			return job;
		},
		[qid],
	);

	const busy = attempt?.status === "pending";
	const run = () => !busy && !timeUp && void grade("run");
	const submit = () => !busy && !timeUp && void grade("submit");
	const unsent = !isTemplate(code, language) && code !== lastSent.current;

	/** Ask the room to close the problem, again while a submit is still being graded. At the time limit, "nothing
	 * submitted" is asked again too: this browser's clock may be a little ahead of the server's. */
	const settle = useCallback(
		async (ask: () => Promise<InterviewView | undefined>, final: boolean) => {
			for (let i = 0; i < 20 && alive.current; i++) {
				const v = await ask();
				const state = v?.task?.state;
				if (!v || state === "graded" || v.current?.position !== cur.position) return v; // moved on (or an error, shown by the room)
				if (state === "not_submitted" && !final) return v;
				await sleep(3000);
			}
			return undefined;
		},
		[cur.position],
	);

	const done = async () => {
		setClosing(true);
		setNote(null);
		if (inflight.current) await inflight.current;
		if (unsent && codeRef.current !== lastSent.current) await grade("submit"); // what's on screen is what they mean
		const v = await settle(onDone, false);
		if (!alive.current) return;
		setClosing(false);
		if (v?.task?.state === "not_submitted") setNote("Nothing has been submitted for this problem yet. Submit your code first, or skip it.");
	};

	// The time limit: lock the editor, send what changed since the last submit, then close the problem
	useEffect(() => {
		if (deadline === null) return;
		const id = setTimeout(
			async () => {
				setTimeUp(true);
				setClosing(true);
				setDocKey((k) => k + 1); // reload the editor read-only
				if (inflight.current) await inflight.current;
				if (!isTemplate(codeRef.current, langRef.current) && codeRef.current !== lastSent.current) await grade("submit");
				await settle(onFinal, true);
				if (alive.current) setClosing(false);
			},
			Math.max(0, deadline - Date.now()),
		);
		return () => clearTimeout(id);
		// once per problem: the deadline doesn't move, and the callbacks read refs
		// eslint-disable-next-line react-hooks/exhaustive-deps
	}, [deadline]);

	const label = LANGUAGE_LABEL[language];
	const offered = languages.length ? languages : (["cpp", "python"] as Language[]);
	return (
		<section className="iv-pad" aria-label="Your code">
			<div className="iv-pad-bar">
				<div className="iv-seg" role="radiogroup" aria-label="Language">
					{offered.map((l) => (
						<button key={l} type="button" role="radio" aria-checked={language === l} className={language === l ? "is-on" : ""} disabled={busy || timeUp} onClick={() => pick(l)}>
							{LANGUAGE_LABEL[l].name}
						</button>
					))}
				</div>
				<span className="iv-muted iv-small iv-pad-file">
					{label.file} · {label.note}
				</span>
				<span className="iv-pad-spacer" />
				{hint.available && (
					<button
						type="button"
						className="iv-btn sm"
						onClick={hint.onHint}
						disabled={hint.busy || hint.used >= hint.costs.length || timeUp || disabled}
						title={hint.used < hint.costs.length ? `Ask Russell for a hint. It takes ${Math.round(hint.costs[hint.used] * 100)}% off this problem's score.` : "No hints left"}
					>
						<Lightbulb size={14} />{" "}
						{hint.busy ? "Thinking…" : hint.used >= hint.costs.length ? "No hints left" : `Hint · −${Math.round(hint.costs[hint.used] * 100)}%`}
					</button>
				)}
				<button type="button" className="iv-round sm" onClick={reset} disabled={busy || timeUp} aria-label="Start again from the template" title="Start again from the template">
					<RotateCcw size={15} />
				</button>
				<button type="button" className="iv-btn sm" onClick={run} disabled={busy || timeUp || disabled} title="Run on the samples (Ctrl or Cmd + Enter)">
					<Play size={14} /> Run samples
				</button>
				<button type="button" className="iv-btn sm primary" onClick={submit} disabled={busy || timeUp || disabled}>
					<Send size={14} /> Submit
				</button>
			</div>

			<div className="iv-pad-editor">
				<Suspense fallback={<div className="iv-pad-loading iv-muted iv-small">Loading the editor…</div>}>
					<CodeEditor docKey={`${qid}:${docKey}`} value={code} onChange={setCode} onRun={run} language={language} readOnly={timeUp} />
				</Suspense>
			</div>

			<div className="iv-pad-out" aria-live="polite">
				{error && <p className="iv-error">{error}</p>}
				{attempt ? <Outcome a={attempt} /> : !error && <p className="iv-muted iv-small">Run your code on the samples as often as you like. Each submit runs the hidden tests; your best submit counts.</p>}
			</div>

			<div className="iv-pad-foot">
				<span className="iv-small">
					{timeUp ? (
						<b className="iv-warn-text">Time’s up. {closing ? "Closing the problem…" : ""}</b>
					) : best ? (
						<>
							Best submit: <b>{submitSummary(best)}</b> <span className="iv-muted">· {submits} {submits === 1 ? "submit" : "submits"}</span>
						</>
					) : (
						<span className="iv-muted">{submits ? `${submits} ${submits === 1 ? "submit" : "submits"}, being graded` : "Not submitted yet"}</span>
					)}
				</span>
				{note && <span className="iv-small iv-warn-text">{note}</span>}
				<span className="iv-pad-spacer" />
				{!best && !submits && !timeUp && (
					<button type="button" className="iv-btn sm" onClick={onSkip} disabled={disabled || closing}>
						Skip this problem
					</button>
				)}
				<button type="button" className="iv-btn sm primary" onClick={() => void done()} disabled={disabled || closing || busy}>
					{closing && !timeUp ? "Checking…" : unsent ? "Submit and finish" : "I’m done with this problem"}
				</button>
			</div>
		</section>
	);
}

/** What the grader said about a run or a submit */
function Outcome({ a }: { a: AttemptView }) {
	if (a.status === "pending")
		return (
			<p className="iv-muted iv-small">
				{a.run ? "Running the samples" : "Running the hidden tests"}: {STAGE[a.stage ?? ""]?.toLowerCase() ?? "working"}…
			</p>
		);
	const res = a.result;
	if (a.status === "failed") return <p className="iv-error">The grader couldn’t finish: {res?.error?.message ?? "something went wrong"}. Try again.</p>;
	const visual = res?.visual;
	const compiler = visual?.compiler;
	const tests: Tests = visual?.tests ?? [];
	if (compiler && !compiler.compiled)
		return (
			<div className="iv-out">
				<p className="iv-out-head is-bad">{visual?.language === "python" ? "There’s a syntax error" : "It didn’t compile"}</p>
				<pre className="iv-out-pre">{compiler.diagnostics}</pre>
			</div>
		);
	const samples = tests.filter((t) => t.visible);
	const hidden = tests.filter((t) => !t.visible);
	const failedHidden = hidden.filter((t) => t.verdict !== "accepted");
	const byVerdict = Object.entries(failedHidden.reduce<Record<string, number>>((m, t) => ({ ...m, [t.verdict]: (m[t.verdict] ?? 0) + 1 }), {}));
	const samplesOk = samples.every((t) => t.verdict === "accepted");
	return (
		<div className="iv-out">
			{a.run ? (
				<p className={`iv-out-head ${samplesOk ? "is-good" : "is-bad"}`}>
					Samples: {samples.filter((t) => t.verdict === "accepted").length} of {samples.length} passed <span className="iv-muted">· not a submission</span>
				</p>
			) : (
				<p className={`iv-out-head ${failedHidden.length === 0 ? "is-good" : "is-bad"}`}>
					Submitted: {submitSummary(a)}
					{byVerdict.length > 0 && <span className="iv-muted"> · {byVerdict.map(([v, n]) => `${n} ${verdict(v)}`).join(", ")}</span>}
				</p>
			)}
			{samples.map((t) => (
				<details key={`${t.group}-${t.id}`} className="iv-test" open={t.verdict !== "accepted"}>
					<summary>
						<span className={t.verdict === "accepted" ? "iv-ok" : "iv-bad"}>{t.verdict === "accepted" ? "✓" : "✗"}</span> Sample {t.id.replace(/^sample-/, "")} · {verdict(t.verdict)}
						{t.time_ms !== undefined && <span className="iv-muted"> · {Math.round(t.time_ms)} ms</span>}
					</summary>
					{(t.input || t.expected || t.actual) && (
						<div className="iv-test-io">
							{t.input !== undefined && <IO label="Input" text={t.input} />}
							{t.expected !== undefined && <IO label="Expected" text={t.expected} />}
							{t.actual !== undefined && <IO label="Your output" text={t.actual} />}
						</div>
					)}
					{t.note && <p className="iv-muted iv-small">{t.note}</p>}
				</details>
			))}
		</div>
	);
}

function IO({ label, text }: { label: string; text: string }) {
	return (
		<div>
			<span className="iv-out-label">{label}</span>
			<pre className="iv-out-pre">{text.length > 2000 ? `${text.slice(0, 2000)}\n…` : text || " "}</pre>
		</div>
	);
}

/** "Explain your solution": the code that was submitted, to talk through (read only) */
export function SubmittedCode({ code, language }: { code: string; language: string | null | undefined }) {
	const lang = language === "python" || language === "cpp" ? LANGUAGE_LABEL[language].name : null;
	return (
		<div className="iv-card">
			<div className="iv-answer-head">
				<span className="iv-pill">YOUR SUBMITTED CODE</span>
				{lang && <span className="iv-muted iv-small">{lang}</span>}
			</div>
			<pre className="iv-code">{code}</pre>
		</div>
	);
}
