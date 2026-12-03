/**
 * My Journey: the student's live roadmap as origami islands (components/journey-map, docs/fork-redesign
 * Phase 3). Each island is a skill and each stop a topic; a topic's modules are listed in its details. Only
 * roadmap work shows: the plan's semester islands are left out.
 *
 * The roadmap reloads when it changes (a decision in the chat, a reschedule, the tab coming back), and keeps
 * the map as it is when nothing did. `/journey?module=<id>` opens that module's details.
 */
import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router";
import JourneyMap from "@/components/journey-map";
import { parsePlan, type Plan, type PlanModule } from "@/components/journey-map/plan";
import { learnApi, type TopicPractice } from "@/lib/learn";
import { useMyBuddy } from "@/lib/use-my-buddy";
import { TracksPanel } from "./tracks";

export default function Journey() {
	const [plan, setPlan] = useState<Plan | null>(null);
	const [error, setError] = useState<string | null>(null);
	const focus = useSearchParams()[0].get("module");
	const [tracks, setTracks] = useState(false);
	const buddy = useMyBuddy();

	useEffect(() => {
		let live = true;
		const load = () =>
			learnApi.planMap().then(
				(raw) => {
					if (!live) return;
					const next = parsePlan(raw);
					// the same roadmap keeps the same object, so the map doesn't redraw for nothing
					setPlan((now) => (now && now.fingerprint && now.fingerprint === next.fingerprint ? now : next));
					setError(null);
				},
				(err: unknown) => live && setError(err instanceof Error ? err.message : "Could not load your roadmap"),
			);
		void load();
		const onVisible = () => document.visibilityState === "visible" && void load();
		window.addEventListener("plan-changed", load);
		document.addEventListener("visibilitychange", onVisible);
		return () => {
			live = false;
			window.removeEventListener("plan-changed", load);
			document.removeEventListener("visibilitychange", onVisible);
		};
	}, []);

	// Which topic each module is in: the actions need the topic for its quiz and practicals
	const topicOf = useMemo(() => {
		const out = new Map<string, string>();
		for (const skill of plan?.goal.variant.skills ?? []) for (const topic of skill.topics) for (const module of topic.modules) out.set(module.module_id, topic.topic_id);
		return out;
	}, [plan]);

	if (!plan) {
		return (
			<div className="fork-map journey-wait flex h-full items-center justify-center p-6 font-fork">
				{error ? <p role="alert">{error}</p> : <p>Drawing your map…</p>}
			</div>
		);
	}
	return (
		<div
			className="relative h-full"
			// the Tracks panel shares the details panel's corner: touching the map closes it
			onPointerDownCapture={(e) => tracks && !(e.target as Element).closest(".journey-tracks-dock") && setTracks(false)}
		>
			<JourneyMap
				plan={plan}
				title="My Journey"
				buddy={buddy}
				focus={focus}
				actions={(module) => <StopActions module={module} topic={topicOf.get(module.module_id) ?? ""} />}
				tools={
					// a domain roadmap (docs/domain-roadmaps) has tracks to add or take out
					plan.goal.goal_id.includes(":") && (
						<button type="button" className="journey-text-action" aria-haspopup="dialog" onClick={() => setTracks(true)}>
							Tracks
						</button>
					)
				}
			/>
			{tracks && (
				<div className="fork-map journey-tracks-dock">
					<TracksPanel onClose={() => setTracks(false)} />
				</div>
			)}
		</div>
	);
}

/** What a student can do at a module: take its test, or check & complete it; quiz the topic; its practicals. */
function StopActions({ module, topic }: { module: PlanModule; topic: string }) {
	const t = encodeURIComponent(topic);
	const quiz = (
		<Link to={`/practice/quiz/${t}?count=5`} className="journey-cta is-quiet">
			{module.status === "done" ? "Practise again" : "Take a quiz"}
		</Link>
	);
	if (module.kind === "test" && module.status !== "done") {
		return (
			<Link to={`/practice/quiz/${t}?task=${encodeURIComponent(module.module_id)}`} className="journey-cta">
				Start the test
			</Link>
		);
	}
	return (
		<>
			{module.status !== "done" && module.kind !== "test" && (
				// A module is completed by its check: MCQs, then one written answer (or, without questions, by marking it there)
				<Link to={`/check/module/${encodeURIComponent(module.module_id)}`} className="journey-cta">
					Check &amp; complete
				</Link>
			)}
			{quiz}
			<Practicals key={topic} topic={topic} />
		</>
	);
}

const TOOL: Record<string, string> = { cpp: "C++", code: "Code", sql: "SQL", notebook: "Notebook", dwsim: "DWSIM", freecad: "FreeCAD", openfoam: "OpenFOAM", manual: "Written" };

const SHOWN = 4;

/** The topic's hands-on tasks (code, SQL, notebook, simulation, written), from the question bank: the first few, then all */
function Practicals({ topic }: { topic: string }) {
	const [view, setView] = useState<TopicPractice | null>(null);
	const [all, setAll] = useState(false);
	useEffect(() => {
		let live = true;
		learnApi.practiceTopic(topic).then(
			(v) => live && setView(v),
			() => undefined, // no practice for this topic: show nothing
		);
		return () => {
			live = false;
		};
	}, [topic]);
	if (!view?.items.length) return null;
	const items = all ? view.items : view.items.slice(0, SHOWN);
	return (
		<div className="journey-practicals">
			<p>Hands-on tasks · {view.items.length}</p>
			<ul>
				{items.map((q) => (
					<li key={q.id}>
						<Link to={`/practice/q/${encodeURIComponent(q.id)}`}>
							<span>{q.title}</span>
							<small>
								{q.software === "code" && q.languages?.length ? q.languages.map((l) => (l === "cpp" ? "C++" : "Python")).join(" / ") : (TOOL[q.software] ?? q.software)}
								{q.last && (q.last.status === "graded" ? ` · ${Math.round((q.last.score ?? 0) * 100)}%` : ` · ${q.last.status}`)}
							</small>
						</Link>
					</li>
				))}
			</ul>
			{view.items.length > SHOWN && (
				<button type="button" className="journey-text-action" onClick={() => setAll(!all)}>
					{all ? "Show fewer" : `Show all ${view.items.length}`}
				</button>
			)}
		</div>
	);
}
