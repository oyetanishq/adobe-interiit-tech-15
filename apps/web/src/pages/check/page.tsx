/**
 * A check (docs/assessment/mastery-checks.md, 2.1): one page runs every rung of the ladder.
 *
 *   Rung 1  RECOGNISE  multiple-choice questions, with optional "how sure are you?" buttons
 *   Rung 2  EXPLAIN    a written item, marked by the AI against its marking guide (twice, inside a check)
 *   Rung 3  DO         a hands-on task, done on its task page (`/practice/q/<id>?check=<id>`) and graded there
 *
 * The server picks each item after the last answer, so answers go one at a time and there is no going back. The
 * right answers and the marking come together on the result screen, rung by rung, quoting the student's words.
 *
 * Opened as `/practice/quiz/<topic>` (the old quiz links: `?task=` a roadmap step, `?purpose=` weekly or daily,
 * `?count=` a daily check's MCQs) or `/check/<id>` (back from a task page, or after a refresh). An open check on the
 * same topic and purpose is picked up again, not started over. Styled by styles/fork-page.css and practice.css.
 */
import { useEffect, useRef, useState, type ReactNode } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router";
import { Breadcrumb } from "@/components/breadcrumb";
import { Markdown } from "@/components/markdown";
import { OptionText } from "@/components/option-text";
import { activeMinutes, clearClock } from "@/lib/active-time";
import { buddySrc } from "@/lib/buddy";
import { PRACTICE, topicCrumbs } from "@/lib/crumbs";
import { ApiError } from "@/lib/api";
import { learnApi, passMark, type Check, type CheckAsked, type CheckPurpose, type Confidence, type Question } from "@/lib/learn";
import { useTypingSignals } from "@/lib/typing";
import { useMyBuddy } from "@/lib/use-my-buddy";

const two = (n: number) => String(n).padStart(2, "0");
const pct = (s: number) => `${Math.round(s * 100)}%`;
const PURPOSES: CheckPurpose[] = ["daily", "weekly", "recheck", "checkpoint", "prove", "practice", "testout"];

const RUNGS = [
	{ rung: 1, name: "Recognise", note: "Multiple choice" },
	{ rung: 2, name: "Explain", note: "A short written answer" },
	{ rung: 3, name: "Do", note: "A hands-on task" },
] as const;

const TITLE: Record<CheckPurpose, string> = {
	daily: "A quick check",
	weekly: "This week’s check",
	recheck: "A re-check",
	checkpoint: "The module’s check",
	prove: "Prove it",
	practice: "Check yourself",
	testout: "Test out",
};
const INTRO: Record<CheckPurpose, string> = {
	daily: "A few questions at your level. Only a first attempt counts.",
	weekly: "Questions on what you studied this week, then a short written answer if it goes well.",
	recheck: "You mastered this a while ago: one question to show it has stayed.",
	checkpoint: "A few questions, then one written answer: the module is done once you’ve explained it.",
	prove: "One hands-on task. Passing it shows you can use the topic, not only recognise it.",
	practice: "Questions at your level; answer well and you’ll be asked to explain one in your own words.",
	testout: "You did well in the course that taught this. A few questions: pass, and its modules stay off your roadmap. If not, they come back so you can go over it again.",
};
const CONFIDENCE: { value: Confidence; label: string }[] = [
	{ value: 0, label: "Guessing" },
	{ value: 1, label: "Fairly sure" },
	{ value: 2, label: "Certain" },
];
const SHOWN: Record<string, string> = { recognise: "Recognise", explain: "Explain", do: "Do" };

export default function CheckPage() {
	const { topicId, checkId, moduleId } = useParams();
	const [params] = useSearchParams();
	const navigate = useNavigate();
	const [check, setCheck] = useState<Check | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [busy, setBusy] = useState(false);
	const [noCheck, setNoCheck] = useState(false);
	const started = useRef(false);
	const module = moduleId ?? params.get("task");

	useEffect(() => {
		if (started.current) return; // StrictMode would start two checks
		started.current = true;
		const purpose = params.get("purpose") as CheckPurpose | null;
		const task = moduleId ?? params.get("task") ?? undefined;
		const load = checkId
			? learnApi.check(Number(checkId))
			: learnApi.startCheck({
					topic_id: topicId, // left out for /check/module/<id>: the module's topic
					purpose: purpose && PURPOSES.includes(purpose) ? purpose : undefined,
					task_id: task,
					count: params.get("count") ? Number(params.get("count")) : undefined,
					// a module's check: the time already spent on the module counts toward it (the Dashboard's clock)
					activity_minutes: task ? activeMinutes(task) : undefined,
				});
		load.then(
			(c) => {
				setCheck(c);
				// keep the address of this check, so a refresh picks it up again
				if (!checkId) navigate(`/check/${c.check_id}`, { replace: true });
			},
			(e: Error) => {
				setError(e.message);
				setNoCheck(e instanceof ApiError && e.status === 404 && !!task);
			},
		);
	}, [checkId, topicId, moduleId, params, navigate]);

	/** A module whose topic has no questions yet: the student marks it complete, as before checks */
	const markDone = async () => {
		if (!module) return;
		setBusy(true);
		try {
			await learnApi.done({ module_id: module, spent_minutes: activeMinutes(module) });
			clearClock(module);
			navigate("/");
		} catch (e) {
			setError(e instanceof Error ? e.message : "Couldn’t mark it complete");
			setBusy(false);
		}
	};

	// a practical waiting for the grader: look again every few seconds
	useEffect(() => {
		if (check?.status !== "grading") return;
		const t = window.setTimeout(() => {
			learnApi.check(check.check_id).then(setCheck, (e: Error) => setError(e.message));
		}, 4000);
		return () => window.clearTimeout(t);
	}, [check]);

	const act = async (send: () => Promise<Check>) => {
		setBusy(true);
		setError(null);
		try {
			const next = await send();
			if (next.result?.ticked && next.task_id) clearClock(next.task_id); // the module's time is now recorded
			setCheck(next);
		} catch (e) {
			setError(e instanceof Error ? e.message : "Couldn’t save that; try again");
		} finally {
			setBusy(false);
		}
	};

	const purpose = check?.purpose ?? "practice";
	const trail = check ? [...topicCrumbs(check), { label: TITLE[purpose] }] : [PRACTICE, { label: "Check" }];
	return (
		<div className="fork-container">
			<div className="fork-page practice-page">
				{check?.status === "done" ? (
					<>
						<Breadcrumb items={trail} />
						<Result check={check} />
					</>
				) : (
					<>
						<div className="view-header">
							<div>
								<Breadcrumb items={trail} />
								<h1 className="h1">{TITLE[purpose]}</h1>
								<p className="sub" style={{ margin: "4px 0 8px" }}>
									{INTRO[purpose]} {check ? `About ${check.budget_min} minutes.` : ""}
								</p>
							</div>
							<Link to="/journey" className="btn ghost sm">
								Back to My Journey <span className="arrow">↗</span>
							</Link>
						</div>
						{(error || check?.error) && (
							<p className="practice-note" role="alert">
								{error ?? check?.error}
							</p>
						)}
						{!check && !error && <p className="practice-note">Choosing your first question…</p>}
						{noCheck && (
							<button type="button" className="btn" disabled={busy} onClick={() => void markDone()}>
								Mark the module complete <span aria-hidden>↗</span>
							</button>
						)}
						{check && (
							<div className="lesson-panel check-panel">
								<div className="check-main">
									{check.status === "grading" ? (
										<Grading check={check} />
									) : check.item?.kind === "mcq" ? (
										<McqCard
											key={check.item.id}
											q={check.item}
											number={check.asked.length + 1}
											askConfidence={check.confidence}
											busy={busy}
											onAnswer={(option_id, response_ms, confidence) => void act(() => learnApi.answerCheck(check.check_id, { question_id: check.item!.id, option_id, response_ms, confidence }))}
										/>
									) : check.item?.kind === "written" ? (
										<WrittenCard key={check.item.id} q={check.item} busy={busy} onAnswer={(text, response_ms, signals) => void act(() => learnApi.answerCheck(check.check_id, { question_id: check.item!.id, text, response_ms, signals }))} />
									) : check.item?.kind === "practical" ? (
										<PracticalCard q={check.item} checkId={check.check_id} />
									) : null}
								</div>
								<Ladder check={check} busy={busy} onFinish={() => void act(() => learnApi.finishCheck(check.check_id))} />
							</div>
						)}
					</>
				)}
			</div>
		</div>
	);
}

/** The one card every rung uses, so moving from a question to a written answer to a task doesn't reflow the page:
 * the same head (step, name, time), an optional title, the body, and a foot with a note and the action. */
function StepCard({ rung, meta, title, note, action, children }: { rung: 1 | 2 | 3; meta: string; title?: string; note: ReactNode; action?: ReactNode; children?: ReactNode }) {
	return (
		<div className="card practice-card check-card">
			<div className="spaced">
				<span className="pill">{`STEP ${rung} · ${RUNGS[rung - 1].name.toUpperCase()}`}</span>
				<span className="muted tiny">{meta}</span>
			</div>
			{title && <h3 className="check-card-title">{title}</h3>}
			<div className="check-card-body">{children}</div>
			<div className="spaced check-card-foot">
				<span className="muted small">{note}</span>
				{action}
			</div>
		</div>
	);
}

/** Rung 1: one question; then, optionally, how sure the student is. Sent at once: the next question depends on it. */
function McqCard({ q, number, askConfidence, busy, onAnswer }: { q: Question; number: number; askConfidence: boolean; busy: boolean; onAnswer: (option: string, ms: number, confidence?: Confidence) => void }) {
	const [picked, setPicked] = useState<string | null>(null);
	const [sure, setSure] = useState<Confidence | undefined>(undefined);
	// when the item was shown: set once on mount (performance.now is impure, so not during render)
	const shown = useRef(0);
	useEffect(() => {
		shown.current = performance.now();
	}, []);
	return (
		<StepCard
			rung={1}
			meta={`Question ${two(number)} · about 1 min`}
			note="The answers come at the end."
			action={
				<button type="button" className="btn" disabled={!picked || busy} onClick={() => picked && onAnswer(picked, Math.round(performance.now() - shown.current), sure)}>
					{busy ? "Saving…" : "Next"} <span aria-hidden>↗</span>
				</button>
			}
		>
			<div className="practice-question">
				<Markdown>{q.statement_md}</Markdown>
			</div>
			<div role="radiogroup" aria-label="Answers" style={{ marginTop: 14 }}>
				{q.options.map((o) => (
					<button key={o.id} type="button" role="radio" aria-checked={picked === o.id} disabled={busy} className={`question-option ${picked === o.id ? "selected" : ""}`} onClick={() => setPicked(o.id)}>
						<span className="option-letter">{o.id}</span>
						<OptionText text={o.text} />
					</button>
				))}
			</div>
			{askConfidence && (
				<div className="check-confidence" role="radiogroup" aria-label="How sure are you? (optional)">
					<span className="muted small">How sure are you? (optional)</span>
					{CONFIDENCE.map((c) => (
						<button key={c.value} type="button" role="radio" aria-checked={sure === c.value} disabled={busy} className={`btn ghost sm ${sure === c.value ? "is-on" : ""}`} onClick={() => setSure(sure === c.value ? undefined : c.value)}>
							{c.label}
						</button>
					))}
				</div>
			)}
		</StepCard>
	);
}

/** Rung 2: a written answer, marked by the AI against the item's marking guide. */
function WrittenCard({ q, busy, onAnswer }: { q: Question; busy: boolean; onAnswer: (text: string, ms: number, signals: ReturnType<ReturnType<typeof useTypingSignals>["signals"]>) => void }) {
	const [text, setText] = useState("");
	const typing = useTypingSignals();
	// when the item was shown: set once on mount (performance.now is impure, so not during render)
	const shown = useRef(0);
	useEffect(() => {
		shown.current = performance.now();
	}, []);
	return (
		<StepCard
			rung={2}
			meta="4–6 minutes"
			title={q.title}
			note="Write it yourself: a pasted answer is kept as practice, not counted."
			action={
				<button type="button" className="btn" disabled={busy || text.trim().length < 20} onClick={() => onAnswer(text, Math.round(performance.now() - shown.current), typing.signals(text))}>
					{busy ? "Marking…" : "Send for marking"} <span aria-hidden>↗</span>
				</button>
			}
		>
			<div className="practice-question">
				<Markdown>{q.statement_md}</Markdown>
			</div>
			<textarea
				className="work-textarea"
				rows={10}
				value={text}
				placeholder="Explain it in your own words…"
				disabled={busy}
				onPaste={typing.onPaste}
				onChange={(e) => {
					typing.onInput(text.length, e.target.value.length);
					setText(e.target.value);
				}}
			/>
			{busy && <p className="muted small check-wait">Marking takes about half a minute.</p>}
		</StepCard>
	);
}

/** Rung 3: the task is done on its own page; it comes back here once submitted. */
function PracticalCard({ q, checkId }: { q: Question; checkId: number }) {
	return (
		<StepCard
			rung={3}
			meta="25–40 minutes"
			title={q.title}
			note="Run it in the editor as often as you like; your first full submit is the answer."
			action={
				<Link to={`/practice/q/${encodeURIComponent(q.id)}?check=${checkId}`} className="btn">
					Open the task <span aria-hidden>↗</span>
				</Link>
			}
		>
			<p className="sub">The task opens on its own page, with the editor. Submit it there: the grader’s result comes back to this check.</p>
		</StepCard>
	);
}

function Grading({ check }: { check: Check }) {
	return (
		<StepCard rung={3} meta="A minute or two" title="Submitted, grading…" note={`You can leave this page: the result is kept with the check on ${check.topic_name}.`}>
			<p className="sub">The grader is running the hidden tests.</p>
		</StepCard>
	);
}

/** The side card: the three rungs, which one the check is on, and what was skipped and why. */
function Ladder({ check, busy, onFinish }: { check: Check; busy: boolean; onFinish: () => void }) {
	return (
		<div className="card practice-steps">
			<div className="spaced">
				<div className="caption">Your check</div>
				<span className="practice-timer is-total">
					{check.spent_min} of {check.budget_min} min
				</span>
			</div>
			<h3>{check.topic_name}</h3>
			{RUNGS.map((r) => {
				const answered = check.asked.filter((a) => a.rung === r.rung).length;
				const now = check.rung === r.rung && check.status !== "done";
				const skipped = check.skipped[String(r.rung)];
				return (
					<div className="listline" key={r.rung}>
						{answered && !now ? <span className="check">✓</span> : <span className={`opencheck ${now ? "is-now" : ""}`}>{r.rung}</span>}
						<div>
							<b>{r.name}</b>
							{/* one short line each, so the card keeps its height; the full reason for a skip is on the result */}
							<div className="tiny muted" title={skipped || undefined}>
								{now ? `Now · ${r.note}` : skipped ? "Skipped: nothing to ask" : answered ? `${answered} answered` : r.note}
							</div>
						</div>
					</div>
				);
			})}
			<p className="annot">One question at a time: the next one depends on your answer.</p>
			<button type="button" className="btn ghost sm" disabled={busy || check.asked.length === 0} onClick={onFinish}>
				End the check here
			</button>
		</div>
	);
}

/** The result: what each rung showed, the topic's state now, and every answer with the right one or the marking. */
function Result({ check }: { check: Check }) {
	const buddy = useMyBuddy();
	const r = check.result;
	const topic = r?.topic;
	const counted = check.asked.filter((a) => a.counted);
	const testedOut = check.purpose === "testout" && r?.tested_out !== undefined;
	const title = testedOut
		? r?.tested_out
			? "Tested out."
			: "Worth going over again."
		: topic?.state === "mastered"
			? "Mastered."
			: check.ended === "struggling"
				? "Time to go back over it."
				: check.ended === "no_items"
					? "Nothing new to ask yet."
					: (r?.score ?? 0) >= 0.8
						? "Strong result."
						: "Getting there.";
	const why =
		check.ended === "struggling"
			? "Two answers showed this needs more study first, so the check stopped early. More questions wouldn’t help now."
			: check.ended === "no_items"
				? "You’ve already met every question here at this level."
				: topic
					? `${topic.state_label}: ${topic.reason}.`
					: "";
	return (
		<div className="practice-done">
			<div className="practice-mascot">
				<img src={buddySrc(check.ended === "struggling" ? "thinking" : "celebrating", buddy)} alt="" />
			</div>
			<div className="eyebrow">
				<span className="dot" />
				{r?.ticked ? "Roadmap step done" : check.task_id ? "Roadmap step still open" : TITLE[check.purpose]}
			</div>
			<h1 className="display">{title}</h1>
			<p className="sub">{why}</p>
			{testedOut && (
				<p className="sub">
					{r?.tested_out
						? `Its modules up to level ${r?.level} stay off your roadmap: the course covered them and you still know them.`
						: `Its modules up to level ${r?.level} are back on your roadmap, so you can go over it again.`}
				</p>
			)}
			{check.task_id && !r?.ticked && check.purpose === "checkpoint" && <p className="sub">The module is ticked once you’ve answered its written question: come back to it after another look at the material.</p>}
			<div className="grid3 grid4">
				<div className="card">
					<div className="caption">Score</div>
					<div className="stat">{pct(r?.score ?? 0)}</div>
					<div className="annot">{counted.length} of {check.asked.length} counted</div>
				</div>
				<div className="card soft">
					<div className="caption">Shown by</div>
					<div className="check-shown">
						{(["recognise", "explain", "do"] as const).map((s) => (
							<span key={s} className={`pill ${r?.shown_by.includes(s) ? "is-on" : "is-faded"}`}>
								{SHOWN[s]}
							</span>
						))}
					</div>
					<div className="annot">What this check showed you can do</div>
				</div>
				<div className="card">
					<div className="caption">Estimate</div>
					<div className="stat">{topic?.estimate != null ? pct(topic.estimate) : "–"}</div>
					<div className="annot">Mastery needs 95%, and a written answer at half marks or a hands-on task at 70%</div>
				</div>
				<div className="card lav">
					<div className="caption">This topic</div>
					<div className="stat">{topic?.state_label ?? "Saved"}</div>
					<div className="annot">{topic?.misconception ? "A confident wrong answer to look at" : "From every answer that counted"}</div>
				</div>
			</div>
			{Object.entries(check.skipped).length > 0 && (
				<ul className="practice-note">
					{Object.entries(check.skipped).map(([rung, text]) => (
						<li key={rung}>
							{RUNGS[Number(rung) - 1]?.name}: {text}.
						</li>
					))}
				</ul>
			)}

			<section className="practice-review" aria-labelledby="check-review-title">
				<h2 id="check-review-title">Your answers</h2>
				{check.asked.map((a, i) => (
					<Answered key={`${a.question_id}-${i}`} a={a} n={i + 1} />
				))}
			</section>

			<div className="row">
				<Link to="/journey" className="btn">
					See the journey <span className="arrow">↗</span>
				</Link>
				<Link to={`/practice/quiz/${encodeURIComponent(check.topic_id)}`} reloadDocument className="btn ghost">
					Check again
				</Link>
				{(topic?.task_count ?? 0) > 0 && (
					<Link to={`/practice/tasks/${encodeURIComponent(check.topic_id)}`} className="btn ghost">
						Written and hands-on tasks ({topic?.task_count})
					</Link>
				)}
				<Link to="/mastery" className="link">
					Mastery ↗
				</Link>
			</div>
		</div>
	);
}

function Answered({ a, n }: { a: CheckAsked; n: number }) {
	const right = a.score >= (a.kind === "mcq" ? 1 : passMark(a.kind));
	const q = a.options ?? null;
	return (
		<article className={`card practice-card practice-review-item ${right ? "is-right" : "is-wrong"}`}>
			<div className="spaced">
				<span className="pill">{`${two(n)} · ${RUNGS[a.rung - 1].name.toUpperCase()}`}</span>
				<span className="muted tiny">
					{a.kind === "mcq" ? (right ? "Correct" : "Not quite") : pct(a.score)}
					{a.confidence != null ? ` · you said ${CONFIDENCE[a.confidence].label.toLowerCase()}` : ""}
					{!a.counted ? " · not counted" : ""}
				</span>
			</div>
			<h3 style={{ marginTop: 8 }}>{a.title}</h3>
			{a.kind === "mcq" && q && (
				<div style={{ marginTop: 10 }}>
					{q.map((o) => {
						const mark = o.id === a.answer ? "is-right" : o.id === a.chosen ? "is-wrong" : "is-faded";
						return (
							<div key={o.id} className={`question-option ${mark}`}>
								<span className="option-letter">{o.id}</span>
								<OptionText text={o.text} />
								{o.id === a.answer ? <small className="practice-review-tag">Right answer</small> : o.id === a.chosen ? <small className="practice-review-tag">Your answer</small> : null}
							</div>
						);
					})}
				</div>
			)}
			{a.kind === "written" && a.criteria && (
				<ul className="work-criteria">
					{a.criteria.map((c) => (
						<li key={c.criterion}>
							<b>{c.met === "yes" ? "Met" : c.met === "partly" ? "Partly" : "Missed"}</b> · {c.criterion} <span className="muted">{c.comment}</span>
						</li>
					))}
				</ul>
			)}
			{a.kind === "practical" && a.attempt_id && (
				<p>
					<Link to={`/practice/q/${encodeURIComponent(a.question_id)}`} className="link">
						See the grader’s report ↗
					</Link>
				</p>
			)}
			{(a.explanation || a.feedback || (!a.counted && a.why)) && (
				<div className={`practice-feedback ${right ? "is-right" : "is-wrong"}`}>
					{a.explanation && <Markdown>{a.explanation}</Markdown>}
					{a.feedback && <p>{a.feedback}</p>}
					{!a.counted && a.why && <p>{a.why}.</p>}
				</div>
			)}
		</article>
	);
}
