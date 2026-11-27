import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { Link } from "react-router";
import { ChevronRight, LocateFixed, Map as MapIcon, Maximize, Minus, Plus } from "lucide-react";
import "./map.css";

import { DetailPanel } from "./detail-panel";
import { formatDay, formatHours } from "./format";
import { buildLayout, type MapLayout, type MapModule, type MapSkill, type MapTopic } from "./layout";
import { LevelStepper } from "./level-stepper";
import { MapKey } from "./map-key";
import PlanMap, { PANEL_WIDTH, type Focus, type MapHandle } from "./plan-map";
import { ProposalCard } from "@/components/plan-bits";
import { learnApi, type Proposal } from "@/lib/learn";
import { parsePlan, type Level } from "./types";

/** Where the plan comes from. A file for now; the recommender's API later. */
const PLAN_URL = "/recommended-plan.json";

/**
 * A plan drawn as a map: zoomed out it shows the goal, zoomed in the modules. With no `load` it draws the
 * sample file (open to everyone). `live` is a student's own roadmap: it follows their progress, reloads when
 * the roadmap changes or the tab comes back into view, and each stop can be marked done or practised.
 */
async function loadSample(): Promise<unknown> {
	const response = await fetch(PLAN_URL);
	if (!response.ok) throw new Error(`Could not load the plan (${response.status})`);
	return response.json();
}

export default function RecommendedPlan({ load = loadSample, back = "/", live = false }: { load?: () => Promise<unknown>; back?: string; live?: boolean }) {
	// One drawing per island: the goal, and on a live map the semester islands. Keyed by island id.
	const [layouts, setLayouts] = useState<MapLayout[] | null>(null);
	const [islandId, setIslandId] = useState<string | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [tick, setTick] = useState(0); // bump to reload

	useEffect(() => {
		let active = true;
		load()
			.then((raw: unknown) => {
				if (!active) return;
				const main = parsePlan(raw);
				const plans = [main, ...(main.islands ?? []).map((island) => parsePlan(island))];
				// Rebuild a drawing only when its island, or the progress on it, changed
				setLayouts((old) =>
					plans.map((plan) => {
						const same = old?.find((l) => l.plan.island_id === plan.island_id);
						return same && plan.fingerprint && same.plan.fingerprint === plan.fingerprint ? same : buildLayout(plan);
					}),
				);
			})
			.catch((err: unknown) => active && setError(err instanceof Error ? err.message : "Could not load the plan"));
		return () => {
			active = false;
		};
	}, [load, tick]);

	// A live roadmap follows changes made elsewhere: an accepted chat proposal, another tab, a new day
	useEffect(() => {
		if (!live) return;
		const reload = () => setTick((t) => t + 1);
		const onVisible = () => document.visibilityState === "visible" && reload();
		window.addEventListener("plan-changed", reload);
		document.addEventListener("visibilitychange", onVisible);
		return () => {
			window.removeEventListener("plan-changed", reload);
			document.removeEventListener("visibilitychange", onVisible);
		};
	}, [live]);

	const layout = layouts?.find((l) => (l.plan.island_id ?? "goal") === (islandId ?? "goal")) ?? layouts?.[0] ?? null;
	if (!layout) {
		return (
			<div className={`flex items-center justify-center bg-map-sea p-6 font-map-mono text-sm text-map-ink ${live ? "h-full" : "h-dvh"}`}>
				{error ? <p role="alert">{error}</p> : <p>Drawing your map…</p>}
			</div>
		);
	}
	const chips =
		layouts && layouts.length > 1 ? (
			<nav aria-label="Islands" className="pointer-events-auto mb-3 inline-flex max-w-full flex-wrap gap-1 rounded-full border-2 border-map-ink bg-map-paper p-1 font-map-mono text-[11px] shadow-[3px_3px_0_var(--color-map-ink)]">
				{layouts.map((l) => {
					const id = l.plan.island_id ?? "goal";
					const on = id === (layout.plan.island_id ?? "goal");
					return (
						<button
							key={id}
							type="button"
							aria-pressed={on}
							onClick={() => setIslandId(id)}
							className={`cursor-pointer rounded-full px-3 py-1 whitespace-nowrap ${on ? "bg-map-route font-bold text-map-paper" : l.plan.kind === "semester" && !l.plan.current ? "text-map-muted hover:bg-map-could" : "hover:bg-map-could"}`}
						>
							{l.plan.label ?? l.plan.goal.name}
						</button>
					);
				})}
			</nav>
		) : null;
	return <PlanView key={layout.plan.island_id ?? "goal"} layout={layout} back={back} live={live} islands={chips} onChanged={() => setTick((t) => t + 1)} />;
}

function PlanView({ layout, back, live, islands, onChanged }: { layout: MapLayout; back: string; live: boolean; islands?: ReactNode; onChanged(): void }) {
	const map = useRef<MapHandle>(null);
	// After an action the drawing is rebuilt and the view resets; this is the stop to fly back to
	const refocus = useRef<string | null>(null);
	const [level, setLevel] = useState<Level>("goal");
	const [focus, setFocus] = useState<Focus>({ skillId: null, topicId: null });
	const [selectedId, setSelectedId] = useState<string | null>(null);
	const [keyOpen, setKeyOpen] = useState(() => window.innerWidth >= 768);

	const selected = layout.modules.find((stop) => stop.id === selectedId) ?? null;
	// The breadcrumb and key describe the open module if there is one, otherwise the middle of the view
	const place: Focus = selected ? { skillId: selected.skillId, topicId: selected.topicId } : focus;
	const skill = layout.skills.find((item) => item.id === place.skillId);
	const topic = skill?.topics.find((item) => item.id === place.topicId);

	const openModule = (stop: MapModule) => {
		setSelectedId(stop.id);
		map.current?.toPoint(stop.at, "modules", true);
	};
	const selectById = (id: string | null) => {
		const stop = layout.modules.find((item) => item.id === id);
		if (stop) openModule(stop);
		else setSelectedId(null);
	};
	const openSkill = (item: MapSkill) => map.current?.toBounds(item.bounds, "topics", selected !== null);
	const openTopic = (item: MapTopic) => map.current?.toBounds(item.bounds, "modules", selected !== null);
	const pickLevel = (target: Level) => {
		// From the whole-land views, head for where the student is rather than the middle of the land
		const far = level === "goal" || level === "variant";
		map.current?.toLevel(target, far ? (target === "variant" ? layout.land.at : layout.current?.at) : undefined);
	};

	useEffect(() => {
		const onKey = (event: KeyboardEvent) => {
			if (event.key === "Escape") setSelectedId(null);
		};
		window.addEventListener("keydown", onKey);
		return () => window.removeEventListener("keydown", onKey);
	}, []);

	// A rebuilt drawing starts zoomed out: go back to the stop that was open
	useEffect(() => {
		const id = refocus.current;
		refocus.current = null;
		const stop = id ? layout.modules.find((item) => item.id === id) : null;
		if (!stop) return;
		setSelectedId(stop.id);
		// After the new drawing's first resize callback, which resets the view and would cancel the flight
		const timer = window.setTimeout(() => map.current?.toPoint(stop.at, "modules", true), 80);
		return () => window.clearTimeout(timer);
	}, [layout]);

	const { goal } = layout.plan;
	const finish = layout.plan.finish_date ?? layout.modules.reduce((latest, { module }) => (module.last_day > latest ? module.last_day : latest), "");
	const afterAction = (id: string) => {
		refocus.current = id;
		onChanged();
	};

	return (
		<div className={`relative w-full overflow-hidden bg-map-sea text-map-ink ${live ? "h-full" : "h-dvh"}`}>
			<PlanMap ref={map} layout={layout} selectedId={selectedId} onLevel={setLevel} onFocus={setFocus} onSelect={selectById} />

			{/* Title: a poster heading over the whole land, a breadcrumb once the view moves in */}
			<header className="pointer-events-none absolute left-4 top-16 max-w-[calc(100%-2rem)] sm:top-4 sm:max-w-md">
				{islands && <div>{islands}</div>}
				{level === "goal" ? (
					<>
						<p className="pointer-events-auto inline-block font-map-mono text-[11px] uppercase tracking-[0.18em] text-map-muted">
							<Link to={back} className="hover:text-map-route">
								Learning Buddy
							</Link>
						</p>
						<h1 className="font-map-display text-6xl font-black uppercase leading-[0.86] text-map-route sm:text-7xl">
							{layout.plan.kind === "semester" ? layout.plan.goal.name.split(" ")[0] : live ? "Your" : "Recommended"}
							<br />
							{layout.plan.kind === "semester" ? layout.plan.goal.name.split(" ").slice(1).join(" ") : live ? "roadmap" : "plan"}
						</h1>
						<p className="mt-2 font-map-mono text-xs font-bold uppercase tracking-wider">
							{goal.name} · {goal.variant.name}
						</p>
						<p className="mt-1 font-map-mono text-[11px] leading-relaxed text-map-muted">
							{layout.totals.done} of {layout.totals.modules} stops done · {formatHours(layout.totals.minutesDone)} of {formatHours(layout.totals.minutes)}
							<br />
							Finishes {formatDay(finish)}
							{layout.plan.hard_date && <> · deadline {formatDay(layout.plan.hard_date)}</>}
							{layout.plan.exams?.map((exam) => (
								<span key={exam.what}>
									<br />
									{exam.what} {formatDay(exam.from)} – {formatDay(exam.to)}
								</span>
							))}
							{layout.plan.today && (
								<>
									<br />
									Today is {formatDay(layout.plan.today)}
								</>
							)}
						</p>
					</>
				) : (
					<h1 className="pointer-events-auto flex flex-wrap items-center gap-x-1 gap-y-0.5 border-2 border-map-ink bg-map-paper px-2.5 py-1.5 font-map-mono text-xs shadow-[3px_3px_0_var(--color-map-ink)]">
						<Link to={back} aria-label="Learning Buddy home" title="Learning Buddy" className="mr-1 text-map-route hover:text-map-ink">
							<MapIcon size={15} />
						</Link>
						<Crumb first onClick={() => map.current?.toLevel("goal")}>
							{goal.name}
						</Crumb>
						<Crumb onClick={() => map.current?.toLevel("variant", layout.land.at)}>{goal.variant.name}</Crumb>
						{skill && level !== "variant" && <Crumb onClick={() => openSkill(skill)}>{skill.skill.name}</Crumb>}
						{skill && topic && level === "modules" && <Crumb onClick={() => openTopic(topic)}>{topic.topic.name}</Crumb>}
					</h1>
				)}
			</header>

			<div className="absolute right-4 top-4">
				<LevelStepper level={level} onPick={pickLevel} />
			</div>

			<div className={`absolute bottom-4 left-4 ${selected ? "max-md:hidden" : ""}`}>
				<MapKey
					layout={layout}
					level={level}
					focus={place}
					selectedId={selectedId}
					open={keyOpen}
					onToggle={() => setKeyOpen((open) => !open)}
					onSkill={openSkill}
					onTopic={openTopic}
					onModule={openModule}
				/>
			</div>

			<div
				className={`absolute right-4 flex flex-col border-2 ${live ? "bottom-20" : "bottom-4"} border-map-ink bg-map-paper shadow-[3px_3px_0_var(--color-map-ink)] ${selected ? "max-md:hidden md:right-(--beside-panel)" : ""}`}
				style={{ "--beside-panel": `${PANEL_WIDTH + 32}px` } as CSSProperties}
			>
				<Control label="Zoom in" onClick={() => map.current?.zoomBy(1.6)}>
					<Plus size={18} />
				</Control>
				<Control label="Zoom out" onClick={() => map.current?.zoomBy(1 / 1.6)}>
					<Minus size={18} />
				</Control>
				<Control label="Show the whole plan" onClick={() => map.current?.toLevel("goal")}>
					<Maximize size={16} />
				</Control>
				{layout.current && (
					<Control label="Go to where you are" onClick={() => layout.current && openModule(layout.current)}>
						<LocateFixed size={17} />
					</Control>
				)}
			</div>

			{selected && (
				<div
					className="pointer-events-none absolute inset-x-0 bottom-0 flex max-h-[50%] flex-col md:inset-x-auto md:bottom-4 md:right-4 md:top-16 md:max-h-none md:w-(--panel)"
					style={{ "--panel": `${PANEL_WIDTH}px` } as CSSProperties}
				>
					<div className="pointer-events-auto flex min-h-0 flex-col">
						<DetailPanel
							layout={layout}
							stop={selected}
							onClose={() => setSelectedId(null)}
							onStop={openModule}
							onTopic={openTopic}
							actions={live ? <StopActions stop={selected} onDone={() => afterAction(selected.id)} /> : undefined}
						/>
					</div>
				</div>
			)}
		</div>
	);
}

function Crumb({ children, first, onClick }: { children: ReactNode; first?: boolean; onClick(): void }) {
	return (
		<span className="flex items-center gap-1">
			{!first && <ChevronRight size={12} className="text-map-muted" aria-hidden />}
			<button type="button" onClick={onClick} className="cursor-pointer text-left hover:text-map-route hover:underline">
				{children}
			</button>
		</span>
	);
}

function Control({ label, onClick, children }: { label: string; onClick(): void; children: ReactNode }) {
	return (
		<button type="button" aria-label={label} title={label} onClick={onClick} className="flex size-9 cursor-pointer items-center justify-center border-b-2 border-map-ink/25 last:border-b-0 hover:bg-map-could">
			{children}
		</button>
	);
}

const actionClass =
	"cursor-pointer border-2 border-map-ink px-3 py-1.5 text-[11px] font-bold uppercase tracking-wider shadow-[2px_2px_0_var(--color-map-ink)] active:translate-[2px] active:shadow-none disabled:pointer-events-none disabled:opacity-50";

/** What a student can do at a stop of their live roadmap. */
function StopActions({ stop, onDone }: { stop: MapModule; onDone(): void }) {
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);
	const { module } = stop;
	const topic = encodeURIComponent(stop.topicId);

	const markDone = async () => {
		setBusy(true);
		setError(null);
		try {
			await learnApi.done({ module_id: module.module_id, spent_minutes: module.minutes });
			onDone();
		} catch (err) {
			setError(err instanceof Error ? err.message : "Could not save");
		} finally {
			setBusy(false);
		}
	};

	if (module.kind === "study") {
		return (
			<Link to="/" className={`${actionClass} bg-map-paper`}>
				Today's blocks
			</Link>
		);
	}
	if (module.kind === "practice") {
		return <PracticeActions stop={stop} />;
	}
	if (module.status === "done") {
		return (
			<Link to={`/practice/${topic}`} className={`${actionClass} bg-map-paper`}>
				Practise again
			</Link>
		);
	}
	if (module.kind === "test") {
		return (
			<Link to={`/practice/quiz/${topic}?task=${encodeURIComponent(module.module_id)}`} className={`${actionClass} bg-map-route text-map-paper`}>
				Start the test
			</Link>
		);
	}
	return (
		<>
			<button type="button" disabled={busy} onClick={() => void markDone()} className={`${actionClass} bg-map-route text-map-paper`}>
				{busy ? "Saving…" : "Mark done"}
			</button>
			<Link to={`/practice/${topic}`} className={`${actionClass} bg-map-paper`}>
				Practise
			</Link>
			{error && <p className="w-full text-[11px] font-bold text-map-route">{error}</p>}
		</>
	);
}

/** An optional practice stop: start a quiz now, or add it to the plan through a preview card. */
function PracticeActions({ stop }: { stop: MapModule }) {
	const { module } = stop;
	const topic = module.topic_ref ?? stop.topicId;
	const [proposal, setProposal] = useState<Proposal | null>(null);
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);

	if (!module.can_practise) return <p className="text-[11px] text-map-muted">No quiz for this topic in the bank yet.</p>;
	const add = async () => {
		setBusy(true);
		setError(null);
		try {
			setProposal(await learnApi.addTestToPlan(topic));
		} catch (err) {
			setError(err instanceof Error ? err.message : "Could not prepare it");
		} finally {
			setBusy(false);
		}
	};
	return (
		<>
			<Link to={`/practice/quiz/${encodeURIComponent(topic)}?count=5`} className={`${actionClass} bg-map-route text-map-paper`}>
				Start a 5-question quiz
			</Link>
			{!proposal && (
				<button type="button" disabled={busy} onClick={() => void add()} className={`${actionClass} bg-map-paper`}>
					{busy ? "Preparing…" : "Add to my plan"}
				</button>
			)}
			{error && <p className="w-full text-[11px] font-bold text-map-route">{error}</p>}
			{proposal && (
				<div className="w-full">
					<ProposalCard proposal={proposal} />
				</div>
			)}
		</>
	);
}
