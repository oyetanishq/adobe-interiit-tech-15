import { lazy, Suspense, useCallback, useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router";
import { Download, FolderOpen, Play, RotateCcw, Send, Upload } from "lucide-react";
import { Markdown } from "@/components/learn";
import { NotebookCells } from "@/components/notebook-cells";
import { Chip, ErrorNote, Loading, PageHeader, Panel } from "@/components/ui";
import { learnApi, type AttemptView, type Language, type QuestionDetail, type SqlDataset, type SqlTable, type WrittenGrade } from "@/lib/learn";
import { fromIpynb, toIpynb } from "@/lib/notebook";
import { buttonClass, inputClass, linkClass, primaryButtonClass } from "@/lib/styles";

// The editor brings CodeMirror, so it loads only on tasks answered in the page
const CodeEditor = lazy(() => import("@/components/code-editor"));

const VERDICT_TONE: Record<string, "done" | "alert" | "faint"> = { accepted: "done", not_run: "faint" };

/** Tasks answered in the in-page editor: programs (C++ or Python), SQL queries and notebooks. */
const EDITOR_TASKS = new Set(["code", "sql", "notebook"]);

const TEMPLATES: Record<Language | "sql", string> = {
	cpp: `#include <bits/stdc++.h>
using namespace std;

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);

    // read the input, solve, print the answer

    return 0;
}
`,
	python: `import sys


def main() -> None:
    data = sys.stdin.buffer.read().split()
    # read the input, solve, print the answer


main()
`,
	sql: `-- One SELECT query. The tables are described in the task.
SELECT
`,
};

const LANGUAGE_LABEL: Record<Language, { name: string; file: string; note: string }> = {
	cpp: { name: "C++", file: "solution.cpp", note: "C++20" },
	python: { name: "Python", file: "solution.py", note: "Python 3.12 · standard library" },
};

const EYEBROW: Record<string, string> = { code: "Coding", sql: "SQL", notebook: "Notebook" };

/** A hands-on task: code, SQL or a notebook in the editor; other practicals by upload (graded in the grader); or a written answer. */
export default function QuestionPage() {
	const { questionId = "" } = useParams();
	const [q, setQ] = useState<QuestionDetail | null>(null);
	const [error, setError] = useState<string | null>(null);

	useEffect(() => {
		learnApi.question(questionId).then(setQ).catch((e: Error) => setError(e.message));
	}, [questionId]);

	if (!q) return <>{error ? <ErrorNote>{error}</ErrorNote> : <Loading />}</>;
	const editorTask = EDITOR_TASKS.has(q.software);
	const eyebrow = EYEBROW[q.software] ?? q.software.toUpperCase();
	return (
		<>
			<PageHeader back={<Link to={`/practice/${encodeURIComponent(q.topic_id)}`} className={linkClass}>← Topic</Link>} eyebrow={`${eyebrow}${q.difficulty ? ` · ${q.difficulty}` : ""}`} title={q.title.split(" · ")[0]} intro={q.title.split(" · ").slice(1).join(" · ")} />
			<div className={`grid gap-6 ${editorTask ? "xl:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]" : "lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]"}`}>
				<Panel title="Task">
					<div className={editorTask ? "xl:max-h-[calc(100dvh-14rem)] xl:overflow-y-auto" : ""}>
						<Markdown>{q.statement_md}</Markdown>
					</div>
				</Panel>
				<div className="flex min-w-0 flex-col gap-6">
					{q.kind === "written" ? <WrittenBox q={q} /> : q.software === "notebook" ? <NotebookBox q={q} /> : editorTask ? <CodeBox q={q} /> : <SubmitBox q={q} />}
				</div>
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

const STAGE: Record<string, string> = { sending: "Sending", queued: "Queued", processing: "Running", evaluating: "Checking", feedback: "Writing feedback" };

/** localStorage that never throws: when it's full or blocked, work just isn't kept across visits. */
const store = {
	get: (key: string) => {
		try {
			return localStorage.getItem(key);
		} catch {
			return null;
		}
	},
	set: (key: string, value: string) => {
		try {
			localStorage.setItem(key, value);
		} catch {
			// storage full or blocked
		}
	},
};

const LANGUAGE_PREF = "lb_language";

function startLanguage(q: QuestionDetail): Language {
	const allowed = (q.languages ?? []) as Language[];
	const pref = store.get(LANGUAGE_PREF) as Language | null;
	return pref && allowed.includes(pref) ? pref : (allowed[0] ?? "cpp");
}

// ── Code and SQL: editor, run on the samples, submit ─────────────────────────

function CodeBox({ q }: { q: QuestionDetail }) {
	const isSql = q.software === "sql";
	const languages = (q.languages ?? []) as Language[];
	const [language, setLanguage] = useState<Language>(() => startLanguage(q));
	const slot = isSql ? "sql" : language;
	// One saved draft per language. Drafts saved before Python existed used the bare question key.
	const storageKey = `lb_code:${q.id}:${slot}`;
	const load = useCallback((key: string, s: Language | "sql") => store.get(key) ?? (s === "cpp" ? store.get(`lb_code:${q.id}`) : null) ?? TEMPLATES[s], [q.id]);
	const [code, setCode] = useState<string>(() => load(storageKey, slot));
	const [docKey, setDocKey] = useState(0); // bump to reload the editor with `code`
	const [upload, setUpload] = useState(false);
	const { attempt, error, start, busy } = useAttempt();
	const g = q.grader;

	const change = (next: string) => {
		setCode(next);
		store.set(storageKey, next);
	};
	const pick = (next: Language) => {
		if (next === language) return;
		store.set(LANGUAGE_PREF, next);
		setLanguage(next);
		setCode(load(`lb_code:${q.id}:${next}`, next));
		setDocKey((k) => k + 1);
	};
	const lang = isSql ? undefined : language;
	const run = () => !busy && void start(() => learnApi.code(q.id, code, "run", lang), true);
	const submit = () => !busy && void start(() => learnApi.code(q.id, code, "submit", lang), false);
	const reset = () => {
		if (!window.confirm("Replace your code with the starting template?")) return;
		change(TEMPLATES[slot]);
		setDocKey((k) => k + 1);
	};

	if (!g?.available) {
		return (
			<Panel title="Code">
				<p className="text-xs">Grading isn't available right now: {g?.reason ?? "the grader is not configured"}.</p>
			</Panel>
		);
	}
	const file = isSql ? "query.sql" : LANGUAGE_LABEL[language].file;
	const note = isSql ? "DuckDB · saved in this browser" : `${LANGUAGE_LABEL[language].note} · saved in this browser`;
	return (
		<>
			{isSql && <FilesPanel q={q} title="Sample data" />}
			<section className="flex flex-col border-[3px] border-map-ink bg-map-paper shadow-[4px_4px_0_var(--color-map-ink)]">
				<div className="flex flex-wrap items-center justify-between gap-2 border-b-2 border-dashed border-map-ink/40 px-4 py-2">
					<div className="flex items-center gap-3">
						{languages.length > 1 && (
							<div role="radiogroup" aria-label="Language" className="flex border-2 border-map-ink">
								{languages.map((l) => (
									<button key={l} type="button" role="radio" aria-checked={l === language} onClick={() => pick(l)} className={`px-2.5 py-0.5 text-[11px] font-bold ${l === language ? "bg-map-ink text-map-paper" : "hover:bg-map-could/40"}`}>
										{LANGUAGE_LABEL[l].name}
									</button>
								))}
							</div>
						)}
						<h2 className="text-xs font-bold uppercase tracking-wider text-map-route">{file}</h2>
					</div>
					<div className="flex items-center gap-2">
						<span className="text-[10px] text-map-muted max-sm:hidden">{note}</span>
						<button type="button" onClick={reset} title="Start again from the template" aria-label="Reset the code" className={`${buttonClass} px-2`}>
							<RotateCcw size={13} />
						</button>
					</div>
				</div>
				<div className={isSql ? "h-[18rem]" : "h-[28rem]"}>
					<Suspense fallback={<p className="p-4 text-xs text-map-muted">Loading the editor…</p>}>
						<CodeEditor docKey={`${q.id}:${slot}:${docKey}`} value={code} onChange={change} onRun={run} language={slot} />
					</Suspense>
				</div>
				<RunBar busy={busy} run={run} submit={submit} runLabel={isSql ? "Run on sample" : "Run samples"} runNote={isSql ? "runs the query on the sample data only" : "checks the sample tests only"} />
			</section>
			{error && <ErrorNote>{error}</ErrorNote>}
			{attempt && <ResultPanel attempt={attempt} />}
			<button type="button" onClick={() => setUpload(!upload)} className="self-start text-[11px] underline">
				{upload ? "Hide the upload" : `Or upload a ${isSql ? ".sql" : (g.formats ?? []).join(" or ")} file instead`}
			</button>
			{upload && <SubmitBox q={q} />}
		</>
	);
}

function RunBar({ busy, run, submit, runLabel, runNote }: { busy: boolean; run(): void; submit(): void; runLabel: string; runNote: string }) {
	return (
		<div className="flex flex-wrap items-center justify-between gap-2 border-t-2 border-dashed border-map-ink/40 px-4 py-3">
			<p className="text-[10px] leading-snug text-map-muted">
				<b>Run</b> {runNote} and doesn't count.
				<br />
				<b>Submit</b> is marked and counts as evidence.
			</p>
			<div className="flex gap-2">
				<button type="button" disabled={busy} onClick={run} title="Ctrl/⌘ + Enter" className={`${buttonClass} bg-map-could`}>
					<Play size={13} /> {runLabel}
				</button>
				<button type="button" disabled={busy} onClick={submit} className={`${primaryButtonClass} flex items-center gap-2`}>
					<Send size={13} /> Submit
				</button>
			</div>
		</div>
	);
}

function FilesPanel({ q, title }: { q: QuestionDetail; title: string }) {
	const files = q.grader?.files ?? [];
	if (files.length === 0) return null;
	return (
		<Panel title={title}>
			<ul className="flex flex-wrap gap-2">
				{files.map((f) => (
					<li key={f.name}>
						<a href={learnApi.fileUrl(q.id, f.name)} className={`${buttonClass} inline-flex`}>
							<Download size={14} /> {f.name}
						</a>
					</li>
				))}
			</ul>
		</Panel>
	);
}

// ── Notebooks: cells of Python, run top to bottom ────────────────────────────

function starterCells(q: QuestionDetail): string[] {
	const csvs = (q.grader?.files ?? []).map((f) => f.name).filter((n) => n.endsWith(".csv"));
	const reads = csvs.map((n) => `${n.replace(/\.csv$/, "").replace(/\W/g, "_")} = pd.read_csv("${n}")`).join("\n");
	return [`import pandas as pd\n\n${reads}`.trimEnd() + "\n", ""];
}

function NotebookBox({ q }: { q: QuestionDetail }) {
	const storageKey = `lb_notebook:${q.id}`;
	const [cells, setCells] = useState<string[]>(() => {
		try {
			const saved = store.get(storageKey);
			if (saved) return JSON.parse(saved) as string[];
		} catch {
			// a broken draft: start again
		}
		return starterCells(q);
	});
	const [docKey, setDocKey] = useState(0);
	const [loadError, setLoadError] = useState<string | null>(null);
	const fileInput = useRef<HTMLInputElement>(null);
	const { attempt, error, start, busy } = useAttempt();
	const g = q.grader;

	const save = (next: string[]) => {
		setCells(next);
		store.set(storageKey, JSON.stringify(next));
	};
	const edit = (i: number, text: string) => save(cells.map((c, j) => (j === i ? text : c)));
	const add = (at: number) => {
		save([...cells.slice(0, at), "", ...cells.slice(at)]);
		setDocKey((k) => k + 1);
	};
	const remove = (i: number) => {
		if (cells.length === 1) return;
		save(cells.filter((_, j) => j !== i));
		setDocKey((k) => k + 1);
	};
	const replaceAll = (next: string[]) => {
		save(next);
		setDocKey((k) => k + 1);
	};
	const reset = () => window.confirm("Replace your notebook with the starting cells?") && replaceAll(starterCells(q));
	const open = async (file: File | undefined) => {
		if (!file) return;
		setLoadError(null);
		try {
			replaceAll(fromIpynb(await file.text()));
		} catch (e) {
			setLoadError(e instanceof Error ? e.message : "Could not read the notebook");
		}
	};
	const download = () => {
		const url = URL.createObjectURL(new Blob([toIpynb(cells)], { type: "application/x-ipynb+json" }));
		const a = Object.assign(document.createElement("a"), { href: url, download: `${q.id}.ipynb` });
		a.click();
		URL.revokeObjectURL(url);
	};
	const run = () => !busy && void start(() => learnApi.code(q.id, toIpynb(cells), "run"), true);
	const submit = () => !busy && void start(() => learnApi.code(q.id, toIpynb(cells), "submit"), false);

	if (!g?.available) {
		return (
			<Panel title="Notebook">
				<p className="text-xs">Grading isn't available right now: {g?.reason ?? "the grader is not configured"}.</p>
			</Panel>
		);
	}
	const results = attempt?.status !== "pending" ? (attempt?.result?.visual?.cells ?? []) : [];
	return (
		<>
			<FilesPanel q={q} title="Data files" />
			<section className="flex flex-col border-[3px] border-map-ink bg-map-paper shadow-[4px_4px_0_var(--color-map-ink)]">
				<div className="flex flex-wrap items-center justify-between gap-2 border-b-2 border-dashed border-map-ink/40 px-4 py-2">
					<h2 className="text-xs font-bold uppercase tracking-wider text-map-route">notebook.ipynb</h2>
					<div className="flex items-center gap-2">
						<span className="text-[10px] text-map-muted max-sm:hidden">Python 3.12 · pandas · saved in this browser</span>
						<input ref={fileInput} type="file" accept=".ipynb" className="hidden" onChange={(e) => void open(e.target.files?.[0])} />
						<button type="button" onClick={() => fileInput.current?.click()} title="Open an .ipynb file" aria-label="Open an .ipynb file" className={`${buttonClass} px-2`}>
							<FolderOpen size={13} />
						</button>
						<button type="button" onClick={download} title="Download as .ipynb" aria-label="Download as .ipynb" className={`${buttonClass} px-2`}>
							<Download size={13} />
						</button>
						<button type="button" onClick={reset} title="Start again from the starting cells" aria-label="Reset the notebook" className={`${buttonClass} px-2`}>
							<RotateCcw size={13} />
						</button>
					</div>
				</div>
				<NotebookCells id={q.id} cells={cells} docKey={docKey} results={results} onEdit={edit} onAdd={add} onRemove={remove} onRun={run} />
				<RunBar busy={busy} run={run} submit={submit} runLabel="Run all" runNote="runs every cell and shows the output" />
			</section>
			{(error || loadError) && <ErrorNote>{error ?? loadError}</ErrorNote>}
			{attempt && <ResultPanel attempt={attempt} />}
		</>
	);
}

// ── Results ──────────────────────────────────────────────────────────────────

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

function cellText(v: unknown): string {
	if (v === null || v === undefined) return "NULL";
	return typeof v === "object" ? JSON.stringify(v) : String(v);
}

function MiniTable({ label, table }: { label: string; table: SqlTable }) {
	return (
		<div className="min-w-0">
			<p className="text-[10px] font-bold uppercase tracking-wider text-map-muted">
				{label} · {table.total} row{table.total === 1 ? "" : "s"}
			</p>
			<div className="mt-1 max-h-64 overflow-auto bg-map-ink/5">
				<table className="w-full text-[11px]">
					<thead>
						<tr>
							{table.columns.map((c) => (
								<th key={c} className="border-b-2 border-map-ink/30 px-1.5 py-0.5 text-left font-bold">
									{c}
								</th>
							))}
						</tr>
					</thead>
					<tbody>
						{table.rows.map((r, i) => (
							<tr key={i} className="odd:bg-map-ink/5">
								{r.map((v, j) => (
									<td key={j} className="px-1.5 py-0.5 whitespace-nowrap">
										{cellText(v)}
									</td>
								))}
							</tr>
						))}
					</tbody>
				</table>
			</div>
			{table.total > table.rows.length && <p className="mt-0.5 text-[10px] text-map-muted">First {table.rows.length} shown.</p>}
		</div>
	);
}

function SqlDatasetView({ d }: { d: SqlDataset }) {
	return (
		<li className="flex flex-col gap-2 border-2 border-map-ink/30 p-2">
			<div className="flex items-center justify-between gap-2">
				<span className="font-bold">{d.group} data</span>
				<span className="flex items-center gap-2">
					{d.time_ms !== undefined && <span className="text-map-muted">{d.time_ms} ms</span>}
					<Chip tone={VERDICT_TONE[d.verdict] ?? "alert"}>{d.verdict === "error" ? "error" : d.verdict.replace("_", " ")}</Chip>
				</span>
			</div>
			{d.error && <pre className="max-h-48 overflow-auto bg-map-ink p-2 text-[11px] whitespace-pre-wrap text-map-paper">{d.error}</pre>}
			{d.note && <p className="text-[11px] text-map-muted">{d.note}</p>}
			{d.visible && (d.actual || d.expected) && (
				<div className="grid gap-2 md:grid-cols-2">
					{d.actual && <MiniTable label="your result" table={d.actual} />}
					{d.expected && <MiniTable label="expected" table={d.expected} />}
				</div>
			)}
		</li>
	);
}

/** What came back from the grader: the compiler and tests, the query's result, or the notebook's run, and
 * for a submission the marks. */
function ResultPanel({ attempt }: { attempt: AttemptView }) {
	if (attempt.status === "pending") {
		return (
			<Panel title={attempt.run ? "Running" : "Grading"}>
				<p className="text-xs text-map-muted">{STAGE[attempt.stage ?? ""] ?? "Working"}…</p>
			</Panel>
		);
	}
	const res = attempt.result;
	const report = res?.report;
	const visual = res?.visual;
	const compiler = visual?.compiler;
	const tests = visual?.tests ?? [];
	const datasets = visual?.datasets ?? [];
	const passed = tests.filter((t) => t.verdict === "accepted").length;
	const python = visual?.language === "python";
	// The grader may send warnings as text, a list or a count; show text only (a bare 0 would render as "0")
	const raw: unknown = compiler?.warnings;
	const warnings = typeof raw === "string" ? raw.trim() : Array.isArray(raw) ? raw.join("\n").trim() : typeof raw === "number" && raw > 0 ? `${raw} warning(s)` : "";
	const title = attempt.run ? (visual?.kind === "notebook" ? "Run" : "Sample run") : "Result";
	let runChip = null;
	if (visual?.kind === "tests" && tests.length > 0) runChip = <Chip tone={passed === tests.length ? "done" : "alert"}>{passed}/{tests.length} samples pass</Chip>;
	if (visual?.kind === "sql" && datasets[0]) runChip = <Chip tone={datasets[0].verdict === "accepted" ? "done" : "alert"}>{datasets[0].verdict === "accepted" ? "matches the sample" : "doesn't match yet"}</Chip>;
	if (visual?.kind === "notebook") runChip = <Chip tone={visual.completed ? "done" : "alert"}>{visual.completed ? "ran to the end" : "stopped with an error"}</Chip>;
	const aside = attempt.run ? runChip : report && <Chip tone={report.percentage >= 70 ? "done" : "alert"}>{Math.round(report.percentage)}%</Chip>;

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
						<p className="font-bold text-map-route">{python ? "There's a syntax error" : "It didn't compile"}</p>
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
				{datasets.length > 0 && (
					<ul className="flex flex-col gap-1.5">
						{datasets.map((d) => (
							<SqlDatasetView key={d.group} d={d} />
						))}
					</ul>
				)}
				{visual?.kind === "notebook" && <p className="text-[11px] text-map-muted">Each cell's output is shown under it.</p>}
				{attempt.run ? (
					tests.length > 0 && (
						<ul className="flex flex-col gap-1.5">
							{tests.map((t) => (
								<TestRow key={`${t.group}-${t.id}`} t={t} />
							))}
						</ul>
					)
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
				<p className="text-[11px] text-map-muted">{attempt.run ? "Not counted. Submit when it's ready." : "Saved as evidence for this topic."}</p>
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
