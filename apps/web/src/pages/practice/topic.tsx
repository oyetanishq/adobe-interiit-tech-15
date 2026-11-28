import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { PlayCircle } from "lucide-react";
import { Chip, ErrorNote, Loading, PageHeader, Panel } from "@/components/ui";
import { learnApi, type TopicPractice } from "@/lib/learn";
import { linkClass, primaryButtonClass } from "@/lib/styles";

const SOFTWARE: Record<string, string> = { cpp: "C++", code: "Code", sql: "SQL", notebook: "Notebook", dwsim: "DWSIM", freecad: "FreeCAD", openfoam: "OpenFOAM", manual: "Written" };
const LANGUAGE: Record<string, string> = { cpp: "C++", python: "Python" };

export default function PracticeTopicPage() {
	const { topicId = "" } = useParams();
	const [view, setView] = useState<TopicPractice | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [count, setCount] = useState(5);
	const navigate = useNavigate();

	useEffect(() => {
		learnApi.practiceTopic(topicId).then(setView).catch((e: Error) => setError(e.message));
	}, [topicId]);

	if (!view) return <>{error ? <ErrorNote>{error}</ErrorNote> : <Loading />}</>;
	return (
		<>
			<PageHeader back={<Link to="/practice" className={linkClass}>← All topics</Link>} eyebrow={view.skill} title={view.name} />
			{view.mcq_count > 0 && (
				<Panel title="Quiz">
					<div className="flex flex-wrap items-center justify-between gap-3">
						<p className="text-xs">Unseen questions first, then the ones you missed. Your score is recorded as evidence for this topic.</p>
						<div className="flex items-center gap-2">
							<select value={count} onChange={(e) => setCount(Number(e.target.value))} className="border-2 border-map-ink bg-white/60 px-2 py-1.5 text-xs" aria-label="Questions">
								{[3, 5, 10].map((n) => (
									<option key={n} value={n}>
										{n} questions
									</option>
								))}
							</select>
							<button type="button" onClick={() => navigate(`/practice/quiz/${encodeURIComponent(topicId)}?count=${count}`)} className={`${primaryButtonClass} flex items-center gap-2`}>
								<PlayCircle size={14} /> Start
							</button>
						</div>
					</div>
				</Panel>
			)}
			{view.items.length > 0 && (
				<Panel title="Hands-on tasks" flush>
					<ul className="divide-y divide-dashed divide-map-ink/25">
						{view.items.map((q) => (
							<li key={q.id}>
								<Link to={`/practice/q/${encodeURIComponent(q.id)}`} className="flex items-center justify-between gap-3 px-4 py-2.5 text-xs hover:bg-map-could/40">
									<span className="min-w-0">
										<span className="font-bold">{q.title}</span>
										{q.difficulty && <span className="text-map-muted"> · {q.difficulty}</span>}
									</span>
									<span className="flex shrink-0 gap-1">
										<Chip tone="plain">{q.software === "code" && q.languages?.length ? q.languages.map((l) => LANGUAGE[l] ?? l).join(" / ") : (SOFTWARE[q.software] ?? q.software)}</Chip>
										{q.last && (q.last.status === "graded" ? <Chip tone={(q.last.score ?? 0) >= 0.7 ? "done" : "alert"}>{Math.round((q.last.score ?? 0) * 100)}%</Chip> : <Chip tone="faint">{q.last.status}</Chip>)}
									</span>
								</Link>
							</li>
						))}
					</ul>
				</Panel>
			)}
		</>
	);
}
