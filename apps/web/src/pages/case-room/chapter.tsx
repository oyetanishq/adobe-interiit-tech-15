/**
 * One case file in the room: the case note, the task, the SQL editor (test on the sample, or file it for grading
 * on the sample and the hidden records), the result, what went wrong, and once solved the clue it recovered.
 * Grading is the grader's, as on the task page (lib/attempt.ts); nothing here decides a mark.
 */
import { lazy, Suspense, useEffect, useState } from "react";
import { Link } from "react-router";
import { Markdown } from "@/components/markdown";
import { useGraderAttempt } from "@/lib/attempt";
import { draftKey, loadDraft, STAGE, store, TEMPLATES } from "@/lib/code-drafts";
import { learnApi, type AttemptView, type CaseRoom, type QuestionDetail, type RoomChapter, type SqlDataset } from "@/lib/learn";
import { ResultTable } from "./ui";
import { fmtTime, pad } from "./util";

const CodeEditor = lazy(() => import("@/components/code-editor"));

interface Feedback {
	cls: "" | "ok" | "warn" | "err" | "wait";
	title: string;
	body?: string | null;
	raw?: string | null;
	nudge?: string | null;
	stage?: string | null;
	cost?: boolean;
	shake?: boolean;
}

const sampleOf = (a: AttemptView | null): SqlDataset | undefined => a?.result?.visual?.datasets?.find((d) => d.group === "sample");

function feedbackOf(a: AttemptView | null, wasSolved: boolean): Feedback | null {
	if (!a) return null;
	if (a.status === "pending") return { cls: "wait", title: a.run ? "Testing it on the sample records" : "Filing it with the records room", stage: a.stage ? (STAGE[a.stage] ?? a.stage) : null };
	if (a.status === "failed") return { cls: "err", title: "The grader couldn't take it", body: a.result?.error?.message ?? a.detail ?? "Try again in a moment.", shake: true };
	const sample = sampleOf(a);
	const help = a.story_help;
	if (a.result?.error || sample?.verdict === "error")
		return { cls: "err", title: "The query did not run", body: sample?.note ? `${sample.note}.` : "Fix the query and run it again.", raw: sample?.error ?? a.result?.error?.message ?? null, cost: !a.run && !wasSolved, shake: true };
	if (a.run) {
		if (sample?.verdict === "accepted") return { cls: "ok", title: "It matches the sample", body: "Your result matches what the sample records should show. File it to close the case file: it is also checked on records you haven't seen." };
		return { cls: "warn", title: "Not what the records show", body: help?.diagnosis ?? "The result doesn't match the sample yet.", nudge: help?.nudge, shake: true };
	}
	if ((a.score ?? 0) >= 1) return { cls: "ok", title: "Correct: the records match the evidence", body: wasSolved ? "Same answer as before. Your score for this case file doesn't change." : "The clue is pinned to the evidence board." };
	const hidden = a.result?.visual?.datasets?.filter((d) => d.group !== "sample") ?? [];
	if (sample?.verdict === "accepted" && hidden.some((d) => d.verdict !== "accepted"))
		return {
			cls: "warn",
			title: "It holds on the sample, not on the hidden records",
			body: "Your query returns the right rows on the sample, but not on records from the same story that you haven't seen. It leans on something only the sample has: a value typed in, a boundary, an order.",
			cost: !wasSolved,
			shake: true,
		};
	return { cls: "warn", title: "Not quite", body: help?.diagnosis ?? "The result doesn't match yet.", nudge: help?.nudge, cost: !wasSolved, shake: true };
}

export function ChapterView({ room, ch, go, onGraded, reduce }: { room: CaseRoom; ch: RoomChapter; go(key: string): void; onGraded(): void; reduce: boolean }) {
	const [q, setQ] = useState<QuestionDetail | null>(null);
	const [loadError, setLoadError] = useState<string | null>(null);
	const [code, setCode] = useState(() => loadDraft(ch.id, "sql"));
	const [docKey, setDocKey] = useState(0);
	const [wasSolved, setWasSolved] = useState(ch.state === "solved");
	const { attempt, error, start, busy } = useGraderAttempt({ onGraded: () => onGraded() });

	useEffect(() => {
		learnApi.question(ch.id).then(setQ, (e: Error) => setLoadError(e.message));
	}, [ch.id]);

	const story = q?.story;
	const available = q?.grader?.available ?? false;
	const change = (next: string) => {
		setCode(next);
		store.set(draftKey(ch.id, "sql"), next);
	};
	const send = (mode: "run" | "submit") => {
		if (busy || !available || !code.trim()) return;
		setWasSolved(ch.state === "solved");
		void start(() => learnApi.code(ch.id, code, mode), mode === "run");
	};
	const clear = () => {
		change(TEMPLATES.sql);
		setDocKey((k) => k + 1);
	};

	const fb = feedbackOf(attempt, wasSolved);
	const sample = attempt?.status === "graded" ? sampleOf(attempt) : undefined;
	const solved = ch.state === "solved";
	const debriefs = room.debriefs.filter((d) => d.after_chapter === ch.chapter);
	const last = room.chapters[room.chapters.length - 1];
	const next = room.chapters.find((c) => c.chapter === ch.chapter + 1);

	return (
		<>
			<div className="ch-head">
				<div>
					<div className="k">CASE FILE {pad(ch.chapter)}</div>
					<h2>{ch.short_title}</h2>
				</div>
				<span className={`pill ${solved ? "done" : ""}`}>
					{solved ? "Solved · " : ""}
					{ch.concept}
				</span>
			</div>
			{loadError && <div className="fb err">{loadError}</div>}
			<article className="note">
				<span className="pin" />
				<div className="lbl">CASE NOTE</div>
				{story?.story_md ? <Markdown>{story.story_md}</Markdown> : <p>…</p>}
			</article>
			<div className="task">
				<div className="lbl">THE TASK</div>
				<div className="q">
					{story?.task_md ? <Markdown>{story.task_md}</Markdown> : "…"}
					{story?.columns && (
						<p className="cols-line">
							Return exactly these columns:{" "}
							{story.columns.map((c, i) => (
								<span key={c}>
									{i > 0 && ", "}
									<code>{c}</code>
								</span>
							))}
							. {story.ordered_rows ? "Row order matters: sort as the task says." : "Any row order is fine."}
						</p>
					)}
				</div>
			</div>
			<section className="editor" aria-label="SQL editor">
				<div className="ed-bar">
					<span>
						case_db · read-only · DuckDB · {ch.tables.join(", ")}
					</span>
					<span className={`eng ${q ? (available ? "ok" : "bad") : ""}`}>
						<i />
						<span>{!q ? "Connecting…" : available ? "Records room open" : (q.grader?.reason ?? "The grader is offline")}</span>
					</span>
				</div>
				<div className="code">
					<Suspense fallback={<div style={{ padding: 16, color: "var(--dim)" }}>Loading the editor…</div>}>
						<CodeEditor docKey={`${ch.id}:${docKey}`} value={code} onChange={change} onRun={() => send("run")} language="sql" look="case" />
					</Suspense>
				</div>
				<div className="ed-actions">
					<button type="button" className="btn primary" onClick={() => send("run")} disabled={busy || !available} aria-busy={busy && attempt?.run ? "true" : undefined}>
						{busy && attempt?.run ? "Testing…" : "Test on the sample"}
					</button>
					<button type="button" className="btn red" onClick={() => send("submit")} disabled={busy || !available} aria-busy={busy && !attempt?.run ? "true" : undefined}>
						{busy && !attempt?.run ? "Filing…" : solved ? "File it again" : "File it"}
					</button>
					<button type="button" className="btn ghost small" onClick={clear}>
						Clear
					</button>
					<span className="kbd">Ctrl / ⌘ + Enter tests it</span>
					<span className="sp" />
					<span className="runs">
						{solved ? (
							`Solved · ${ch.misses} missed submit${ch.misses === 1 ? "" : "s"} · ${ch.hints_paid} note${ch.hints_paid === 1 ? "" : "s"}`
						) : ch.misses ? (
							<>
								Missed submits: <b>{ch.misses}</b> (−{room.score.rules.miss * ch.misses})
							</>
						) : (
							"Tests are free; a missed submit costs 5"
						)}
					</span>
					<a className="mobile-hint btn ghost small" href="#hints-card">
						Notes
					</a>
				</div>
			</section>
			<div aria-live="polite">
				{error && (
					<div className="fb err" role="status">
						<div className="h">Couldn't reach the grader</div>
						<p>{error}</p>
					</div>
				)}
				{sample?.actual && (
					<div className="out rise">
						<div className="out-head">
							<span>
								YOUR RESULT ON THE SAMPLE · {sample.actual.total} row{sample.actual.total === 1 ? "" : "s"}
								{sample.actual.total > sample.actual.rows.length ? ` (first ${sample.actual.rows.length} shown)` : ""}
							</span>
							<span>{sample.time_ms != null ? `${sample.time_ms} ms` : ""}</span>
						</div>
						{sample.verdict !== "accepted" && sample.expected ? (
							<div className="split">
								<div>
									<p className="lab">YOURS</p>
									<ResultTable columns={sample.actual.columns} rows={sample.actual.rows} label="Your result" />
								</div>
								<div>
									<p className="lab">WHAT THE SAMPLE SHOULD SHOW · {sample.expected.total} ROWS</p>
									<ResultTable columns={sample.expected.columns} rows={sample.expected.rows} label="Expected result" />
								</div>
							</div>
						) : (
							<ResultTable columns={sample.actual.columns} rows={sample.actual.rows} label="Your result" />
						)}
					</div>
				)}
				{fb && (
					<div key={attempt?.id ?? 0} className={`fb ${fb.cls} ${fb.shake && !reduce ? "shake" : ""}`} role="status">
						<div className="h">{fb.title}</div>
						{fb.body && <p>{fb.body}</p>}
						{fb.stage && <p className="stage">{fb.stage}</p>}
						{fb.raw && <div className="raw">DuckDB says: {fb.raw}</div>}
						{fb.nudge && (
							<div className="nudge">
								A known slip: <b>{fb.nudge}</b>.
							</div>
						)}
						{fb.cost && attempt?.status === "graded" && !solved && (
							<div className="cost">
								−{room.score.rules.miss} · missed submit {ch.misses}. This case file is now worth {ch.xp}.
							</div>
						)}
					</div>
				)}
			</div>
			{solved && ch.clue && (
				<div id="clue">
					<article className="clue" style={wasSolved ? { animation: "none" } : undefined}>
						<span className="pin" />
						<span className="stamp">Evidence</span>
						<div className="k">CLUE RECOVERED · CASE FILE {pad(ch.chapter)}</div>
						<h3>{ch.clue.title || ch.short_title}</h3>
						<ul>
							<li>{ch.clue.text}</li>
						</ul>
						{ch.clue.note && <p className="hand">{ch.clue.note}</p>}
						<div className="meta">
							+{ch.xp} · {ch.hints_paid} note{ch.hints_paid === 1 ? "" : "s"} · {ch.misses} missed submit{ch.misses === 1 ? "" : "s"} · {fmtTime(ch.seconds)} · pinned to the evidence board
						</div>
					</article>
					<div className="next">
						{room.closed && ch.id === last.id ? (
							<button type="button" className="btn red" onClick={() => go("verdict")}>
								Proceed to the verdict
							</button>
						) : next ? (
							<button type="button" className="btn primary" onClick={() => go(`ch-${next.chapter}`)}>
								Continue the investigation
							</button>
						) : room.closed ? (
							<button type="button" className="btn red" onClick={() => go("verdict")}>
								Proceed to the verdict
							</button>
						) : (
							<button type="button" className="btn primary" onClick={() => go(`ch-${room.chapters.find((c) => c.id === room.next)?.chapter ?? 1}`)}>
								Back to the open case file
							</button>
						)}
						<button type="button" className="btn ghost" onClick={() => go("board")}>
							View the evidence board
						</button>
					</div>
					<p className="practice">This case file is closed. You can keep testing queries here for practice; they don't change your score.</p>
				</div>
			)}
			{debriefs.length > 0 && (
				<div className="debriefs">
					{debriefs.map((d) => (
						<div className={`debrief ${d.state === "done" ? "done" : ""}`} key={d.id}>
							<div>
								<div className="k">{d.state === "done" ? "DEBRIEF · WRITTEN" : "DEBRIEF · IN WRITING"}</div>
								<div className="t">{d.title}</div>
							</div>
							<Link to={`/practice/q/${encodeURIComponent(d.id)}`} className="btn small ghost">
								{d.state === "done" ? "Open again" : solved ? "Write it" : "Write it after this file"}
							</Link>
						</div>
					))}
				</div>
			)}
		</>
	);
}
