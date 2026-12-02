/**
 * A short quiz on one topic, in the template's "Active practice" look (template/fork-react react/lesson-pages.jsx
 * PracticeLesson), and its result as "Lesson complete". One question at a time, with Back and Next: the answers stay
 * on the page until Finish, then all go to the server, and the right answers are shown together, with the time each
 * question took (all its visits added up). A timer shows the time on
 * the question and on the whole quiz. From the roadmap (`?task=`) it is a planned test, and finishing it completes
 * that step. Styled by styles/fork-page.css and styles/practice.css.
 */
import { useEffect, useRef, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router";
import { Breadcrumb } from "@/components/breadcrumb";
import { Markdown } from "@/components/markdown";
import { OptionText } from "@/components/option-text";
import { buddySrc } from "@/lib/buddy";
import { topicCrumbs } from "@/lib/crumbs";
import { learnApi, type Question, type Quiz, type QuizGraded } from "@/lib/learn";
import { useMyBuddy } from "@/lib/use-my-buddy";

const two = (n: number) => String(n).padStart(2, "0");
/** 0:42, 3:05 */
const clock = (ms: number) => {
	const sec = Math.max(0, Math.floor(ms / 1000));
	return `${Math.floor(sec / 60)}:${two(sec % 60)}`;
};
/** 42 s, 3 min 5 s */
const spoken = (ms: number) => {
	const sec = Math.max(0, Math.round(ms / 1000));
	return sec < 60 ? `${sec} s` : `${Math.floor(sec / 60)} min${sec % 60 ? ` ${sec % 60} s` : ""}`;
};

/** One answer, kept until the end: what was picked, what the server said, and how long it took */
interface Answer {
	picked: string;
	graded: QuizGraded;
	ms: number;
}

/** The time now (performance.now), updated every half second while running, for the timers */
function useNow(running: boolean): number {
	const [now, setNow] = useState(0);
	useEffect(() => {
		if (!running) return;
		const t = window.setInterval(() => setNow(performance.now()), 500);
		return () => window.clearInterval(t);
	}, [running]);
	return now;
}

export default function QuizPage() {
	const { topicId = "" } = useParams();
	const [params] = useSearchParams();
	const task = params.get("task") ?? undefined;
	// no ?count: the session length the student chose at onboarding decides (5 by default)
	const count = params.get("count") ? Number(params.get("count")) : undefined;
	const [quiz, setQuiz] = useState<Quiz | null>(null);
	const [index, setIndex] = useState(0);
	// per question id: the option picked, the time spent on it so far, and the server's grading once sent
	const [picks, setPicks] = useState<Record<string, string>>({});
	const [times, setTimes] = useState<Record<string, number>>({});
	const [graded, setGraded] = useState<Record<string, QuizGraded>>({});
	const [busy, setBusy] = useState(false);
	const [done, setDone] = useState(false);
	const [error, setError] = useState<string | null>(null);
	const started = useRef(false);
	// when the quiz and the question on screen began (performance.now)
	const [quizAt, setQuizAt] = useState(0);
	const [questionAt, setQuestionAt] = useState(0);
	const now = useNow(!!quiz && !done);

	useEffect(() => {
		if (started.current) return; // StrictMode would start two quizzes
		started.current = true;
		learnApi.startQuiz(topicId, count, task).then(
			(qz) => {
				const t = performance.now();
				setQuizAt(t);
				setQuestionAt(t);
				setQuiz(qz);
			},
			(e: Error) => setError(e.message),
		);
	}, [topicId, count, task]);

	const q = quiz?.questions[index];
	const topic = quiz?.topic_name || "this topic";
	const last = !!quiz && index + 1 >= quiz.questions.length;
	const answers: Answer[] = (quiz?.questions ?? []).flatMap((x) => (graded[x.id] ? [{ picked: picks[x.id], graded: graded[x.id], ms: times[x.id] ?? 0 }] : []));

	/** Leave the question on screen for another: its time so far is added to its total */
	const go = (to: number) => {
		if (!q) return {};
		const t = performance.now();
		const all = { ...times, [q.id]: (times[q.id] ?? 0) + Math.round(t - questionAt) };
		setTimes(all);
		setQuestionAt(t);
		setIndex(to);
		return all;
	};
	/** Finish: send every answer in order (ones already sent, on a retry after an error, are skipped) */
	const finish = async () => {
		if (!quiz) return;
		const all = go(index);
		setBusy(true);
		setError(null);
		const got = { ...graded };
		try {
			for (const x of quiz.questions) {
				if (got[x.id]) continue;
				got[x.id] = await learnApi.answerQuiz(quiz.quiz_id, x.id, picks[x.id], all[x.id] ?? 0);
				setGraded({ ...got });
			}
			setDone(true);
		} catch (e) {
			setError(e instanceof Error ? e.message : "Couldn’t save your answers; try Finish again");
		} finally {
			setBusy(false);
		}
	};

	return (
		<div className="fork-container">
			<div className="fork-page practice-page">
				{done && quiz ? (
					<Result quiz={quiz} answers={answers} task={!!task} topic={topic} topicId={topicId} />
				) : (
					<>
						<div className="view-header">
							<div>
								<Breadcrumb items={quiz ? [...topicCrumbs(quiz.skill_name, quiz.topic_name, topicId), { label: task ? "Planned test" : "Quiz" }] : [{ label: task ? "Planned test" : "Quiz" }]} />
								<h1 className="h1">Give it a try.</h1>
								<p className="sub" style={{ margin: "4px 0 8px" }}>
									{task ? "This test is on your roadmap: finishing it completes the step. " : ""}
									Answer each question and move on; you’ll see the right answers at the end.{" "}
									{quiz && quiz.new < quiz.questions.length
										? `${quiz.new} of these ${quiz.questions.length} are new to you; only a first attempt counts as evidence.`
										: "Each first attempt counts as evidence for this topic."}
								</p>
							</div>
							<Link to="/journey" className="btn ghost sm">
								Back to My Journey <span className="arrow">↗</span>
							</Link>
						</div>
						{error && (
							<p className="practice-note" role="alert">
								{error}
							</p>
						)}
						{!quiz && !error && <p className="practice-note">Preparing your questions…</p>}
						{quiz && q && (
							<div className="lesson-panel">
								<QuestionCard
									key={q.id}
									question={q}
									number={index + 1}
									total={quiz.questions.length}
									task={!!task}
									last={last}
									busy={busy}
									picked={picks[q.id] ?? null}
									elapsed={(times[q.id] ?? 0) + Math.max(0, now - questionAt)}
									onPick={(id) => setPicks((p) => ({ ...p, [q.id]: id }))}
									onBack={index > 0 ? () => go(index - 1) : undefined}
									onNext={() => (last ? void finish() : go(index + 1))}
								/>
								<Steps quiz={quiz} index={index} picks={picks} times={times} topic={topic} total={Math.max(0, now - quizAt)} onJump={busy ? undefined : (i) => go(i)} />
							</div>
						)}
					</>
				)}
			</div>
		</div>
	);
}

/** One question: the template's practice card. Pick, then Next (or Back); nothing is marked until the end. */
function QuestionCard({
	question,
	number,
	total,
	task,
	last,
	busy,
	picked,
	elapsed,
	onPick,
	onBack,
	onNext,
}: {
	question: Question;
	number: number;
	total: number;
	task: boolean;
	last: boolean;
	busy: boolean;
	picked: string | null;
	elapsed: number;
	onPick: (optionId: string) => void;
	onBack?: () => void;
	onNext: () => void;
}) {
	return (
		<div className="card practice-card">
			<div className="spaced">
				<span className="pill">{`QUESTION ${two(number)} OF ${two(total)}`}</span>
				<span className="practice-timer" aria-label={`Time on this question: ${spoken(elapsed)}`}>
					<span aria-hidden>⏱</span> {clock(elapsed)}
				</span>
			</div>
			<div className="practice-question">
				<Markdown>{question.statement_md}</Markdown>
			</div>
			<p className="sub">{task ? "Planned test · counts toward your roadmap. " : ""}Choose one answer, then go on. You can go back and change it until you finish.</p>
			<div role="radiogroup" aria-label="Answers" style={{ marginTop: 14 }}>
				{question.options.map((o) => (
					<button key={o.id} type="button" role="radio" aria-checked={picked === o.id} disabled={busy} className={`question-option ${picked === o.id ? "selected" : ""}`} onClick={() => onPick(o.id)}>
						<span className="option-letter">{o.id}</span>
						<OptionText text={o.text} />
					</button>
				))}
			</div>
			<div className="spaced" style={{ marginTop: 23 }}>
				{onBack ? (
					<button type="button" className="btn ghost" disabled={busy} onClick={onBack}>
						<span aria-hidden>←</span> Back
					</button>
				) : (
					<span className="muted small">No rush: take the time you need.</span>
				)}
				<button type="button" className="btn" disabled={!picked || busy} onClick={onNext}>
					{busy ? "Saving…" : last ? "Finish and see answers" : "Next question"} <span aria-hidden>↗</span>
				</button>
			</div>
		</div>
	);
}

/** The side card: the quiz's questions as the template's lesson steps, with the time on each; an answered one can be
 * opened again. No right or wrong yet. */
function Steps({
	quiz,
	index,
	picks,
	times,
	topic,
	total,
	onJump,
}: {
	quiz: Quiz;
	index: number;
	picks: Record<string, string>;
	times: Record<string, number>;
	topic: string;
	total: number;
	onJump?: (i: number) => void;
}) {
	return (
		<div className="card practice-steps">
			<div className="spaced">
				<div className="caption">Your quiz</div>
				<span className="practice-timer is-total" aria-label={`Total time: ${spoken(total)}`}>
					Total {clock(total)}
				</span>
			</div>
			<h3>{topic}</h3>
			{quiz.questions.map((question, i) => {
				const answered = !!picks[question.id];
				// any answered question, and the first one not yet answered, can be opened
				const open = onJump && i !== index && (answered || quiz.questions.slice(0, i).every((x) => picks[x.id]));
				const body = (
					<>
						{answered && i !== index ? <span className="check">✓</span> : <span className={`opencheck ${i === index ? "is-now" : ""}`}>{two(i + 1)}</span>}
						<div>
							<b style={{ color: i === index ? "light-dark(#42495d, #aab3ca)" : "light-dark(#75777d, #87898f)" }}>{`Question ${i + 1}`}</b>
							<div className="tiny muted">
								{i === index ? "Now" : answered ? `Answered${times[question.id] ? ` · ${spoken(times[question.id])}` : ""}` : "Up next"}
							</div>
						</div>
					</>
				);
				return open ? (
					<button type="button" className="listline practice-step-jump" key={question.id} onClick={() => onJump(i)}>
						{body}
					</button>
				) : (
					<div className="listline" key={question.id}>
						{body}
					</div>
				);
			})}
			<p className="annot">Your answers are sent when you finish. The right answers come then.</p>
		</div>
	);
}

/** The result: the template's "Lesson complete", the time, and every question with its right answer */
function Result({ quiz, answers, task, topic, topicId }: { quiz: Quiz; answers: Answer[]; task: boolean; topic: string; topicId: string }) {
	const buddy = useMyBuddy();
	const done = answers[answers.length - 1]?.graded;
	const score = Math.round((done?.score ?? 0) * 100);
	const counted = answers.filter((a) => a.graded.counted !== false);
	const right = counted.filter((a) => a.graded.correct).length;
	const time = answers.reduce((t, a) => t + a.ms, 0);
	// What the answers did is the topic's state, not the quiz's score: one quiz never masters or fails a topic by itself
	const state = done?.topic?.state;
	const title = state === "mastered" ? "Mastered." : state === "stuck" ? "Time for another way in." : (done?.score ?? 0) >= 0.8 ? "Strong result." : (done?.score ?? 0) < 0.5 ? "This one needs more work." : "Getting there.";
	const line = done?.topic ? `${done.topic.state_label}: ${done.topic.reason}.` : "Keep practising, then test yourself again.";
	return (
		<div className="practice-done">
			<div className="practice-mascot">
				<img src={buddySrc("celebrating", buddy)} alt="" />
			</div>
			<div className="eyebrow">
				<span className="dot" />
				{task ? "Planned test, done" : (done?.score ?? 0) < 0.5 ? "Practice saved" : "A small step, well done"}
			</div>
			<h1 className="display">{title}</h1>
			<p className="sub">{line}</p>
			<div className="grid3 grid4">
				<div className="card">
					<div className="caption">Score</div>
					<div className="stat">{score}%</div>
					<div className="annot">{topic}</div>
				</div>
				<div className="card soft">
					<div className="caption">Answers</div>
					<div className="stat">{`${two(right)}/${two(counted.length)}`}</div>
					<div className="annot">Correct, of those counted</div>
				</div>
				<div className="card">
					<div className="caption">Time</div>
					<div className="stat">{clock(time)}</div>
					<div className="annot">About {spoken(answers.length ? time / answers.length : 0)} a question</div>
				</div>
				<div className="card lav">
					<div className="caption">This topic</div>
					<div className="stat">{done?.topic?.state_label ?? "Saved"}</div>
					<div className="annot">{task ? "The roadmap step is complete" : "First attempts count toward Mastery"}</div>
				</div>
			</div>

			<section className="practice-review" aria-labelledby="practice-review-title">
				<h2 id="practice-review-title">Your answers</h2>
				{quiz.questions.map((question, i) => {
					const a = answers[i];
					if (!a) return null;
					const g = a.graded;
					return (
						<article key={question.id} className={`card practice-card practice-review-item ${g.correct ? "is-right" : "is-wrong"}`}>
							<div className="spaced">
								<span className="pill">{`QUESTION ${two(i + 1)}`}</span>
								<span className="muted tiny">
									{g.correct ? "Correct" : "Not quite"} · {spoken(a.ms)}
									{g.counted === false ? " · not counted" : ""}
								</span>
							</div>
							<div className="practice-question">
								<Markdown>{question.statement_md}</Markdown>
							</div>
							<div style={{ marginTop: 10 }}>
								{question.options.map((o) => {
									const mark = o.id === g.correct_option_id ? "is-right" : o.id === a.picked ? "is-wrong" : "is-faded";
									return (
										<div key={o.id} className={`question-option ${mark}`}>
											<span className="option-letter">{o.id}</span>
											<OptionText text={o.text} />
											{o.id === g.correct_option_id ? <small className="practice-review-tag">Right answer</small> : o.id === a.picked ? <small className="practice-review-tag">Your answer</small> : null}
										</div>
									);
								})}
							</div>
							{(g.explanation || (g.counted === false && g.why)) && (
								<div className={`practice-feedback ${g.correct ? "is-right" : "is-wrong"}`}>
									{g.explanation && <Markdown>{g.explanation}</Markdown>}
									{g.counted === false && <p>{g.why ?? "This answer isn’t counted"}.</p>}
								</div>
							)}
						</article>
					);
				})}
			</section>

			<div className="row">
				<Link to="/journey" className="btn">
					See the journey <span className="arrow">↗</span>
				</Link>
				<Link to={`/practice/quiz/${encodeURIComponent(topicId)}?count=5`} reloadDocument className="btn ghost">
					Try another quiz
				</Link>
				{(done?.topic?.task_count ?? 0) > 0 && (
					<Link to={`/practice/tasks/${encodeURIComponent(topicId)}`} className="btn ghost">
						Try a hands-on task ({done?.topic?.task_count})
					</Link>
				)}
				<Link to="/mastery" className="link">
					Mastery ↗
				</Link>
			</div>
		</div>
	);
}
