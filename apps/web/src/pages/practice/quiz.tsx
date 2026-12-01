/**
 * A short quiz on one topic, in the template's "Active practice" look (template/fork-react react/lesson-pages.jsx
 * PracticeLesson), and its result as "Lesson complete". From the roadmap (`?task=`) it is a planned test, and
 * finishing it completes that step. Styled by styles/fork-page.css and styles/practice.css.
 */
import { useEffect, useRef, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router";
import { Breadcrumb } from "@/components/breadcrumb";
import { topicCrumbs } from "@/lib/crumbs";
import { Markdown } from "@/components/markdown";
import { buddySrc } from "@/lib/buddy";
import { learnApi, type Graded, type Question, type Quiz, type QuizGraded } from "@/lib/learn";
import { useMyBuddy } from "@/lib/use-my-buddy";

const two = (n: number) => String(n).padStart(2, "0");

export default function QuizPage() {
	const { topicId = "" } = useParams();
	const [params] = useSearchParams();
	const task = params.get("task") ?? undefined;
	// no ?count: the session length the student chose at onboarding decides (5 by default)
	const count = params.get("count") ? Number(params.get("count")) : undefined;
	const [quiz, setQuiz] = useState<Quiz | null>(null);
	const [index, setIndex] = useState(0);
	const [last, setLast] = useState<QuizGraded | null>(null);
	const [done, setDone] = useState<QuizGraded | null>(null);
	const [results, setResults] = useState<(boolean | null)[]>([]); // per question: right, wrong, or not counted (null)
	const [error, setError] = useState<string | null>(null);
	const started = useRef(false);

	useEffect(() => {
		if (started.current) return; // StrictMode would start two quizzes
		started.current = true;
		learnApi.startQuiz(topicId, count, task).then(setQuiz, (e: Error) => setError(e.message));
	}, [topicId, count, task]);

	const q = quiz?.questions[index];
	const topic = quiz?.topic_name || "this topic";

	return (
		<div className="fork-container">
			<div className="fork-page practice-page">
				{done && quiz ? (
					<Result done={done} results={results} task={!!task} topic={topic} topicId={topicId} />
				) : (
					<>
						<div className="view-header">
							<div>
								<Breadcrumb items={quiz ? [...topicCrumbs(quiz.skill_name, quiz.topic_name, topicId), { label: task ? "Planned test" : "Quiz" }] : [{ label: task ? "Planned test" : "Quiz" }]} />
								<h1 className="h1">Give it a try.</h1>
								<p className="sub" style={{ margin: "4px 0 8px" }}>
									{task ? "This test is on your roadmap: finishing it completes the step. " : ""}
									{quiz && quiz.new < quiz.questions.length
										? `${quiz.new} of these ${quiz.questions.length} questions are new to you. Only a first attempt counts as evidence; the ones you have seen are practice.`
										: "New questions first. Each first attempt counts as evidence for this topic."}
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
									last={index + 1 >= quiz.questions.length}
									onAnswer={async (option, ms) => {
										const graded = await learnApi.answerQuiz(quiz.quiz_id, q.id, option, ms);
										setLast(graded);
										setResults((r) => Object.assign([...r], { [index]: graded.counted === false ? null : graded.correct }));
										return graded;
									}}
									onNext={() => {
										if (last?.finished) setDone(last);
										else setIndex(index + 1);
									}}
								/>
								<Steps quiz={quiz} index={index} results={results} topic={topic} />
							</div>
						)}
					</>
				)}
			</div>
		</div>
	);
}

/** One question: the template's practice card. The answer comes back from the server only after checking. */
function QuestionCard({
	question,
	number,
	total,
	task,
	last,
	onAnswer,
	onNext,
}: {
	question: Question;
	number: number;
	total: number;
	task: boolean;
	last: boolean;
	onAnswer: (optionId: string, responseMs: number) => Promise<Graded>;
	onNext: () => void;
}) {
	const [picked, setPicked] = useState<string | null>(null);
	const [graded, setGraded] = useState<Graded | null>(null);
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);
	const shownAt = useRef(0);
	useEffect(() => {
		shownAt.current = performance.now();
	}, [question.id]);

	const check = async () => {
		if (!picked) return;
		setBusy(true);
		setError(null);
		try {
			setGraded(await onAnswer(picked, Math.round(performance.now() - shownAt.current)));
		} catch (err) {
			setError(err instanceof Error ? err.message : "Couldn’t check the answer");
		} finally {
			setBusy(false);
		}
	};
	const state = (id: string) => {
		if (!graded) return id === picked ? "selected" : "";
		if (id === graded.correct_option_id) return "is-right";
		return id === picked ? "is-wrong" : "is-faded";
	};

	return (
		<div className="card practice-card">
			<div className="spaced">
				<span className="pill">{`QUESTION ${two(number)} OF ${two(total)}`}</span>
				<span className="muted tiny">{task ? "Planned test · Counts toward your roadmap" : "Low stakes · Active practice"}</span>
			</div>
			<div className="practice-question">
				<Markdown>{question.statement_md}</Markdown>
			</div>
			<p className="sub">Choose one answer, then check your thinking.</p>
			<div role="radiogroup" aria-label="Answers" style={{ marginTop: 14 }}>
				{question.options.map((o) => (
					<button key={o.id} type="button" role="radio" aria-checked={picked === o.id} disabled={!!graded} className={`question-option ${state(o.id)}`} onClick={() => setPicked(o.id)}>
						<span className="option-letter">{o.id}</span>
						<span>{o.text}</span>
					</button>
				))}
			</div>
			{graded && (
				<div className={`practice-feedback ${graded.correct ? "is-right" : "is-wrong"}`} role="status">
					<strong>{graded.correct ? "Correct" : `Not quite: the answer is ${graded.correct_option_id}`}</strong>
					{graded.counted === false && <p>{graded.why ?? "This answer isn’t counted"}.</p>}
					{graded.explanation && <p>{graded.explanation}</p>}
				</div>
			)}
			{error && (
				<p className="practice-note" role="alert">
					{error}
				</p>
			)}
			<div className="spaced" style={{ marginTop: 23 }}>
				<span className="muted small">Try it. Mistakes help us adjust your path.</span>
				{graded ? (
					<button type="button" className="btn" onClick={onNext}>
						{last ? "See my result" : "Next question"} <span aria-hidden>↗</span>
					</button>
				) : (
					<button type="button" className="btn" disabled={!picked || busy} onClick={() => void check()}>
						{busy ? "Checking…" : "Check my thinking"} <span aria-hidden>↗</span>
					</button>
				)}
			</div>
		</div>
	);
}

/** The side card: the quiz's questions as the template's lesson steps */
function Steps({ quiz, index, results, topic }: { quiz: Quiz; index: number; results: (boolean | null)[]; topic: string }) {
	return (
		<div className="card practice-steps">
			<div className="caption">Your quiz</div>
			<h3>{topic}</h3>
			{quiz.questions.map((question, i) => {
				const result = results[i];
				const answered = result !== undefined;
				return (
					<div className="listline" key={question.id}>
						{answered ? <span className={`check ${result === null ? "" : result ? "is-right" : "is-wrong"}`}>{result === null ? "·" : result ? "✓" : "✕"}</span> : <span className={`opencheck ${i === index ? "is-now" : ""}`}>{two(i + 1)}</span>}
						<div>
							<b style={{ color: i === index ? "light-dark(#42495d, #aab3ca)" : "light-dark(#75777d, #87898f)" }}>{`Question ${i + 1}`}</b>
							<div className="tiny muted">{answered ? (result === null ? "Not counted" : result ? "Correct" : "Not quite") : i === index ? "Now" : "Up next"}</div>
						</div>
					</div>
				);
			})}
			<p className="annot">Tip: each answer is saved as you go. Your buddy can explain any question.</p>
		</div>
	);
}

/** The result: the template's "Lesson complete" */
function Result({ done, results, task, topic, topicId }: { done: QuizGraded; results: (boolean | null)[]; task: boolean; topic: string; topicId: string }) {
	const buddy = useMyBuddy();
	const score = Math.round((done.score ?? 0) * 100);
	// What the answers did is the topic's state, not the quiz's score: one quiz never masters or fails a topic by itself
	const state = done.topic?.state;
	const title = state === "mastered" ? "Mastered." : state === "stuck" ? "Time for another way in." : (done.score ?? 0) >= 0.8 ? "Strong result." : (done.score ?? 0) < 0.5 ? "This one needs more work." : "Getting there.";
	const line = done.topic ? `${done.topic.state_label}: ${done.topic.reason}.` : "Keep practising, then test yourself again.";
	return (
		<div className="practice-done">
			<div className="practice-mascot">
				<img src={buddySrc("celebrating", buddy)} alt="" />
			</div>
			<div className="eyebrow">
				<span className="dot" />
				{task ? "Planned test, done" : (done.score ?? 0) < 0.5 ? "Practice saved" : "A small step, well done"}
			</div>
			<h1 className="display">{title}</h1>
			<p className="sub">{line}</p>
			<div className="grid3">
				<div className="card">
					<div className="caption">Score</div>
					<div className="stat">{score}%</div>
					<div className="annot">{topic}</div>
				</div>
				<div className="card soft">
					<div className="caption">Answers</div>
					<div className="stat">{`${two(results.filter((r) => r === true).length)}/${two(results.filter((r) => r !== null).length)}`}</div>
					<div className="annot">Correct, of those counted</div>
				</div>
				<div className="card lav">
					<div className="caption">This topic</div>
					<div className="stat">{done.topic?.state_label ?? "Saved"}</div>
					<div className="annot">{task ? "The roadmap step is complete" : "First attempts count toward My Growth"}</div>
				</div>
			</div>
			<div className="row">
				<Link to="/journey" className="btn">
					See the journey <span className="arrow">↗</span>
				</Link>
				<Link to={`/practice/quiz/${encodeURIComponent(topicId)}?count=5`} reloadDocument className="btn ghost">
					Try another quiz
				</Link>
				{(done.topic?.task_count ?? 0) > 0 && (
					<Link to={`/practice/tasks/${encodeURIComponent(topicId)}`} className="btn ghost">
						Try a hands-on task ({done.topic?.task_count})
					</Link>
				)}
				<Link to="/mastery" className="link">
					My Growth ↗
				</Link>
			</div>
		</div>
	);
}
