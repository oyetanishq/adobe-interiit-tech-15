import { useEffect, useRef, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router";
import { McqCard, ShareBar } from "@/components/learn";
import { ErrorNote, Loading, PageHeader, Panel } from "@/components/ui";
import { learnApi, type Quiz, type QuizGraded } from "@/lib/learn";
import { buttonClass, linkClass } from "@/lib/styles";

/** A short quiz on one topic. From the roadmap (`?task=`) it also ticks off the planned test. */
export default function QuizPage() {
	const { topicId = "" } = useParams();
	const [params] = useSearchParams();
	const task = params.get("task") ?? undefined;
	const count = Number(params.get("count") ?? 5);
	const [quiz, setQuiz] = useState<Quiz | null>(null);
	const [index, setIndex] = useState(0);
	const [last, setLast] = useState<QuizGraded | null>(null);
	const [done, setDone] = useState<QuizGraded | null>(null);
	const [error, setError] = useState<string | null>(null);
	const started = useRef(false);

	useEffect(() => {
		if (started.current) return; // StrictMode would start two quizzes
		started.current = true;
		learnApi.startQuiz(topicId, count, task).then(setQuiz).catch((e: Error) => setError(e.message));
	}, [topicId, count, task]);

	if (error) return <ErrorNote>{error}</ErrorNote>;
	if (!quiz) return <Loading />;
	const q = quiz.questions[index];

	return (
		<>
			<PageHeader back={<Link to={`/practice/${encodeURIComponent(topicId)}`} className={linkClass}>← Topic</Link>} eyebrow={task ? "Planned test" : "Practice quiz"} title={q?.title.split(" · ")[0] ?? "Quiz"} />
			<Panel>
				{done ? (
					<div className="flex flex-col gap-3 text-xs">
						<p className="font-map-display text-4xl font-black text-map-route">{Math.round((done.score ?? 0) * 100)}%</p>
						<p>
							{(done.score ?? 0) >= 0.8
								? "Strong result: this topic now counts as shown. Your roadmap can skip what you already know."
								: (done.score ?? 0) < 0.5
									? "This one needs more work. Updating your roadmap will add a review of what comes before it."
									: "Getting there. Keep practising and test again."}
						</p>
						<p className="text-map-muted">The result is saved. Check the Home page to see how it changes your roadmap.</p>
						<div className="flex gap-2">
							<Link to="/" className={buttonClass}>
								Home
							</Link>
							<Link to="/mastery" className={buttonClass}>
								Mastery
							</Link>
						</div>
					</div>
				) : (
					q && (
						<div className="flex flex-col gap-4">
							<div className="flex items-center gap-3">
								<ShareBar value={index / quiz.questions.length} tone="here" />
								<span className="shrink-0 text-[11px]">
									{index + 1}/{quiz.questions.length}
								</span>
							</div>
							<McqCard
								key={q.id}
								question={q}
								nextLabel={index + 1 < quiz.questions.length ? "Next" : "See result"}
								onAnswer={async (opt, ms) => {
									const g = await learnApi.answerQuiz(quiz.quiz_id, q.id, opt, ms);
									setLast(g);
									return g;
								}}
								onNext={() => {
									if (last?.finished) setDone(last);
									else setIndex(index + 1);
								}}
							/>
						</div>
					)
				)}
			</Panel>
		</>
	);
}
