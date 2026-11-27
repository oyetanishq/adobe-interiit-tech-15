import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router";
import { Chip, ErrorNote, Loading, PageHeader, Panel } from "@/components/ui";
import { learnApi, type PracticeTopic } from "@/lib/learn";

/** Every topic with practice in the question bank, the goal's topics first. */
export default function Practice() {
	const [topics, setTopics] = useState<PracticeTopic[] | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [all, setAll] = useState(false);

	useEffect(() => {
		learnApi.practiceTopics().then(setTopics).catch((e: Error) => setError(e.message));
	}, []);

	const groups = useMemo(() => {
		const out = new Map<string, { skill: string; topics: PracticeTopic[] }>();
		for (const t of topics ?? []) {
			if (!all && !t.in_goal) continue;
			if (!out.has(t.skill_id)) out.set(t.skill_id, { skill: t.skill, topics: [] });
			out.get(t.skill_id)!.topics.push(t);
		}
		return [...out.values()];
	}, [topics, all]);

	return (
		<>
			<PageHeader
				eyebrow="Learn by doing"
				title="Practice"
				intro="Quizzes are graded instantly. Coding and simulation tasks are graded by running your work. Every result counts as evidence and can change your roadmap."
				actions={
					<label className="flex cursor-pointer items-center gap-2 text-xs">
						<input type="checkbox" checked={all} onChange={(e) => setAll(e.target.checked)} className="accent-[var(--color-map-route)]" /> Show topics outside my goal
					</label>
				}
			/>
			{error && <ErrorNote>{error}</ErrorNote>}
			{!topics && !error && <Loading />}
			<div className="grid gap-5 md:grid-cols-2">
				{groups.map((g) => (
					<Panel key={g.skill} title={g.skill}>
						<ul className="flex flex-col divide-y divide-dashed divide-map-ink/25">
							{g.topics.map((t) => (
								<li key={t.topic_id}>
									<Link to={`/practice/${encodeURIComponent(t.topic_id)}`} className="flex items-center justify-between gap-3 py-2 text-xs hover:text-map-route">
										<span className="font-bold">{t.name}</span>
										<span className="flex shrink-0 gap-1">
											{t.counts.mcq ? <Chip tone="plain">{t.counts.mcq} quiz</Chip> : null}
											{t.counts.practical ? <Chip tone="upcoming">{t.counts.practical} tasks</Chip> : null}
											{t.counts.written ? <Chip tone="upcoming">{t.counts.written} written</Chip> : null}
										</span>
									</Link>
								</li>
							))}
						</ul>
					</Panel>
				))}
			</div>
		</>
	);
}
