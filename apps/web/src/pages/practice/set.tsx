/**
 * A timed set: a coding mock, a mock-interview set or a timed quiz (docs/personalisation, "Ready for the goal").
 * A quiz is answered here, one question at a time, and shows its marks only at the end. A set of tasks lists
 * them: each opens on its usual page, and what is submitted before the clock stops is the set's result.
 * In the quiz page's look (styles/fork-page.css, styles/practice.css).
 */
import { OptionText } from "@/components/option-text";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router";
import { Breadcrumb } from "@/components/breadcrumb";
import { PRACTICE } from "@/lib/crumbs";
import { Markdown } from "@/components/markdown";
import { learnApi, passMark, type Question, type SetView } from "@/lib/learn";

const two = (n: number) => String(n).padStart(2, "0");
const clock = (s: number) => `${two(Math.floor(s / 60))}:${two(s % 60)}`;

export default function SetPage() {
	const { setId = "" } = useParams();
	const id = Number(setId);
	const [view, setView] = useState<SetView | null>(null);
	const [left, setLeft] = useState(0);
	const [error, setError] = useState<string | null>(null);
	const [busy, setBusy] = useState(false);
	const left0 = useRef(0); // seconds left at the last load, and when that was
	const loadedAt = useRef(0);

	const load = useCallback(async () => {
		try {
			const v = await learnApi.set(id);
			left0.current = v.seconds_left;
			loadedAt.current = Date.now();
			setView(v);
			setLeft(v.seconds_left);
		} catch (e) {
			setError(e instanceof Error ? e.message : "Couldn’t load the set");
		}
	}, [id]);

	// The clock runs here between loads; the server decides when the set is really over. It is asked again
	// every 20 seconds, every 4 while a task is being graded, and once when the clock reaches zero.
	const running = !view || !view.finished;
	const grading = Boolean(view?.grading);
	useEffect(() => {
		if (!running) return;
		let asked = 0;
		const tick = setInterval(() => {
			const now = Date.now();
			const s = loadedAt.current ? Math.max(0, left0.current - Math.floor((now - loadedAt.current) / 1000)) : 0;
			if (loadedAt.current) setLeft(s);
			if (!loadedAt.current || now - Math.max(asked, loadedAt.current) >= (grading || s === 0 ? 4000 : 20000)) {
				asked = now;
				void load();
			}
		}, 1000);
		return () => clearInterval(tick);
	}, [running, grading, load]);

	const handIn = async () => {
		if (!view || !window.confirm("Hand in now? Anything not answered counts as zero.")) return;
		setBusy(true);
		try {
			setView(await learnApi.finishSet(view.id));
		} catch (e) {
			setError(e instanceof Error ? e.message : "Couldn’t hand in");
		} finally {
			setBusy(false);
		}
	};

	const quiz = Boolean(view && (view.questions.length > 0 || view.review));
	return (
		<div className="fork-container">
			<div className="fork-page practice-page">
				<div className="view-header">
					<div>
						{/* timed sets start from Mastery's overview */}
						<Breadcrumb items={[PRACTICE, { label: "Timed sets", to: "/mastery" }, ...(view ? [{ label: view.ref_name }] : [])]} />
						<h1 className="h1">{view ? view.title : "Loading…"}</h1>
						{view && (
							<p className="sub" style={{ margin: "4px 0 8px" }}>
								{view.finished ? "This set is closed. Its result counts as evidence for your goal." : `${view.minutes} minutes. A pass is ${view.bar}. Only questions you have never met are in it.`}
							</p>
						)}
					</div>
					<Link to="/mastery" className="btn ghost sm">
						Back to Mastery <span className="arrow">↗</span>
					</Link>
				</div>
				{error && (
					<p className="practice-note" role="alert">
						{error}
					</p>
				)}
				{view && view.finished && <Finished view={view} />}
				{view && !view.finished && (
					<div className="lesson-panel">
						{quiz ? <QuizRun view={view} reload={load} /> : <TaskList view={view} />}
						<div className="card practice-steps">
							<div className="caption">Time left</div>
							<h3 className="set-clock" aria-live="off">
								{view.grading && left === 0 ? "Grading…" : clock(left)}
							</h3>
							{view.items.map((item, i) => (
								<div className="listline" key={item.question_id}>
									{item.status === "open" ? <span className="opencheck">{two(i + 1)}</span> : <span className="check">{item.status === "grading" ? "…" : "✓"}</span>}
									<div>
										<b>{quiz ? `Question ${i + 1}` : item.title.split(" · ")[0]}</b>
										<div className="tiny muted">{item.status === "open" ? item.topic : item.status === "grading" ? "Being graded" : quiz ? "Saved" : "Submitted"}</div>
									</div>
								</div>
							))}
							<button type="button" className="btn sm" style={{ marginTop: 14 }} disabled={busy} onClick={() => void handIn()}>
								Hand in
							</button>
							<p className="annot">The clock keeps running if you leave this page. A set cannot be paused.</p>
						</div>
					</div>
				)}
			</div>
		</div>
	);
}

/** A set of tasks: each is answered on its own page; submissions made before the clock stops count. */
function TaskList({ view }: { view: SetView }) {
	return (
		<div className="card practice-card">
			<div className="spaced">
				<span className="pill">{`${two(view.items.length)} TASKS`}</span>
				<span className="muted tiny">Open each task, submit it, and come back here</span>
			</div>
			{view.items.map((item, i) => (
				<div className="listline set-task" key={item.question_id}>
					<span className="opencheck">{two(i + 1)}</span>
					<div>
						<b>{item.title}</b>
						<div className="tiny muted">
							{item.topic} · {item.status === "open" ? "not submitted yet" : item.status === "grading" ? "being graded" : `submitted: ${Math.round((item.score ?? 0) * 100)}%`}
						</div>
					</div>
					<Link to={`/practice/q/${encodeURIComponent(item.question_id)}?set=${view.id}`} className="btn ghost sm">
						{item.status === "open" ? "Open task" : "Open again"} <span className="arrow">↗</span>
					</Link>
				</div>
			))}
			<p className="sub">A “Run” in the editor is not a submission. You may submit a task again inside the time: the best one stands.</p>
		</div>
	);
}

/** A timed quiz: one question at a time. Nothing is marked until the set is over. */
function QuizRun({ view, reload }: { view: SetView; reload: () => Promise<void> }) {
	const answered = new Set(view.items.filter((i) => i.status !== "open").map((i) => i.question_id));
	const open = view.questions.filter((q) => !answered.has(q.id));
	const q = open[0];
	if (!q) return <div className="card practice-card">Every question is answered. Closing the set…</div>;
	return <QuizQuestion key={q.id} view={view} q={q} number={view.questions.length - open.length + 1} last={open.length === 1} reload={reload} />;
}

function QuizQuestion({ view, q, number, last, reload }: { view: SetView; q: Question; number: number; last: boolean; reload: () => Promise<void> }) {
	const [picked, setPicked] = useState<string | null>(null);
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);
	// when this question was shown (the component is keyed by question): its answer's response time
	const shownAt = useRef(0);
	useEffect(() => {
		shownAt.current = performance.now();
	}, []);
	const save = async () => {
		if (!picked) return;
		setBusy(true);
		setError(null);
		try {
			await learnApi.answerSet(view.id, q.id, picked, Math.round(performance.now() - shownAt.current));
			await reload();
		} catch (e) {
			setError(e instanceof Error ? e.message : "Couldn’t save the answer");
		} finally {
			setBusy(false);
		}
	};
	return (
		<div className="card practice-card">
			<div className="spaced">
				<span className="pill">{`QUESTION ${two(number)} OF ${two(view.questions.length)}`}</span>
				<span className="muted tiny">Timed · marked at the end</span>
			</div>
			<div className="practice-question">
				<Markdown>{q.statement_md}</Markdown>
			</div>
			<div role="radiogroup" aria-label="Answers" style={{ marginTop: 14 }}>
				{q.options.map((o) => (
					<button key={o.id} type="button" role="radio" aria-checked={picked === o.id} className={`question-option ${picked === o.id ? "selected" : ""}`} onClick={() => setPicked(o.id)}>
						<span className="option-letter">{o.id}</span>
						<OptionText text={o.text} />
					</button>
				))}
			</div>
			{error && (
				<p className="practice-note" role="alert">
					{error}
				</p>
			)}
			<div className="spaced" style={{ marginTop: 23 }}>
				<span className="muted small">An answer cannot be changed once saved.</span>
				<button type="button" className="btn" disabled={!picked || busy} onClick={() => void save()}>
					{busy ? "Saving…" : last ? "Save and finish" : "Save and next"} <span aria-hidden>↗</span>
				</button>
			</div>
		</div>
	);
}

function Finished({ view }: { view: SetView }) {
	const r = view.result;
	const done = view.items.filter((i) => i.score !== null).length;
	return (
		<>
			<div className="grid3">
				<div className="card">
					<div className="caption">Result</div>
					<div className="stat">{r?.passed ? "Passed" : "Not yet"}</div>
					<div className="annot">A pass is {view.bar}</div>
				</div>
				<div className="card soft">
					<div className="caption">Score</div>
					<div className="stat">{Math.round((r?.score ?? 0) * 100)}%</div>
					<div className="annot">{r?.summary}</div>
				</div>
				<div className="card lav">
					<div className="caption">Answered</div>
					<div className="stat">{`${two(done)}/${two(view.items.length)}`}</div>
					<div className="annot">Inside {view.minutes} minutes</div>
				</div>
			</div>
			<div className="card practice-card" style={{ marginTop: 18 }}>
				{view.review
					? view.review.map((a, i) => (
							<div className="listline set-task" key={a.question_id}>
								<span className={`check ${a.correct ? "is-right" : "is-wrong"}`}>{a.correct ? "✓" : "✕"}</span>
								<div>
									<div className="practice-question set-review">
										<Markdown>{a.prompt}</Markdown>
									</div>
									<div className="tiny muted">
										{`Question ${i + 1} · `}
										{a.chosen ? `you chose ${a.chosen}` : "not answered"}
										{!a.correct && ` · the answer is ${a.answer}: ${a.options.find((o) => o.id === a.answer)?.text ?? ""}`}
									</div>
									{a.why && <div className="tiny muted">{a.why}</div>}
								</div>
							</div>
						))
					: view.items.map((item, i) => (
							<div className="listline set-task" key={item.question_id}>
								<span className={`check ${item.score !== null && item.score >= (item.kind === "mcq" ? 1 : passMark(item.kind)) ? "is-right" : "is-wrong"}`}>{two(i + 1)}</span>
								<div>
									<b>{item.title}</b>
									<div className="tiny muted">
										{item.topic} · {item.score === null ? "not submitted" : `${Math.round(item.score * 100)}%`}
									</div>
								</div>
								<Link to={`/practice/q/${encodeURIComponent(item.question_id)}`} className="btn ghost sm">
									Open task <span className="arrow">↗</span>
								</Link>
							</div>
						))}
			</div>
			<div className="row" style={{ marginTop: 18 }}>
				<Link to="/mastery" className="btn">
					See what it changed <span className="arrow">↗</span>
				</Link>
			</div>
		</>
	);
}
