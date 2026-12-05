/**
 * A hands-on task, in the FORK look of the template's practice screens (styles/fork-page.css, styles/practice.css):
 * code, SQL or a notebook in the editor; other practicals by upload (graded in the grader); or a written answer.
 */
import { createContext, lazy, Suspense, useCallback, useContext, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Link, useLocation, useParams, useSearchParams } from "react-router";
import { Breadcrumb } from "@/components/breadcrumb";
import { ITEM_LABEL, PRACTICE, topicCrumbs, type Crumb } from "@/lib/crumbs";
import { Download, FileText, FolderOpen, Play, RotateCcw, Send, Upload, X } from "lucide-react";
import { Markdown } from "@/components/markdown";
import { OptionText } from "@/components/option-text";
import { NotebookCells } from "@/components/notebook-cells";
import { Box, Note, Tag, type Tone } from "@/components/work-ui";
import { learnApi, passMark, simVisual, type AttemptView, type Graded, type Language, type McqReview, type QuestionDetail, type SqlDataset, type SqlTable, type StoryCase, type StoryHelp, type StoryHints, type WrittenGrade } from "@/lib/learn";
import { useGraderAttempt } from "@/lib/attempt";
import SimVisualView, { CriteriaList, ScoreSummary } from "@/components/sim-result";
import { fromIpynb, toIpynb } from "@/lib/notebook";
import { useTypingSignals } from "@/lib/typing";
import { LANGUAGE_LABEL, LANGUAGE_PREF, loadDraft, STAGE, startLanguage, store, TEMPLATES } from "@/lib/code-drafts";

// The editor brings CodeMirror, so it loads only on tasks answered in the page
const CodeEditor = lazy(() => import("@/components/code-editor"));

const VERDICT_TONE: Record<string, Tone> = { accepted: "done", not_run: "faint" };

/** Tasks answered in the in-page editor: programs (C++ or Python), SQL queries and notebooks. */
const EDITOR_TASKS = new Set(["code", "sql", "notebook"]);




/** A hands-on task: code, SQL or a notebook in the editor; other practicals by upload (graded in the grader); or a written answer. */
export default function QuestionPage() {
	const { questionId = "" } = useParams();
	const [params] = useSearchParams();
	const set = params.get("set"); // opened from a timed set: the way back leads there
	const interview = params.get("interview"); // opened from a mock interview's hands-on question: back to it
	const check = params.get("check") ? Number(params.get("check")) : null; // opened from a check (its "do" rung)
	// opened from the Practice page: the way back keeps its filters
	const from = (useLocation().state as { from?: string } | null)?.from;
	const fromPractice = from?.startsWith("/practice") && !from.startsWith("/practice/") ? from : null;
	const [q, setQ] = useState<QuestionDetail | null>(null);
	const [wide, setWide] = useState<HTMLDivElement | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [loadedCase, setLoadedCase] = useState<StoryCase | null>(null);
	const [hints, setHints] = useState<{ id: string; hints: StoryHints } | null>(null);

	useEffect(() => {
		learnApi
			.question(questionId)
			.then((d) => {
				setQ(d);
				setHints(d.story_hints ? { id: d.id, hints: d.story_hints } : null);
			})
			.catch((e: Error) => setError(e.message));
	}, [questionId]);

	// a chapter of a SQL story case: its place in the case, reloaded after each graded submit
	const caseId = q?.story?.case_id;
	const loadCase = useCallback(() => {
		if (caseId) learnApi.cases().then((cs) => setLoadedCase(cs.find((c) => c.case_id === caseId) ?? null), () => undefined);
	}, [caseId]);
	useEffect(loadCase, [loadCase]);
	const storyCase = loadedCase && loadedCase.case_id === caseId ? loadedCase : null;

	const editorTask = q ? EDITOR_TASKS.has(q.software) : false;
	const item: Crumb = { label: q ? (ITEM_LABEL[q.software] ?? q.software) : "" };
	// Practice / skill / topic / the item, or the set, interview, check or SQL case it was opened from (lib/crumbs.ts)
	const trail: Crumb[] = !q
		? [PRACTICE]
		: interview
			? [{ label: "Interview Studio", to: "/interview-studio" }, { label: "Interview", to: `/interview-studio/${encodeURIComponent(interview)}` }, ...topicCrumbs(q).slice(1), item]
			: set
				? [PRACTICE, { label: "Timed set", to: `/practice/set/${encodeURIComponent(set)}` }, ...topicCrumbs(q).slice(1), item]
				: check
					? [...topicCrumbs(q), { label: "Check", to: `/check/${check}` }, item]
					: q.story
						? [PRACTICE, { label: "SQL cases", to: "/practice/cases" }, { label: q.story.case_title, to: `/practice/cases/${encodeURIComponent(q.story.case_id)}` }, item]
						: [...topicCrumbs(q), item];
	const sub = q ? [q.title.split(" · ").slice(1).join(" · "), q.difficulty ? `Difficulty: ${q.difficulty}` : ""].filter(Boolean).join(". ") : "";
	return (
		<div className="fork-container">
			<div className="fork-page practice-page">
				<div className="view-header">
					<div>
						<Breadcrumb items={trail} />
						<h1 className="h1 work-title">{q ? q.title.split(" · ")[0] : "Loading…"}</h1>
						{sub && (
							<p className="sub" style={{ margin: "4px 0 8px" }}>
								{sub}
							</p>
						)}
					</div>
					<Link
						to={check ? `/check/${check}` : set ? `/practice/set/${encodeURIComponent(set)}` : interview ? `/interview-studio/${encodeURIComponent(interview)}` : fromPractice ? fromPractice : caseId ? `/practice/cases/${encodeURIComponent(caseId)}` : q?.kind === "mcq" ? "/practice" : "/journey"}
						className="btn ghost sm"
					>
						{check ? "Back to the check" : set ? "Back to the timed set" : interview ? "Back to the interview" : fromPractice || q?.kind === "mcq" ? "Back to Practice" : caseId ? "Back to the case room" : "Back to My Journey"} <span className="arrow">↗</span>
					</Link>
				</div>
				{error && <Note alert>{error}</Note>}
				{check && <Note>Part of a check: your next full submit is its answer. Run it in the editor as often as you like first.</Note>}
				{interview && <Note>Part of a mock interview: submit it here, then go back to the interview’s tab and press “I’ve submitted it”. The best submission stands.</Note>}
				{q?.story && <StoryStrip q={q} storyCase={storyCase} hints={hints?.id === q.id ? hints.hints : null} onHints={(h) => setHints({ id: q.id, hints: h })} />}
				{q?.kind === "mcq" && q.review && <McqReviewCard q={q} review={q.review} />}
				{q && q.kind !== "mcq" && (
					<WideContext.Provider value={wide}>
					<StoryContext.Provider value={loadCase}>
					<CheckContext.Provider value={check}>
					<div className={`work-grid ${editorTask ? "is-editor" : ""}`}>
						<Box title="Task" className="work-task">
							<div className="practice-question work-statement">
								<Markdown>{q.statement_md}</Markdown>
							</div>
						</Box>
						<div className="work-side">{q.kind === "written" ? <WrittenBox q={q} /> : q.software === "notebook" ? <NotebookBox q={q} /> : editorTask ? <CodeBox q={q} /> : <SubmitBox q={q} />}</div>
					</div>
					<div ref={setWide} className="sim-slot" />
					</CheckContext.Provider>
					</StoryContext.Provider>
					</WideContext.Provider>
				)}
			</div>
		</div>
	);
}

/** Where a graded simulation's view goes: under the task, full width (the side column is too narrow for it). */
const WideContext = createContext<HTMLDivElement | null>(null);

/** Reloads the story case after a graded submit, so a solved chapter shows its clue and the way on. */
const StoryContext = createContext<() => void>(() => undefined);

/** A story chapter's place in its case: the chapters as dots, its hints (one more on request), and, once solved,
 * the clue and the next chapter. The case room (pages/case-room) is the same chapter in the case's own look. */
function StoryStrip({ q, storyCase, hints, onHints }: { q: QuestionDetail; storyCase: StoryCase | null; hints: StoryHints | null; onHints(h: StoryHints): void }) {
	const story = q.story!;
	const board = `/practice/cases/${encodeURIComponent(story.case_id)}`;
	if (!story.chapter) {
		return (
			<Note>
				A debrief from <Link to={board} className="link">{story.case_title}</Link>
				{story.after_chapter ? `, after case file ${story.after_chapter}` : ""}: explain in your own words what the queries showed.
			</Note>
		);
	}
	const me = storyCase?.chapters.find((c) => c.id === q.id);
	const next = storyCase?.next && storyCase.next !== q.id ? storyCase.next : null;
	const room = `${board}/ch-${story.chapter}`;
	return (
		<section className="card story-strip">
			<div className="spaced">
				<div>
					<span className="pill">CASE FILE {String(story.chapter).padStart(2, "0")} OF {String(story.chapters ?? 0).padStart(2, "0")}</span>{" "}
					<Link to={board} className="link">
						{story.case_title}
					</Link>{" "}
					<Link to={room} className="link tiny">
						Open it in the case room ↗
					</Link>
				</div>
				{storyCase && (
					<ol className="story-dots" aria-label="Chapters">
						{storyCase.chapters.map((c) => (
							<li key={c.id} className={`is-${c.state}${c.id === q.id ? " is-here" : ""}`}>
								<Link to={`/practice/q/${encodeURIComponent(c.id)}`} title={`Case file ${c.chapter}: ${c.state === "solved" ? "solved" : c.state === "tried" ? "tried" : "not started"}`}>
									{c.chapter}
								</Link>
							</li>
						))}
					</ol>
				)}
			</div>
			{me?.state === "solved" && (
				<div className="story-solved">
					<p>
						<b>Solved.</b> {me.clue}
					</p>
					{storyCase?.closed ? (
						<Link to={`${board}/verdict`} className="btn sm">
							Case closed: the verdict <span className="arrow">↗</span>
						</Link>
					) : (
						next && (
							<Link to={`/practice/q/${encodeURIComponent(next)}`} className="btn sm">
								Next case file <span className="arrow">↗</span>
							</Link>
						)
					)}
				</div>
			)}
			{hints && hints.total > 0 && <StoryHintsView q={q} hints={hints} solved={me?.state === "solved"} onHints={onHints} />}
		</section>
	);
}

/** A story chapter's hints: those revealed so far, and a button for the next. Before the chapter is solved each
 * one lowers its case score (docs/assessment/sql-game/sql-case-room.md). */
function StoryHintsView({ q, hints, solved, onHints }: { q: QuestionDetail; hints: StoryHints; solved: boolean; onHints(h: StoryHints): void }) {
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);
	const reveal = () => {
		setBusy(true);
		setError(null);
		learnApi
			.revealHint(q.id)
			.then(onHints, (e: Error) => setError(e.message))
			.finally(() => setBusy(false));
	};
	return (
		<div className="story-help">
			{hints.shown.map((h, i) => (
				<p key={i}>
					<b>
						Hint {i + 1} of {hints.total}:
					</b>{" "}
					{h}
				</p>
			))}
			{hints.shown.length < hints.total && (
				<button type="button" className="link tiny" onClick={reveal} disabled={busy} style={{ alignSelf: "flex-start" }}>
					{busy ? "Revealing…" : `Show hint ${hints.shown.length + 1} of ${hints.total}${solved ? "" : " (costs 20 of this chapter’s case points)"}`}
				</button>
			)}
			{error && <span className="tiny">{error}</span>}
		</div>
	);
}

/** After a story chapter's run or submit that didn't match: what differs on the sample, and the known mistake it is. */
function StoryHelpView({ help }: { help: StoryHelp }) {
	if (!help.diagnosis && !help.nudge) return null;
	return (
		<div className="story-help">
			{help.nudge && (
				<p>
					<b>A known slip:</b> {help.nudge}.
				</p>
			)}
			{help.diagnosis && <p>{help.diagnosis}</p>}
			{help.hints && help.hints.shown.length < help.hints.total && <p className="tiny muted">Stuck? The hints are at the top of the page, one at a time.</p>}
		</div>
	);
}

/** The check this task was opened from (`?check=`): a full submit becomes that check's answer (rung 3). */
const CheckContext = createContext<number | null>(null);

/** Sends work to the grader and follows it until it is graded (lib/attempt.ts). */
function useAttempt() {
	const check = useContext(CheckContext);
	const refreshStory = useContext(StoryContext);
	const { attempt, error, start, busy } = useGraderAttempt({
		// a full submit from a check becomes that check's answer; the task page still shows the result
		afterSend: (id, run) => (check && !run ? learnApi.submitCheck(check, id) : Promise.resolve()),
		onGraded: (_a, run) => {
			if (!run) refreshStory(); // a solved story chapter reveals its clue
		},
	});
	return { attempt, error, start, busy };
}




// ── Code and SQL: editor, run on the samples, submit ─────────────────────────

function CodeBox({ q }: { q: QuestionDetail }) {
	const isSql = q.software === "sql";
	const languages = (q.languages ?? []) as Language[];
	const [language, setLanguage] = useState<Language>(() => startLanguage(q.languages));
	const slot = isSql ? "sql" : language;
	// One saved draft per language. Drafts saved before Python existed used the bare question key.
	const storageKey = `lb_code:${q.id}:${slot}`;
	const [code, setCode] = useState<string>(() => loadDraft(q.id, slot));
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
		setCode(loadDraft(q.id, next));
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
			<Box title="Code">
				<Note>Grading isn’t available right now: {g?.reason ?? "the grader is not configured"}.</Note>
			</Box>
		);
	}
	const file = isSql ? "query.sql" : LANGUAGE_LABEL[language].file;
	const note = isSql ? "DuckDB · saved in this browser" : `${LANGUAGE_LABEL[language].note} · saved in this browser`;
	return (
		<>
			{isSql && <FilesPanel q={q} title="Sample data" />}
			<section className="card work-editor">
				<div className="work-editor-head">
					<div className="row">
						{languages.length > 1 && (
							<div role="radiogroup" aria-label="Language" className="work-switch">
								{languages.map((l) => (
									<button key={l} type="button" role="radio" aria-checked={l === language} onClick={() => pick(l)}>
										{LANGUAGE_LABEL[l].name}
									</button>
								))}
							</div>
						)}
						<h2>{file}</h2>
					</div>
					<div className="row">
						<span className="muted tiny max-sm:hidden">{note}</span>
						<button type="button" onClick={reset} title="Start again from the template" aria-label="Reset the code" className="work-icon">
							<RotateCcw size={13} />
						</button>
					</div>
				</div>
				<div className={isSql ? "h-[18rem]" : "h-[28rem]"}>
					<Suspense fallback={<p className="nb-wait">Loading the editor…</p>}>
						<CodeEditor docKey={`${q.id}:${slot}:${docKey}`} value={code} onChange={change} onRun={run} language={slot} />
					</Suspense>
				</div>
				<RunBar busy={busy} run={run} submit={submit} runLabel={isSql ? "Run on sample" : "Run samples"} runNote={isSql ? "runs the query on the sample data only" : "checks the sample tests only"} />
			</section>
			{error && <Note alert>{error}</Note>}
			{attempt && <ResultPanel attempt={attempt} />}
			<button type="button" onClick={() => setUpload(!upload)} className="link work-upload-toggle">
				{upload ? "Hide the upload" : `Or upload a ${isSql ? ".sql" : (g.formats ?? []).join(" or ")} file instead`}
			</button>
			{upload && <SubmitBox q={q} />}
		</>
	);
}

function RunBar({ busy, run, submit, runLabel, runNote }: { busy: boolean; run(): void; submit(): void; runLabel: string; runNote: string }) {
	return (
		<div className="work-runbar">
			<p className="muted">
				<b>Run</b> {runNote} and doesn’t count.
				<br />
				<b>Submit</b> is marked and counts as evidence.
			</p>
			<div className="row">
				<button type="button" disabled={busy} onClick={run} title="Ctrl/⌘ + Enter" className="btn ghost sm">
					<Play size={13} /> {runLabel}
				</button>
				<button type="button" disabled={busy} onClick={submit} className="btn sm">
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
		<Box title={title}>
			<ul className="work-files">
				{files.map((f) => (
					<li key={f.name}>
						<a href={learnApi.fileUrl(q.id, f.name)} className="btn ghost sm">
							<Download size={13} /> {f.name}
						</a>
					</li>
				))}
			</ul>
		</Box>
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
			<Box title="Notebook">
				<Note>Grading isn’t available right now: {g?.reason ?? "the grader is not configured"}.</Note>
			</Box>
		);
	}
	const results = attempt?.status !== "pending" ? (attempt?.result?.visual?.cells ?? []) : [];
	return (
		<>
			<FilesPanel q={q} title="Data files" />
			<section className="card work-editor">
				<div className="work-editor-head">
					<h2>notebook.ipynb</h2>
					<div className="row">
						<span className="muted tiny max-sm:hidden">Python 3.12 · pandas · saved in this browser</span>
						<input ref={fileInput} type="file" accept=".ipynb" className="hidden" onChange={(e) => void open(e.target.files?.[0])} />
						<button type="button" onClick={() => fileInput.current?.click()} title="Open an .ipynb file" aria-label="Open an .ipynb file" className="work-icon">
							<FolderOpen size={13} />
						</button>
						<button type="button" onClick={download} title="Download as .ipynb" aria-label="Download as .ipynb" className="work-icon">
							<Download size={13} />
						</button>
						<button type="button" onClick={reset} title="Start again from the starting cells" aria-label="Reset the notebook" className="work-icon">
							<RotateCcw size={13} />
						</button>
					</div>
				</div>
				<NotebookCells id={q.id} cells={cells} docKey={docKey} results={results} onEdit={edit} onAdd={add} onRemove={remove} onRun={run} />
				<RunBar busy={busy} run={run} submit={submit} runLabel="Run all" runNote="runs every cell and shows the output" />
			</section>
			{(error || loadError) && <Note alert>{error ?? loadError}</Note>}
			{attempt && <ResultPanel attempt={attempt} />}
		</>
	);
}

// ── Results ──────────────────────────────────────────────────────────────────

function TestRow({ t }: { t: NonNullable<NonNullable<NonNullable<AttemptView["result"]>["visual"]>["tests"]>[number] }) {
	const [open, setOpen] = useState(t.verdict !== "accepted");
	const hasData = t.input !== undefined || t.expected !== undefined || t.actual !== undefined;
	return (
		<li className="work-row">
			<button type="button" onClick={() => setOpen(!open)} disabled={!hasData} className="work-row-head">
				<b>
					{t.group} {t.id}
				</b>
				<span className="row">
					{t.time_ms !== undefined && <span className="muted">{t.time_ms} ms</span>}
					<Tag tone={VERDICT_TONE[t.verdict] ?? "alert"}>{t.verdict.replace("_", " ")}</Tag>
				</span>
			</button>
			{open && hasData && (
				<div className="work-row-body">
					{(["input", "expected", "actual"] as const).map((k) => (
						<div key={k}>
							<p className="caption">{k === "actual" ? "your output" : k}</p>
							<pre className="work-pre">{t[k] ?? "—"}</pre>
						</div>
					))}
					{t.note && <p className="muted work-row-note">{t.note}</p>}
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
			<p className="caption">
				{label} · {table.total} row{table.total === 1 ? "" : "s"}
			</p>
			<div className="work-table">
				<table>
					<thead>
						<tr>
							{table.columns.map((c) => (
								<th key={c}>{c}</th>
							))}
						</tr>
					</thead>
					<tbody>
						{table.rows.map((r, i) => (
							<tr key={i}>
								{r.map((v, j) => (
									<td key={j}>{cellText(v)}</td>
								))}
							</tr>
						))}
					</tbody>
				</table>
			</div>
			{table.total > table.rows.length && <p className="muted tiny">First {table.rows.length} shown.</p>}
		</div>
	);
}

function SqlDatasetView({ d }: { d: SqlDataset }) {
	return (
		<li className="work-row work-dataset">
			<div className="spaced">
				<b>{d.group} data</b>
				<span className="row">
					{d.time_ms !== undefined && <span className="muted">{d.time_ms} ms</span>}
					<Tag tone={VERDICT_TONE[d.verdict] ?? "alert"}>{d.verdict === "error" ? "error" : d.verdict.replace("_", " ")}</Tag>
				</span>
			</div>
			{d.error && <pre className="work-pre is-dark">{d.error}</pre>}
			{d.note && <p className="muted">{d.note}</p>}
			{d.visible && (d.actual || d.expected) && (
				<div className="work-pair">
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
			<Box title={attempt.run ? "Running" : "Grading"}>
				<Note>{STAGE[attempt.stage ?? ""] ?? "Working"}…</Note>
			</Box>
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
	if (visual?.kind === "tests" && tests.length > 0) runChip = <Tag tone={passed === tests.length ? "done" : "alert"}>{passed}/{tests.length} samples pass</Tag>;
	if (visual?.kind === "sql" && datasets[0]) runChip = <Tag tone={datasets[0].verdict === "accepted" ? "done" : "alert"}>{datasets[0].verdict === "accepted" ? "matches the sample" : "doesn’t match yet"}</Tag>;
	if (visual?.kind === "notebook") runChip = <Tag tone={visual.completed ? "done" : "alert"}>{visual.completed ? "ran to the end" : "stopped with an error"}</Tag>;
	const aside = attempt.run ? runChip : report && <Tag tone={report.percentage >= 70 ? "done" : "alert"}>{Math.round(report.percentage)}%</Tag>;

	if (attempt.status === "failed") {
		return (
			<Box title={title}>
				<Note alert>The run failed: {res?.error?.message ?? "the grader could not finish"}. Check the format and try again.</Note>
			</Box>
		);
	}
	return (
		<Box title={title} aside={aside}>
			<div className="work-result">
				{compiler && !compiler.compiled && (
					<div>
						<p className="work-alert">{python ? "There’s a syntax error" : "It didn’t compile"}</p>
						<pre className="work-pre is-dark">{compiler.diagnostics}</pre>
					</div>
				)}
				{compiler?.compiled && warnings && (
					<details>
						<summary className="muted">Compiler warnings</summary>
						<pre className="work-pre">{warnings}</pre>
					</details>
				)}
				{!attempt.run && report && (
					<>
						<ScoreSummary report={report} />
						<CriteriaList criteria={report.criteria} />
					</>
				)}
				{datasets.length > 0 && (
					<ul className="work-rows">
						{datasets.map((d) => (
							<SqlDatasetView key={d.group} d={d} />
						))}
					</ul>
				)}
				{visual?.kind === "notebook" && <p className="muted">Each cell’s output is shown under it.</p>}
				{attempt.run ? (
					tests.length > 0 && (
						<ul className="work-rows">
							{tests.map((t) => (
								<TestRow key={`${t.group}-${t.id}`} t={t} />
							))}
						</ul>
					)
				) : (
					tests.length > 0 && (
						<div className="work-tags">
							{tests.map((t) => (
								<Tag key={`${t.group}-${t.id}`} tone={VERDICT_TONE[t.verdict] ?? "alert"}>
									{t.group} {t.verdict.replace("_", " ")}
								</Tag>
							))}
						</div>
					)
				)}
				{res?.feedback?.overall && <p>{res.feedback.overall}</p>}
				{attempt.story_help && <StoryHelpView help={attempt.story_help} />}
				<p className="muted tiny">
					{attempt.run ? "Not counted. Submit when it’s ready." : attempt.counted === false ? `${attempt.why ?? "Saved as practice"}.` : "Saved as evidence for this topic: the first full submit of a task is the one that counts."}
				</p>
			</div>
		</Box>
	);
}

// ── Other practicals: upload a file ──────────────────────────────────────────

// What a hands-on task's upload is, in the student's words; the grader's formats are lower-case
const UPLOAD_WHAT: Record<string, string> = { dwsim: "your flowsheet", freecad: "your model", openfoam: "your case" };
const FORMAT_LABEL: Record<string, string> = { ".fcstd": ".FCStd", ".dwxmz": ".dwxmz", ".dwxml": ".dwxml", ".zip": ".zip" };
const fileSize = (n: number) => (n < 1024 * 1024 ? `${Math.max(1, Math.round(n / 1024))} KB` : `${(n / 1024 / 1024).toFixed(1)} MB`);

function SubmitBox({ q }: { q: QuestionDetail }) {
	const [file, setFile] = useState<File | null>(null);
	const [over, setOver] = useState(false);
	const [problem, setProblem] = useState<string | null>(null);
	const input = useRef<HTMLInputElement>(null);
	const { attempt, error, start, busy } = useAttempt();
	const wide = useContext(WideContext);
	const sim = simVisual(attempt?.result?.visual);
	const g = q.grader;

	if (!g?.available) {
		return (
			<Box title="Submit">
				<Note>Grading isn’t available right now: {g?.reason ?? "the grader is not configured"}.</Note>
			</Box>
		);
	}
	const formats = g.formats ?? [];
	const shown = formats.map((f) => FORMAT_LABEL[f] ?? f).join(" or ");
	const maxMb = g.max_size_mb ?? null;
	// checked here so a wrong file is named at once (the grader checks again)
	const take = (f: File | undefined) => {
		if (!f) return;
		const name = f.name.toLowerCase();
		if (formats.length && !formats.some((ext) => name.endsWith(ext.toLowerCase()))) return setProblem(`“${f.name}” isn’t a ${shown} file.`);
		if (maxMb && f.size > maxMb * 1024 * 1024) return setProblem(`“${f.name}” is ${fileSize(f.size)}: the most is ${maxMb} MB.`);
		setProblem(null);
		setFile(f);
	};
	const choose = () => input.current?.click();
	return (
		<>
			{(g.files?.length ?? 0) > 0 && (
				<Box title="Files">
					<ul className="work-files">
						{g.files!.map((f) => (
							<li key={f.name}>
								<a href={learnApi.fileUrl(q.id, f.name)} className="btn ghost sm">
									<Download size={13} /> {f.name}
								</a>
							</li>
						))}
					</ul>
				</Box>
			)}
			<Box title="Submit your work">
				<div className="work-form">
					{/* the button inside is the keyboard way in; the box around it is a bigger target to click, and the drop zone */}
					<div
						className={`work-drop ${over ? "is-over" : ""} ${file ? "has-file" : ""}`}
						onClick={file || busy ? undefined : choose}
						onDragOver={(e) => {
							e.preventDefault();
							setOver(true);
						}}
						onDragLeave={() => setOver(false)}
						onDrop={(e) => {
							e.preventDefault();
							setOver(false);
							if (!busy) take(e.dataTransfer.files[0]);
						}}
					>
						<input
							ref={input}
							type="file"
							accept={formats.join(",")}
							hidden
							onChange={(e) => {
								take(e.target.files?.[0]);
								e.target.value = ""; // the same file can be chosen again after removing it
							}}
						/>
						<span className="work-drop-icon" aria-hidden="true">
							{file ? <FileText size={18} /> : <Upload size={18} />}
						</span>
						{file ? (
							<span className="work-drop-text">
								<b title={file.name}>{file.name}</b>
								<small>{fileSize(file.size)}</small>
							</span>
						) : (
							<span className="work-drop-text">
								<b className="wrap">{over ? "Drop it to upload" : `Upload ${UPLOAD_WHAT[q.software] ?? "your file"}`}</b>
								<small>
									{shown || "Any file"}
									{maxMb ? `, up to ${maxMb} MB` : ""}. You can also drop it here.
								</small>
							</span>
						)}
						{file ? (
							// keyed: a different button, not the same one changing colour
							<button key="remove" type="button" className="btn ghost sm" disabled={busy} onClick={() => setFile(null)}>
								<X size={13} /> Remove
							</button>
						) : (
							<button
								key="choose"
								type="button"
								className="btn sm"
								onClick={(e) => {
									e.stopPropagation(); // the box would open the picker a second time
									choose();
								}}
							>
								<FolderOpen size={13} /> Choose a file
							</button>
						)}
					</div>
					{problem && (
						<p className="work-drop-problem" role="alert">
							{problem}
						</p>
					)}
					{file && (
						<button type="button" disabled={busy} onClick={() => void start(() => learnApi.submit(q.id, file), false)} className="btn">
							<Send size={14} /> {busy ? "Grading…" : "Submit for grading"}
						</button>
					)}
					{error && <Note alert>{error}</Note>}
				</div>
			</Box>
			{attempt && <ResultPanel attempt={attempt} />}
			{wide && attempt?.status === "graded" && sim && createPortal(<SimVisualView visual={sim} attemptId={attempt.id} />, wide)}
			{g.rubric && g.rubric.length > 0 && (
				<Box title="How it’s marked">
					<ul className="work-marks">
						{g.rubric.map((r) => (
							<li key={r.id}>
								<span>{r.label}</span>
								<b>{r.marks}</b>
							</li>
						))}
					</ul>
				</Box>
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
	const typing = useTypingSignals();

	const send = async () => {
		setBusy(true);
		setError(null);
		try {
			setGrade(await learnApi.written(q.id, text, typing.signals(text)));
		} catch (e) {
			setError(e instanceof Error ? e.message : "Could not grade");
		} finally {
			setBusy(false);
		}
	};

	if (!q.grader?.available) {
		return (
			<Box title="Your answer">
				<Note>Written answers are graded by the AI against the rubric, and it isn’t configured. You can still practise using the rubric in the task.</Note>
			</Box>
		);
	}
	return (
		<>
			<Box title="Your answer">
				<div className="work-form">
					<textarea
						value={text}
						onPaste={typing.onPaste}
						onChange={(e) => {
							typing.onInput(text.length, e.target.value.length);
							setText(e.target.value);
						}}
						rows={10}
						className="work-textarea"
						placeholder="Write what you would say…"
					/>
					<button type="button" disabled={busy || text.trim().length < 20} onClick={() => void send()} className="btn sm">
						{busy ? "Grading…" : "Get feedback"}
					</button>
					{error && <Note alert>{error}</Note>}
				</div>
			</Box>
			{grade && (
				<Box title="Feedback" aside={<Tag tone={grade.score >= passMark("written") ? "done" : "alert"}>{Math.round(grade.score * 100)}%</Tag>}>
					<div className="work-result">
						<p>{grade.feedback}</p>
						<ul className="work-criteria">
							{grade.criteria.map((c) => (
								<li key={c.criterion}>
									<Tag tone={c.met === "yes" ? "done" : c.met === "partly" ? "faint" : "alert"}>{c.met}</Tag> <b>{c.criterion}</b> <span className="muted">{c.comment}</span>
								</li>
							))}
						</ul>
						<p className="muted tiny">
							Graded by the AI against this task’s marking guide: it ticks each point and quotes your answer, and the points are counted from that.{" "}
							{grade.counted === false ? `${grade.why ?? "Saved as practice"}.` : "Saved as evidence."}
						</p>
					</div>
				</Box>
			)}
		</>
	);
}

/**
 * A quiz question the student has met, opened from the Practice page: their answers, the right one and why. They can
 * answer it again; that is practice and never counts (it is a repeat), so the checks lose nothing.
 */
function McqReviewCard({ q, review: first }: { q: QuestionDetail; review: McqReview }) {
	const [review, setReview] = useState(first);
	const [again, setAgain] = useState(false);
	const [picked, setPicked] = useState<string | null>(null);
	const [result, setResult] = useState<Graded | null>(null);
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);
	const shown = useRef(0); // when "Answer again" showed the options, so a rushed pick is marked as one

	const start = () => {
		setAgain(true);
		setPicked(null);
		setResult(null);
		setError(null);
		shown.current = performance.now();
	};
	const send = async () => {
		if (!picked) return;
		setBusy(true);
		try {
			const r = await learnApi.answerMcq(q.id, picked, Math.round(performance.now() - shown.current));
			setResult(r);
			setReview(r.review);
			setAgain(false);
		} catch (e) {
			setError(e instanceof Error ? e.message : "Couldn’t save the answer");
		} finally {
			setBusy(false);
		}
	};

	const last = review.answers[review.answers.length - 1];
	const chosen = result ? picked : (last?.option_id ?? null);
	const right = chosen === review.correct_option_id;
	const answered = review.answers.length;
	return (
		<div className="work-grid">
			<Box title="Question" className="work-task">
				<div className="practice-question work-statement">
					<Markdown>{q.statement_md}</Markdown>
				</div>
				<div role={again ? "radiogroup" : undefined} aria-label={again ? "Answers" : undefined} style={{ marginTop: 14 }}>
					{q.options.map((o) =>
						again ? (
							<button key={o.id} type="button" role="radio" aria-checked={picked === o.id} disabled={busy} className={`question-option ${picked === o.id ? "selected" : ""}`} onClick={() => setPicked(o.id)}>
								<span className="option-letter">{o.id}</span>
								<OptionText text={o.text} />
							</button>
						) : (
							<div key={o.id} className={`question-option ${o.id === review.correct_option_id ? "is-right" : o.id === chosen ? "is-wrong" : "is-faded"}`}>
								<span className="option-letter">{o.id}</span>
								<OptionText text={o.text} />
								{o.id === review.correct_option_id ? <small className="practice-review-tag">Right answer</small> : o.id === chosen ? <small className="practice-review-tag">{result ? "Your answer now" : "Your last answer"}</small> : null}
							</div>
						),
					)}
				</div>
			</Box>
			<div className="work-side">
				<Box title={again ? "Answer again" : result ? (result.correct ? "Right this time" : "Not quite") : "Your answers"}>
					{again ? (
						<>
							<p className="practice-note" style={{ marginTop: 0 }}>
								Pick an answer. This is practice: you’ve met this question before, so it doesn’t change your mastery.
							</p>
							<div className="row" style={{ marginTop: 12 }}>
								<button type="button" className="btn sm" disabled={!picked || busy} onClick={() => void send()}>
									{busy ? "Checking…" : "Check"} <span className="arrow">↗</span>
								</button>
								<button type="button" className="link" disabled={busy} onClick={() => setAgain(false)}>
									Cancel
								</button>
							</div>
						</>
					) : (
						<>
							{answered ? (
								<ul className="lib-answers">
									{review.answers.map((a, i) => (
										<li key={i}>
											<span className={`check ${a.correct ? "is-right" : "is-wrong"}`} aria-hidden>
												{a.correct ? "✓" : "✗"}
											</span>
											{a.option_id}, {a.correct ? "right" : "wrong"}
											<span className="muted"> · {a.counted ? "counted" : "practice"} · {new Date(a.at).toLocaleDateString(undefined, { day: "numeric", month: "short" })}</span>
										</li>
									))}
								</ul>
							) : (
								<p className="practice-note" style={{ marginTop: 0 }}>
									You saw this question as a worked example, so an answer to it is practice.
								</p>
							)}
							{(review.explanation || result) && (
								<div className={`practice-feedback ${right ? "is-right" : "is-wrong"}`}>
									<strong>{right ? "Why it’s right" : `The answer is ${review.correct_option_id}`}</strong>
									{review.explanation && <Markdown>{review.explanation}</Markdown>}
								</div>
							)}
							<div className="row" style={{ marginTop: 14 }}>
								<button type="button" className="btn ghost sm" onClick={start}>
									Answer again <span className="arrow">↗</span>
								</button>
								<Link to={`/practice/quiz/${encodeURIComponent(q.topic_id)}`} className="link">
									Take a check on this topic
								</Link>
							</div>
						</>
					)}
					{error && <Note alert>{error}</Note>}
				</Box>
			</div>
		</div>
	);
}
