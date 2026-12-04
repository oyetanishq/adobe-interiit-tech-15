/**
 * A topic's hands-on tasks (code, SQL, a notebook, a simulation, a written answer) as a list. The quiz of a topic
 * has its own page; this one is where Mastery and a quiz's result send a student who wants to do a task.
 * A task passed at its first full submit is what takes a mastered topic to level 3. In the quiz page's look.
 */
import { useEffect, useState } from "react";
import { Link, useParams } from "react-router";
import { Breadcrumb } from "@/components/breadcrumb";
import { learnApi, passMark, type TopicPractice } from "@/lib/learn";

const two = (n: number) => String(n).padStart(2, "0");
const KIND: Record<string, string> = { code: "Coding task", sql: "SQL task", notebook: "Notebook task", dwsim: "DWSIM task", freecad: "FreeCAD task", openfoam: "OpenFOAM task", manual: "Written answer" };

export default function TopicTasks() {
	const { topicId = "" } = useParams();
	const [topic, setTopic] = useState<TopicPractice | null>(null);
	const [error, setError] = useState<string | null>(null);

	useEffect(() => {
		learnApi.practiceTopic(topicId).then(setTopic, (e: Error) => setError(e.message));
	}, [topicId]);

	return (
		<div className="fork-container">
			<div className="fork-page practice-page">
				<div className="view-header">
					<div>
						<Breadcrumb items={topic ? [{ label: topic.skill, to: "/mastery" }, { label: topic.name, to: topic.mcq_count ? `/practice/quiz/${encodeURIComponent(topicId)}` : undefined }, { label: "Hands-on tasks" }] : [{ label: "Hands-on tasks" }]} />
						<h1 className="h1">{topic ? topic.name : "Loading…"}</h1>
						<p className="sub" style={{ margin: "4px 0 8px" }}>
							Pick any task. A “Run” is practice; the first full submit of a task is the one that counts as evidence.
						</p>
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
				{topic && (
					<div className="card practice-card">
						<div className="spaced">
							<span className="pill">{`${two(topic.items.length)} TASKS`}</span>
							{topic.items.some((i) => i.story) && (
								<Link to={`/practice/cases/${encodeURIComponent(topic.items.find((i) => i.story)!.story!.case_id)}`} className="link">
									Open the SQL case board ↗
								</Link>
							)}
							{topic.mcq_count > 0 && (
								<Link to={`/practice/quiz/${encodeURIComponent(topicId)}`} className="link">
									Take this topic’s quiz ↗
								</Link>
							)}
						</div>
						{topic.items.length === 0 && <p className="sub">The bank has no hands-on task for this topic yet.</p>}
						{topic.items.map((item, i) => (
							<div className="listline set-task" key={item.id}>
								<span className={item.last?.status === "graded" ? `check ${(item.last.score ?? 0) >= passMark(item.kind) ? "is-right" : "is-wrong"}` : "opencheck"}>{two(i + 1)}</span>
								<div>
									<b>{item.title}</b>
									<div className="tiny muted">
										{item.story ? `${item.story.case_title}${item.story.chapter ? `, case file ${item.story.chapter}` : " · debrief"} · ` : ""}
										{KIND[item.software] ?? item.software}
										{item.difficulty ? ` · ${item.difficulty}` : ""}
										{item.languages?.length ? ` · ${item.languages.join(", ")}` : ""}
										{item.last ? ` · last try: ${item.last.status === "graded" ? `${Math.round((item.last.score ?? 0) * 100)}%` : item.last.status}` : " · not tried yet"}
									</div>
								</div>
								<Link to={`/practice/q/${encodeURIComponent(item.id)}`} className="btn ghost sm">
									{item.last ? "Open again" : "Open task"} <span className="arrow">↗</span>
								</Link>
							</div>
						))}
					</div>
				)}
			</div>
		</div>
	);
}
