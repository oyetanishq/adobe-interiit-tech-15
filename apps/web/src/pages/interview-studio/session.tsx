/**
 * One interview's page (docs/assessment/ai-interviewer.md): check what was read from a resume or JD before it starts, and the
 * report once it is over. The interview itself runs in the interview room (room.tsx), a full-window call with the
 * interviewer: an interview in progress opens there.
 */
import { createContext, type ReactNode, useContext, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { Breadcrumb } from "@/components/breadcrumb";
import { DSA_LEVEL_LABEL, type InterviewView, interviewApi, type JdReading, pct, type Report, type ReportTurn, type ResumeReading, type TaskNotes, TRACKS } from "@/lib/interview";

const two = (n: number) => String(n).padStart(2, "0");
/** The room is a page of its own, loaded fresh: it needs a cross-origin isolated document for its speech models */
const roomUrl = (sid: number) => `/interview-studio/${sid}/room`;
const TITLE: Record<string, string> = { resume: "Resume grill", hr: "HR round", jd: "Job description interview", opportunity: "Opportunity interview", dsa: "DSA round" };

export default function InterviewSession() {
	const { sessionId = "" } = useParams();
	const sid = Number(sessionId);
	const [view, setView] = useState<InterviewView | null>(null);
	const [error, setError] = useState<string | null>(null);

	useEffect(() => {
		interviewApi.get(sid).then(
			(v) => (v.status === "running" ? window.location.replace(roomUrl(sid)) : setView(v)),
			(e: Error) => setError(e.message),
		);
	}, [sid]);

	const title = view ? (view.opportunity ? `${view.opportunity.name}` : TITLE[view.mode]) : "Interview";
	return (
		<div className="fork-container">
			<div className="fork-page practice-page interview-page">
				<div className="view-header">
					<div>
						<Breadcrumb items={[{ label: "Interview Studio", to: "/interview-studio" }, { label: view ? `${TITLE[view.mode]}${view.track_label ? ` · ${view.track_label}` : ""}` : "" }]} />
						<h1 className="h1">{title}</h1>
						{view?.opportunity && (
							<p className="sub" style={{ margin: "4px 0 8px" }}>
								{view.opportunity.type} · {view.opportunity.format}
							</p>
						)}
						{view?.options && (
							<p className="sub" style={{ margin: "4px 0 8px" }}>
								{view.options.topic_names.length ? view.options.topic_names.join(", ") : "Any topic"} · {DSA_LEVEL_LABEL[view.options.level]} · {view.options.count}{" "}
								{view.options.count === 1 ? "problem" : "problems"}, {view.options.minutes} minutes each
							</p>
						)}
					</div>
					<Link to="/interview-studio" className="btn ghost sm">
						Interview Studio <span className="arrow">↗</span>
					</Link>
				</div>
				{error && (
					<p className="practice-note" role="alert">
						{error}
					</p>
				)}
				{view?.status === "review" && view.parse && <Review view={view} onDone={(v) => (v.status === "running" ? window.location.assign(roomUrl(v.id)) : setView(v))} />}
				{view?.status === "finished" && view.result && <ReportView view={view} report={view.result} />}
			</div>
		</div>
	);
}

// ---------------------------------------------------------------- checking what was read

function Review({ view, onDone }: { view: InterviewView; onDone: (v: InterviewView) => void }) {
	const [removed, setRemoved] = useState<Set<string>>(new Set());
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);
	const [track, setTrack] = useState(view.track ?? "sde");
	const parse = view.parse;
	if (!parse) return null;
	const toggle = (key: string) => setRemoved((r) => (r.has(key) ? new Set([...r].filter((k) => k !== key)) : new Set([...r, key])));
	const skill = (id: string | null) => (id ? view.skills?.[id] : null);
	const go = async () => {
		setBusy(true);
		setError(null);
		try {
			onDone(await interviewApi.confirm(view.id, [...removed], track));
		} catch (e) {
			setError(e instanceof Error ? e.message : "Couldn’t start");
			setBusy(false);
		}
	};
	return (
		<div className="card practice-card iv-review">
			<span className="pill">CHECK WHAT WAS READ</span>
			<p className="sub">
				Everything below was found word for word in {parse.kind === "resume" ? "your resume" : "the job description"}. Untick anything that’s wrong, or that you don’t want to be asked about.
				Questions are written only from what you keep.
			</p>
			<KeepContext.Provider value={{ removed, toggle }}>{parse.kind === "resume" ? <ResumeParts r={parse} skill={skill} /> : <JdParts j={parse} skill={skill} />}</KeepContext.Provider>
			{parse.dropped.length > 0 && (
				<details className="iv-dropped">
					<summary>{parse.dropped.length} things the model suggested that weren’t used</summary>
					<ul>
						{parse.dropped.map((d) => (
							<li key={`${d.value}-${d.why}`}>
								“{d.value}”: {d.why}
							</li>
						))}
					</ul>
				</details>
			)}
			{error && (
				<p className="practice-note" role="alert">
					{error}
				</p>
			)}
			<div className="iv-field" style={{ marginTop: 20 }}>
				<span className="caption">The track your HR questions come from (worked out from the skills; change it if it’s wrong)</span>
				<div className="iv-chips" role="radiogroup" aria-label="Track">
					{Object.entries(TRACKS).map(([id, name]) => (
						<button key={id} type="button" role="radio" aria-checked={track === id} className={`pill ${track === id ? "is-on" : ""}`} onClick={() => setTrack(id)}>
							{name}
						</button>
					))}
				</div>
			</div>
			<div className="spaced" style={{ marginTop: 20 }}>
				<span className="muted small">You can stop the interview at any time.</span>
				<button type="button" className="btn" disabled={busy} onClick={() => void go()}>
					{busy ? "Planning…" : "Start the interview"} <span aria-hidden>↗</span>
				</button>
			</div>
		</div>
	);
}

/** What the student has unticked, for each line of the reading to show itself kept or not */
const KeepContext = createContext<{ removed: Set<string>; toggle: (key: string) => void }>({ removed: new Set(), toggle: () => undefined });

function Keep({ k, children, note }: { k: string; children: ReactNode; note?: string | null }) {
	const { removed, toggle } = useContext(KeepContext);
	return (
		<label className={`iv-keep ${removed.has(k) ? "is-off" : ""}`}>
			<input type="checkbox" checked={!removed.has(k)} onChange={() => toggle(k)} />
			<span>
				{children}
				{note && <small> · {note}</small>}
			</span>
		</label>
	);
}

function ResumeParts({ r, skill }: { r: ResumeReading; skill: (id: string | null) => string | null | undefined }) {
	return (
		<>
			{r.projects.length > 0 && <h3 className="iv-h">Projects</h3>}
			{r.projects.map((p) => (
				<div className="iv-group" key={p.key}>
					<Keep k={p.key}>
						<b>{p.name}</b>
					</Keep>
					<div className="iv-sub">
						{p.techs.map((t) => (
							<Keep key={t.key} k={t.key} note={skill(t.skill_id)}>
								{t.name}
							</Keep>
						))}
						{p.claims.map((c) => (
							<Keep key={c.key} k={c.key} note={skill(c.skill_id)}>
								“{c.quote}”
							</Keep>
						))}
					</div>
				</div>
			))}
			{r.experience.length > 0 && <h3 className="iv-h">Experience</h3>}
			{r.experience.map((e) => (
				<div className="iv-group" key={e.key}>
					<Keep k={e.key}>
						<b>{e.role ? `${e.role}, ${e.org}` : e.org}</b>
					</Keep>
					<div className="iv-sub">
						{e.claims.map((c) => (
							<Keep key={c.key} k={c.key} note={skill(c.skill_id)}>
								“{c.quote}”
							</Keep>
						))}
					</div>
				</div>
			))}
			{r.skills.length > 0 && <h3 className="iv-h">Skills</h3>}
			<div className="iv-sub iv-inline">
				{r.skills.map((s) => (
					<Keep key={s.key} k={s.key} note={skill(s.skill_id)}>
						{s.name}
					</Keep>
				))}
			</div>
		</>
	);
}

function JdParts({ j, skill }: { j: JdReading; skill: (id: string | null) => string | null | undefined }) {
	return (
		<>
			{j.title && (
				<>
					<h3 className="iv-h">The role</h3>
					<Keep k={j.title.key}>
						<b>{j.title.quote}</b>
					</Keep>
				</>
			)}
			<h3 className="iv-h">Must have</h3>
			{j.must.map((m) => (
				<Keep key={m.key} k={m.key} note={skill(m.skill_id)}>
					{j.manual ? skill(m.skill_id) : `“${m.quote}”`}
				</Keep>
			))}
			{j.nice.length > 0 && <h3 className="iv-h">Nice to have</h3>}
			{j.nice.map((m) => (
				<Keep key={m.key} k={m.key} note={skill(m.skill_id)}>
					“{m.quote}”
				</Keep>
			))}
			{j.competencies.length > 0 && <h3 className="iv-h">What they value</h3>}
			{j.competencies.map((c) => (
				<Keep key={c.key} k={c.key} note={c.competency}>
					“{c.quote}”
				</Keep>
			))}
		</>
	);
}

const ROUND: Record<string, string> = {
	pitch: "Introduction",
	motivation: "Motivation",
	behavioural: "Behavioural",
	situational: "Situational",
	format: "Selection round",
	resume: "Your resume",
	jd: "The role",
	explain: "Explain your solution",
	technical: "Technical",
	rapid: "Rapid-fire",
	dsa: "Coding problem",
};

const LANGUAGE_NAME: Record<string, string> = { cpp: "C++", python: "Python" };
const minutes = (s: number) => `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, "0")}`;

/** A coding task as it went: tests passed, submits, when the best was sent, the language, the hints it took */
function taskLine(k: TaskNotes): string {
	const parts = [
		k.tests ? `${k.passed ?? 0} of ${k.tests} hidden tests passed` : null,
		k.submits !== null ? (k.submits === 0 ? "nothing submitted" : `${k.submits} ${k.submits === 1 ? "submit" : "submits"}`) : null,
		k.best_at_s !== null && k.submits ? `best sent at ${minutes(k.best_at_s)}${k.limit_s ? ` of ${minutes(k.limit_s)}` : ""}` : k.limit_s ? `${minutes(k.limit_s)} allowed` : null,
		k.language ? (LANGUAGE_NAME[k.language] ?? k.language) : null,
		k.level,
		k.hints?.length
			? `${k.hints.length} ${k.hints.length === 1 ? "hint" : "hints"}${k.hint_penalty ? `, −${Math.round(k.hint_penalty * 100)}%${k.raw_score !== null ? ` (${pct(k.raw_score)} before them)` : ""}` : ""}`
			: null,
	];
	return parts.filter(Boolean).join(" · ");
}

// ---------------------------------------------------------------- the report

const VERDICT_TONE: Record<string, string> = { held_up: "is-right", partly: "", not_shown: "is-wrong", not_asked: "is-faint", shown: "is-right", not_tested: "is-faint" };
const MUST_LABEL: Record<string, string> = { shown: "Shown", partly: "Partly", not_shown: "Not shown", not_tested: "Not tested" };

function ReportView({ view, report }: { view: InterviewView; report: Report }) {
	const navigate = useNavigate();
	// Counted from each question's status, not its score: a skip isn't an answer. A skip with a score was scored 0
	// (a coding task; and every question in reports saved before skips were left out of the score); one without
	// was left out. So is a question not reached, except a DSA round's problem, which scores 0.
	const gave = (t: ReportTurn) => t.score !== null && t.status !== "skipped" && t.status !== "not_asked";
	const answered = report.turns.filter(gave).length;
	const skippedZero = report.turns.filter((t) => t.status === "skipped" && t.score !== null).length;
	const skippedOut = report.turns.filter((t) => t.status === "skipped" && t.score === null).length;
	const unreachedZero = report.turns.filter((t) => t.status === "not_asked" && !t.not_asked && t.score !== null).length;
	const notReached = report.turns.filter((t) => t.status === "not_asked" && !t.not_asked && t.score === null).length;
	const notAsked = report.turns.filter((t) => t.status === "not_asked" && t.not_asked).length;
	const spoken = report.turns.flatMap((t) => (gave(t) && t.delivery ? [t.delivery] : []));
	const avgWords = spoken.length ? Math.round(spoken.reduce((s, d) => s + d.words, 0) / spoken.length) : 0;
	const pasted = spoken.filter((d) => d.pasted).length;
	const inRound = (key: string) => {
		const of = report.turns.filter((t) => t.group === key);
		const n = of.filter(gave).length;
		const s = of.filter((t) => t.status === "skipped").length;
		const u = of.filter((t) => t.status === "not_asked" && !t.not_asked && t.score !== null).length;
		return [`${n} answered`, s ? `${s} skipped` : "", u ? `${u} not reached` : ""].filter(Boolean).join(" · ");
	};
	const remove = async () => {
		if (!window.confirm("Delete this interview and its report?")) return;
		await interviewApi.remove(view.id);
		navigate("/interview-studio");
	};
	return (
		<div className="iv-report">
			<div className="grid3">
				<div className="card">
					<div className="caption">Signal</div>
					<div className="stat">{report.signal.label}</div>
					<div className="annot">{report.signal.why}</div>
				</div>
				<div className="card soft">
					<div className="caption">Score</div>
					<div className="stat">{pct(report.score)}</div>
					<div className="annot">{report.band ? report.band.label : "Nothing answered"}</div>
				</div>
				<div className="card lav">
					<div className="caption">Answered</div>
					<div className="stat">{`${two(answered)}/${two(report.turns.length)}`}</div>
					<div className="annot">
						{[
							skippedZero ? `${skippedZero} skipped (scored 0)` : "",
							skippedOut ? `${skippedOut} skipped (not scored)` : "",
							unreachedZero ? `${unreachedZero} not reached (scored 0)` : "",
							notReached ? `${notReached} not reached (left out)` : "",
							notAsked ? `${notAsked} not asked: nothing to explain (left out)` : "",
							spoken.length ? `${avgWords} words an answer on average` : "",
							pasted ? `${pasted} mostly pasted` : "",
						]
							.filter(Boolean)
							.join(" · ") || "Every question answered"}
					</div>
				</div>
			</div>

			<div className="card practice-card iv-section">
				<h2 className="iv-h">By round</h2>
				{report.rounds.map((r) => (
					<Bar key={r.key} label={r.label} score={r.score} note={inRound(r.key)} />
				))}
				{report.competencies.length > 0 && <h2 className="iv-h">Competencies</h2>}
				{report.competencies.map((c) => (
					<Bar key={c.key} label={c.label} score={c.score} />
				))}
				{report.skills.length > 0 && <h2 className="iv-h">Skills</h2>}
				{report.skills.map((s) => (
					<Bar key={s.skill_id} label={s.name} score={s.score} />
				))}
			</div>

			{report.claims.length > 0 && (
				<div className="card practice-card iv-section">
					<h2 className="iv-h">Your resume’s claims</h2>
					{report.claims.map((c) => (
						<div className="listline set-task" key={`${c.position}-${c.quote}`}>
							<span className={`check ${VERDICT_TONE[c.verdict]}`}>{c.verdict === "held_up" ? "✓" : c.verdict === "not_shown" ? "✕" : "–"}</span>
							<div>
								<b>{c.quoted ? `“${c.quote}”` : c.quote}</b>
								<div className="tiny muted">
									{c.label} · {c.detail}
								</div>
							</div>
						</div>
					))}
				</div>
			)}

			{report.must.length > 0 && (
				<div className="card practice-card iv-section">
					<h2 className="iv-h">What the role asks for</h2>
					{report.must.map((m) => (
						<div className="listline set-task" key={m.skill_id}>
							<span className={`check ${VERDICT_TONE[m.state]}`}>{m.state === "shown" ? "✓" : m.state === "not_shown" ? "✕" : "–"}</span>
							<div>
								<b>{m.name}</b>
								<div className="tiny muted">
									{MUST_LABEL[m.state]}
									{m.score !== null ? ` · ${pct(m.score)}` : ""} · {m.quote}
								</div>
							</div>
						</div>
					))}
				</div>
			)}

			<div className="card practice-card iv-section">
				<h2 className="iv-h">Question by question</h2>
				{report.turns.map((t) => (
					<details className="iv-q" key={t.position}>
						<summary>
							<span className={`check ${t.score === null ? "is-faint" : t.band && (t.band.key === "strong" || t.band.key === "good") ? "is-right" : "is-wrong"}`}>
								{two(t.position + 1)}
							</span>
							<span className="iv-q-title">
								<b>{t.title}</b>
								<span className="tiny muted">
									{ROUND[t.round] ?? t.round} ·{" "}
									{t.status === "not_asked" || t.status === "skipped"
										? `${t.status === "skipped" ? "skipped" : t.not_asked ? "not asked" : "not reached"}${t.score !== null ? ` · ${pct(t.score)}` : ""}`
										: `${pct(t.score)} · ${t.task?.tests ? `${t.task.passed ?? 0}/${t.task.tests} tests` : (t.band?.label ?? "")}`}
								</span>
							</span>
						</summary>
						<div className="iv-q-body">
							{t.why && <p className="tiny muted">Why it was asked: {t.why}</p>}
							{t.not_asked && <p className="tiny">{t.not_asked}.</p>}
							{t.task && <p className="tiny">{taskLine(t.task)}</p>}
							{t.task?.hints && t.task.hints.length > 0 && (
								<>
									<div className="caption">Hints you asked for</div>
									<ol className="iv-hint-list">
										{t.task.hints.map((h) => (
											<li key={h}>{h}</li>
										))}
									</ol>
								</>
							)}
							{t.earned.length > 0 && (
								<>
									<div className="caption">Earned</div>
									<ul className="iv-checks">
										{t.earned.map((c) => (
											<li key={c.id} className="is-right">
												{c.earns}
												{(c.after_follow_up || c.partly) && (
													<small> ({[c.partly ? "partly" : "", c.after_follow_up ? "after the follow-up" : ""].filter(Boolean).join(", ")})</small>
												)}
												{c.quote && <q>{c.quote}</q>}
											</li>
										))}
									</ul>
								</>
							)}
							{t.missed.length > 0 && (
								<>
									<div className="caption">Missed</div>
									<ul className="iv-checks">
										{t.missed.map((c) => (
											<li key={c.id} className="is-wrong">
												{c.earns}
											</li>
										))}
									</ul>
								</>
							)}
							{t.follow_up && <p className="tiny">Follow-up asked: “{t.follow_up}”</p>}
							{t.feedback && <p className="iv-feedback">{t.feedback}</p>}
							{t.kind === "mcq" && t.correct !== null && (
								<p className="tiny">
									{t.correct ? "Right." : "Wrong."} {t.explanation}
								</p>
							)}
							{t.delivery && t.delivery.notes.length > 0 && (
								<ul className="iv-notes">
									{t.delivery.notes.map((n) => (
										<li key={n}>{n}</li>
									))}
								</ul>
							)}
							{t.question_id && (
								<Link to={`/practice/q/${encodeURIComponent(t.question_id)}`} className="btn ghost sm">
									Open the question <span className="arrow">↗</span>
								</Link>
							)}
						</div>
					</details>
				))}
				<p className="annot">
					A coding problem scores its best submit’s hidden tests, less 10%, 15% and 25% for the first, second and third hint. Spoken answers are marked from the guide’s checks: a point
					counts only when the words that earned it are in your answer. A point made only partly earns half, and one made only after the follow-up earns three quarters. A skipped question is
					counted but not scored, except a coding problem: skipped, or in a DSA round not reached, it scores 0. How you spoke (length, “I” and “we”, pasting) is noted but never marked.
				</p>
			</div>

			{report.next.length > 0 && (
				<div className="card practice-card iv-section">
					<h2 className="iv-h">What to practise next</h2>
					{report.next.map((n) => (
						<div className="listline set-task" key={n.text}>
							<span className="opencheck">→</span>
							<div>
								<b>{n.text}</b>
								{n.titles && n.titles.length > 0 && <div className="tiny muted">Try: {n.titles.join(" · ")}</div>}
							</div>
							{n.link && (
								<Link to={n.link} className="btn ghost sm">
									Practise <span className="arrow">↗</span>
								</Link>
							)}
						</div>
					))}
				</div>
			)}

			<div className="row" style={{ marginTop: 18 }}>
				<Link to="/interview-studio" className="btn">
					Another interview <span className="arrow">↗</span>
				</Link>
				<button type="button" className="btn ghost" onClick={() => void remove()}>
					Delete this interview
				</button>
			</div>
		</div>
	);
}

function Bar({ label, score, note }: { label: string; score: number | null; note?: string }) {
	const w = Math.round((score ?? 0) * 100);
	return (
		<div className="iv-bar">
			<span className="iv-bar-label">{label}</span>
			<span className="iv-bar-track" role="img" aria-label={`${label}: ${pct(score)}`}>
				<span className={`iv-bar-fill ${w >= 70 ? "is-high" : w >= 50 ? "is-mid" : "is-low"}`} style={{ width: `${w}%` }} />
			</span>
			<span className="iv-bar-num">{pct(score)}</span>
			{note && <span className="tiny muted iv-bar-note">{note}</span>}
		</div>
	);
}
