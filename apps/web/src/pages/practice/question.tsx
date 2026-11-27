import { lazy, Suspense, useCallback, useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router";
import { Download, Play, RotateCcw, Send, Upload } from "lucide-react";
import { Markdown } from "@/components/learn";
import { Chip, ErrorNote, Loading, PageHeader, Panel } from "@/components/ui";
import { learnApi, type AttemptView, type QuestionDetail, type WrittenGrade } from "@/lib/learn";
import { buttonClass, inputClass, linkClass, primaryButtonClass } from "@/lib/styles";

// The editor brings CodeMirror, so it loads only on C++ tasks
const CodeEditor = lazy(() => import("@/components/code-editor"));

const VERDICT_TONE: Record<string, "done" | "alert" | "faint"> = { accepted: "done", not_run: "faint" };

const CPP_TEMPLATE = `#include <bits/stdc++.h>
using namespace std;

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);

    // read the input, solve, print the answer

    return 0;
}
`;

/** A hands-on task: C++ in the editor, other practicals by upload (graded in the grader), or a written answer. */
export default function QuestionPage() {
	const { questionId = "" } = useParams();
	const [q, setQ] = useState<QuestionDetail | null>(null);
	const [error, setError] = useState<string | null>(null);

	useEffect(() => {
		learnApi.question(questionId).then(setQ).catch((e: Error) => setError(e.message));
	}, [questionId]);

	if (!q) return <>{error ? <ErrorNote>{error}</ErrorNote> : <Loading />}</>;
	const cppTask = q.software === "cpp";
	return (
		<>
			<PageHeader back={<Link to={`/practice/${encodeURIComponent(q.topic_id)}`} className={linkClass}>← Topic</Link>} eyebrow={`${q.software.toUpperCase()}${q.difficulty ? ` · ${q.difficulty}` : ""}`} title={q.title.split(" · ")[0]} intro={q.title.split(" · ").slice(1).join(" · ")} />
			<div className={`grid gap-6 ${cppTask ? "xl:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]" : "lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]"}`}>
				<Panel title="Task">
					<div className={cppTask ? "xl:max-h-[calc(100dvh-14rem)] xl:overflow-y-auto" : ""}>
						<Markdown>{q.statement_md}</Markdown>
					</div>
				</Panel>
				<div className="flex min-w-0 flex-col gap-6">{q.kind === "written" ? <WrittenBox q={q} /> : cppTask ? <CodeBox q={q} /> : <SubmitBox q={q} />}</div>
			</div>
		</>
	);
}

/** Asks for an attempt every 1.2 s until the grader has graded it. */
function pollAttempt(id: number, timer: { current: number | null }, onUpdate: (a: AttemptView) => void, onError: (msg: string) => void) {
	learnApi
		.attempt(id)
		.then((a) => {
			onUpdate(a);
			if (a.status === "pending") timer.current = window.setTimeout(() => pollAttempt(id, timer, onUpdate, onError), 1200);
		})
		.catch((e: Error) => onError(e.message));
}

/** Sends work to the grader and follows it until it is graded. */
function useAttempt() {
	const [attempt, setAttempt] = useState<AttemptView | null>(null);
	const [error, setError] = useState<string | null>(null);
	const timer = useRef<number | null>(null);

	useEffect(
		() => () => {
			if (timer.current) window.clearTimeout(timer.current);
		},
		[],
	);

	const start = useCallback(async (send: () => Promise<{ attempt_id: number }>, run: boolean) => {
		if (timer.current) window.clearTimeout(timer.current);
		setError(null);
		setAttempt({ id: 0, status: "pending", stage: "sending", run });
		try {
			const { attempt_id } = await send();
			pollAttempt(attempt_id, timer, setAttempt, setError);
		} catch (e) {
			setAttempt(null);
			setError(e instanceof Error ? e.message : "Could not send it to the grader");
		}
	}, []);

	return { attempt, error, start, busy: attempt?.status === "pending" };
}

const STAGE: Record<string, string> = { sending: "Sending", queued: "Queued", processing: "Compiling and running", evaluating: "Checking", feedback: "Writing feedback" };

// ── C++: editor, run on the samples, submit ──────────────────────────────────

function CodeBox({ q }: { q: QuestionDetail }) {
	const storageKey = `lb_code:${q.id}`;
	const [code, setCode] = useState<string>(() => localStorage.getItem(storageKey) ?? CPP_TEMPLATE);
	const [docKey, setDocKey] = useState(0); // bump to reload the editor with `code`
	const [upload, setUpload] = useState(false);
	const { attempt, error, start, busy } = useAttempt();
	const g = q.grader;

	const change = (next: string) => {
		setCode(next);
		try {
			localStorage.setItem(storageKey, next);
		} catch {
			// storage full or blocked: the code just isn't kept across visits
		}
	};
	const run = () => !busy && void start(() => learnApi.code(q.id, code, "run"), true);
	const submit = () => !busy && void start(() => learnApi.code(q.id, code, "submit"), false);
	const reset = () => {
		if (!window.confirm("Replace your code with the starting template?")) return;
		change(CPP_TEMPLATE);
		setDocKey((k) => k + 1);
	};

	if (!g?.available) {
		return (
			<Panel title="Code">
				<p className="text-xs">Grading isn't available right now: {g?.reason ?? "the grader is not configured"}.</p>
			</Panel>
		);
	}
	return (
		<>
			<section className="flex flex-col border-[3px] border-map-ink bg-map-paper shadow-[4px_4px_0_var(--color-map-ink)]">
				<div className="flex flex-wrap items-center justify-between gap-2 border-b-2 border-dashed border-map-ink/40 px-4 py-2">
					<h2 className="text-xs font-bold uppercase tracking-wider text-map-route">solution.cpp</h2>
					<div className="flex items-center gap-2">
						<span className="text-[10px] text-map-muted max-sm:hidden">C++20 · saved in this browser</span>
						<button type="button" onClick={reset} title="Start again from the template" aria-label="Reset the code" className={`${buttonClass} px-2`}>
							<RotateCcw size={13} />
						</button>
					</div>
				</div>
				<div className="h-[28rem]">
					<Suspense fallback={<p className="p-4 text-xs text-map-muted">Loading the editor…</p>}>
						<CodeEditor docKey={`${q.id}:${docKey}`} value={code} onChange={change} onRun={run} />
					</Suspense>
				</div>
				<div className="flex flex-wrap items-center justify-between gap-2 border-t-2 border-dashed border-map-ink/40 px-4 py-3">
					<p className="text-[10px] leading-snug text-map-muted">
						<b>Run</b> checks the sample tests only and doesn't count.
						<br />
						<b>Submit</b> runs every test and counts as evidence.
					</p>
					<div className="flex gap-2">
						<button type="button" disabled={busy} onClick={run} title="Ctrl/⌘ + Enter" className={`${buttonClass} bg-map-could`}>
							<Play size={13} /> Run samples
						</button>
						<button type="button" disabled={busy} onClick={submit} className={`${primaryButtonClass} flex items-center gap-2`}>
							<Send size={13} /> Submit
						</button>
					</div>
				</div>
			</section>
			{error && <ErrorNote>{error}</ErrorNote>}
			{attempt && <ResultPanel attempt={attempt} />}
			<button type="button" onClick={() => setUpload(!upload)} className="self-start text-[11px] underline">
				{upload ? "Hide the upload" : "Or upload a .cpp file instead"}
			</button>
			{upload && <SubmitBox q={q} />}
		</>
	);
}

function TestRow({ t }: { t: NonNullable<NonNullable<NonNullable<AttemptView["result"]>["visual"]>["tests"]>[number] }) {
	const [open, setOpen] = useState(t.verdict !== "accepted");
	const hasData = t.input !== undefined || t.expected !== undefined || t.actual !== undefined;
	return (
		<li className="border-2 border-map-ink/30">
			<button type="button" onClick={() => setOpen(!open)} disabled={!hasData} className="flex w-full cursor-pointer items-center justify-between gap-2 px-3 py-1.5 text-left disabled:cursor-default">
				<span className="font-bold">
					{t.group} {t.id}
				</span>
				<span className="flex items-center gap-2">
					{t.time_ms !== undefined && <span className="text-map-muted">{t.time_ms} ms</span>}
					<Chip tone={VERDICT_TONE[t.verdict] ?? "alert"}>{t.verdict.replace("_", " ")}</Chip>
				</span>
			</button>
			{open && hasData && (
				<div className="grid gap-2 border-t-2 border-dashed border-map-ink/30 p-2 md:grid-cols-3">
					{(["input", "expected", "actual"] as const).map((k) => (
						<div key={k} className="min-w-0">
							<p className="text-[10px] font-bold uppercase tracking-wider text-map-muted">{k === "actual" ? "your output" : k}</p>
							<pre className="mt-1 max-h-48 overflow-auto bg-map-ink/5 p-2 text-[11px] whitespace-pre">{t[k] ?? "—"}</pre>
						</div>
					))}
					{t.note && <p className="text-[11px] text-map-muted md:col-span-3">{t.note}</p>}
				</div>
			)}
		</li>
	);
}

/** What came back from the grader: the compiler, the tests and, for a submission, the marks. */
function ResultPanel({ attempt }: { attempt: AttemptView }) {
	if (attempt.status === "pending") {
		return (
			<Panel title={attempt.run ? "Running the samples" : "Grading"}>
				<p className="text-xs text-map-muted">{STAGE[attempt.stage ?? ""] ?? "Working"}…</p>
			</Panel>
		);
	}
	const res = attempt.result;
	const report = res?.report;
	const compiler = res?.visual?.compiler;
	const tests = res?.visual?.tests ?? [];
	const passed = tests.filter((t) => t.verdict === "accepted").length;
	// The grader may send warnings as text, a list or a count; show text only (a bare 0 would render as "0")
	const raw: unknown = compiler?.warnings;
	const warnings = typeof raw === "string" ? raw.trim() : Array.isArray(raw) ? raw.join("\n").trim() : typeof raw === "number" && raw > 0 ? `${raw} warning(s)` : "";
	const title = attempt.run ? "Sample run" : "Result";
	const aside = attempt.run ? (
		tests.length > 0 && <Chip tone={passed === tests.length ? "done" : "alert"}>{passed}/{tests.length} samples pass</Chip>
	) : (
		report && <Chip tone={report.percentage >= 70 ? "done" : "alert"}>{Math.round(report.percentage)}%</Chip>
	);

	if (attempt.status === "failed") {
		return (
			<Panel title={title}>
				<p className="text-xs text-map-route">The run failed: {res?.error?.message ?? "the grader could not finish"}. Check the format and try again.</p>
			</Panel>
		);
	}
	return (
		<Panel title={title} aside={aside}>
			<div className="flex flex-col gap-3 text-xs">
				{compiler && !compiler.compiled && (
					<div>
						<p className="font-bold text-map-route">It didn't compile</p>
						<pre className="mt-1 max-h-64 overflow-auto bg-map-ink p-2 text-[11px] text-map-paper">{compiler.diagnostics}</pre>
					</div>
				)}
				{compiler?.compiled && warnings && (
					<details>
						<summary className="cursor-pointer text-map-muted">Compiler warnings</summary>
						<pre className="mt-1 max-h-48 overflow-auto bg-map-ink/5 p-2 text-[11px]">{warnings}</pre>
					</details>
				)}
				{!attempt.run && report && (
					<ul className="flex flex-col gap-1">
						{report.criteria.map((c) => (
							<li key={c.id} className="flex justify-between gap-2">
								<span>{c.label}</span>
								<span className="shrink-0">
									{c.awarded_marks}/{c.max_marks}
								</span>
							</li>
						))}
					</ul>
				)}
				{attempt.run ? (
					<ul className="flex flex-col gap-1.5">
						{tests.map((t) => (
							<TestRow key={`${t.group}-${t.id}`} t={t} />
						))}
					</ul>
				) : (
					tests.length > 0 && (
						<div className="flex flex-wrap gap-1">
							{tests.map((t) => (
								<Chip key={`${t.group}-${t.id}`} tone={VERDICT_TONE[t.verdict] ?? "alert"}>
									{t.group} {t.verdict.replace("_", " ")}
								</Chip>
							))}
						</div>
					)
				)}
				{res?.feedback?.overall && <p className="leading-relaxed">{res.feedback.overall}</p>}
				<p className="text-[11px] text-map-muted">{attempt.run ? "Not counted. Submit when the samples pass." : "Saved as evidence for this topic."}</p>
			</div>
		</Panel>
	);
}

// ── Other practicals: upload a file ──────────────────────────────────────────

function SubmitBox({ q }: { q: QuestionDetail }) {
	const [file, setFile] = useState<File | null>(null);
	const { attempt, error, start, busy } = useAttempt();
	const g = q.grader;

	if (!g?.available) {
		return (
			<Panel title="Submit">
				<p className="text-xs">Grading isn't available right now: {g?.reason ?? "the grader is not configured"}.</p>
			</Panel>
		);
	}
	return (
		<>
			{(g.files?.length ?? 0) > 0 && (
				<Panel title="Files">
					<ul className="flex flex-col gap-1.5">
						{g.files!.map((f) => (
							<li key={f.name}>
								<a href={learnApi.fileUrl(q.id, f.name)} className={`${buttonClass} inline-flex`}>
									<Download size={14} /> {f.name}
								</a>
							</li>
						))}
					</ul>
				</Panel>
			)}
			<Panel title="Submit your work">
				<div className="flex flex-col gap-3">
					<input type="file" accept={g.formats?.join(",")} onChange={(e) => setFile(e.target.files?.[0] ?? null)} className="text-xs" />
					<p className="text-[11px] text-map-muted">
						{g.formats?.join(", ")} · up to {g.max_size_mb} MB
					</p>
					<button type="button" disabled={!file || busy} onClick={() => file && void start(() => learnApi.submit(q.id, file), false)} className={`${primaryButtonClass} flex items-center justify-center gap-2`}>
						<Upload size={14} /> {busy ? "Grading…" : "Submit"}
					</button>
					{error && <ErrorNote>{error}</ErrorNote>}
				</div>
			</Panel>
			{attempt && <ResultPanel attempt={attempt} />}
			{g.rubric && g.rubric.length > 0 && (
				<Panel title="How it's marked">
					<ul className="flex flex-col gap-1 text-[11px]">
						{g.rubric.map((r) => (
							<li key={r.id} className="flex justify-between gap-2">
								<span>{r.label}</span>
								<span className="shrink-0 text-map-muted">{r.marks}</span>
							</li>
						))}
					</ul>
				</Panel>
			)}
		</>
	);
}

// ── Written answers ──────────────────────────────────────────────────────────

function WrittenBox({ q }: { q: QuestionDetail }) {
	const [text, setText] = useState("");
	const [busy, setBusy] = useState(false);
	const [grade, setGrade] = useState<WrittenGrade | null>(null);
	const [error, setError] = useState<string | null>(null);

	const send = async () => {
		setBusy(true);
		setError(null);
		try {
			setGrade(await learnApi.written(q.id, text));
		} catch (e) {
			setError(e instanceof Error ? e.message : "Could not grade");
		} finally {
			setBusy(false);
		}
	};

	if (!q.grader?.available) {
		return (
			<Panel title="Your answer">
				<p className="text-xs">Written answers are graded by the AI against the rubric, and it isn't configured. You can still practise using the rubric in the task.</p>
			</Panel>
		);
	}
	return (
		<>
			<Panel title="Your answer">
				<div className="flex flex-col gap-3">
					<textarea value={text} onChange={(e) => setText(e.target.value)} rows={10} className={inputClass} placeholder="Write what you would say…" />
					<button type="button" disabled={busy || text.trim().length < 20} onClick={() => void send()} className={primaryButtonClass}>
						{busy ? "Grading…" : "Get feedback"}
					</button>
					{error && <ErrorNote>{error}</ErrorNote>}
				</div>
			</Panel>
			{grade && (
				<Panel title="Feedback" aside={<Chip tone={grade.score >= 0.7 ? "done" : "alert"}>{Math.round(grade.score * 100)}%</Chip>}>
					<p className="text-xs leading-relaxed">{grade.feedback}</p>
					<ul className="mt-3 flex flex-col gap-1.5 text-[11px]">
						{grade.criteria.map((c) => (
							<li key={c.criterion}>
								<Chip tone={c.met === "yes" ? "done" : c.met === "partly" ? "here" : "alert"}>{c.met}</Chip> <b>{c.criterion}</b> <span className="text-map-muted">{c.comment}</span>
							</li>
						))}
					</ul>
					<p className="mt-2 text-[11px] text-map-muted">Graded by the AI against the rubric only. Saved as evidence.</p>
				</Panel>
			)}
		</>
	);
}
