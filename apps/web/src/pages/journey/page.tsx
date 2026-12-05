/**
 * My Journey: the student's live roadmap as origami islands (components/journey-map, docs/fork-redesign
 * Phase 3). Each island is a skill and each stop a topic; a topic's modules are listed in its details. Only
 * roadmap work shows: the plan's semester islands are left out.
 *
 * The roadmap reloads when it changes (a decision in the chat, a reschedule, the tab coming back), and keeps
 * the map as it is when nothing did. `/journey?module=<id>` opens that module's details.
 */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { ADD_TRACKED_GOAL } from "@/lib/guidance";
import { Decision } from "@/components/buddy/chat";
import JourneyMap from "@/components/journey-map";
import { parsePlan, type Plan, type PlanModule } from "@/components/journey-map/plan";
import { knowsApi } from "@/lib/knows";
import { learnApi, type Proposal, type TopicPractice } from "@/lib/learn";
import { useMyBuddy } from "@/lib/use-my-buddy";
import { TracksPanel } from "./tracks";

export default function Journey() {
	const [plan, setPlan] = useState<Plan | null>(null);
	const [error, setError] = useState<string | null>(null);
	const focus = useSearchParams()[0].get("module");
	const [tracks, setTracks] = useState(false);
	const buddy = useMyBuddy();

	const live = useRef(true);
	const load = useCallback(
		() =>
			learnApi.planMap().then(
				(raw) => {
					if (!live.current) return;
					const next = parsePlan(raw);
					// the same roadmap keeps the same object, so the map doesn't redraw for nothing
					setPlan((now) => (now && now.fingerprint && now.fingerprint === next.fingerprint ? now : next));
					setError(null);
				},
				(err: unknown) => live.current && setError(err instanceof Error ? err.message : "Could not load your roadmap"),
			),
		[],
	);
	useEffect(() => {
		live.current = true;
		void load();
		const onPlan = () => void load();
		const onVisible = () => document.visibilityState === "visible" && void load();
		window.addEventListener("plan-changed", onPlan);
		document.addEventListener("visibilitychange", onVisible);
		return () => {
			live.current = false;
			window.removeEventListener("plan-changed", onPlan);
			document.removeEventListener("visibilitychange", onVisible);
		};
	}, [load]);
	// "Stop" on the focus chip: its card opens in the panel corner, where there is room for it
	const stop = useFocusCard(load);

	// Which topic each module is in: the actions need the topic for its quiz and practicals
	const topicOf = useMemo(() => {
		const out = new Map<string, string>();
		for (const skill of plan?.goal.variant.skills ?? []) for (const topic of skill.topics) for (const module of topic.modules) out.set(module.module_id, topic.topic_id);
		return out;
	}, [plan]);

	if (!plan) {
		return (
			<div className="fork-map journey-wait flex h-full items-center justify-center p-6 font-fork">
				{error ? (
					<div className="space-y-3 text-center">
						<p role="alert">{error.startsWith("No roadmap yet") ? "No roadmap yet. A roadmap comes with a tracked goal." : error}</p>
						{error.startsWith("No roadmap yet") && (
							<p>
								{/* a student with only a guided goal (docs/guidance-goals/README.md) has a Goal page instead */}
								<Link to="/goal" className="underline">
									Your Goal page
								</Link>
								{" · "}
								<Link to={ADD_TRACKED_GOAL} className="underline">
									Add a tracked goal
								</Link>
							</p>
						)}
					</div>
				) : (
					<p>Drawing your map…</p>
				)}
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
				topicActions={(topic) => <FocusAction key={topic} topic={topic} current={plan.focus?.topic_id ?? null} reload={load} />}
				tools={
					<>
						{plan.focus && (
							<span className="journey-focus">
								<span>Studying {plan.focus.name} first</span>
								<button type="button" className="journey-text-action" disabled={stop.busy} onClick={() => void stop.ask("")}>
									Stop
								</button>
							</span>
						)}
						{
							// a domain roadmap (docs/roadmap/domain-roadmaps.md) has tracks to add or take out
							plan.goal.goal_id.includes(":") && (
								<button type="button" className="journey-text-action" aria-haspopup="dialog" onClick={() => setTracks(true)}>
									Goal &amp; tracks
								</button>
							)
						}
					</>
				}
			/>
			{tracks && (
				<div className="fork-map journey-tracks-dock">
					<TracksPanel onClose={() => setTracks(false)} />
				</div>
			)}
			{!tracks && (stop.card || stop.error) && (
				<div className="fork-map journey-tracks-dock">
					<section className="journey-dialog journey-tracks" role="dialog" aria-label="Stop studying first">
						<header>
							<div>
								<p className="journey-tracks-over">{plan.focus ? `Studying ${plan.focus.name} first` : "Your roadmap"}</p>
								<h2>Back to the usual order</h2>
							</div>
							<button type="button" className="journey-dialog-close" aria-label="Close" onClick={stop.close}>
								<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden>
									<path d="M6 6l12 12M18 6 6 18" />
								</svg>
							</button>
						</header>
						<div className="journey-dialog-body">{stop.shown}</div>
					</section>
				</div>
			)}
		</div>
	);
}

/** Make a focus card (tools.focus_topic): the topic and what it needs first move to the front of the roadmap.
 * Nothing changes until the card is accepted; accepting it reloads the map here (not only through "plan-changed"). */
function useFocusCard(reload: () => Promise<unknown>) {
	const [card, setCard] = useState<Proposal | null>(null);
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);
	const ask = async (topic: string) => {
		setBusy(true);
		setError(null);
		try {
			setCard(await knowsApi.propose({ tool: "focus_topic", args: { topic_id: topic } }));
		} catch (e) {
			setError(e instanceof Error ? e.message : "Couldn’t prepare that change");
		} finally {
			setBusy(false);
		}
	};
	const shown = (
		<>
			{error && (
				<p className="journey-note" role="alert">
					{error}
				</p>
			)}
			{card && (
				<div className="journey-focus-card">
					<Decision
						key={card.id}
						proposal={card}
						onDecided={(accepted) => {
							setCard(null);
							if (accepted) void reload();
						}}
					/>
				</div>
			)}
		</>
	);
	const close = () => {
		setCard(null);
		setError(null);
	};
	return { ask, busy, card, error, shown, close };
}

/** "Study this first" in a topic's details; on the topic being studied first, the way back to the usual order */
function FocusAction({ topic, current, reload }: { topic: string; current: string | null; reload: () => Promise<unknown> }) {
	const { ask, busy, card, shown } = useFocusCard(reload);
	const studying = topic === current;
	return (
		<>
			{studying && <p className="journey-note">You’re studying this first. It goes back to the usual order once it’s done.</p>}
			{!card && (
				<button type="button" className="journey-cta is-quiet" disabled={busy} onClick={() => void ask(studying ? "" : topic)}>
					{studying ? "Stop studying it first" : "Study this first"}
				</button>
			)}
			{shown}
		</>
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
