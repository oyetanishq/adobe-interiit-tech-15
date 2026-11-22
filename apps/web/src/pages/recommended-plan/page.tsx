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
import { parsePlan, type Level } from "./types";

/** Where the plan comes from. A file for now; the recommender's API later. */
const PLAN_URL = "/recommended-plan.json";

/** The recommended plan drawn as a map: zoomed out it shows the goal, zoomed in the modules. Open to everyone. */
export default function RecommendedPlan() {
	const [layout, setLayout] = useState<MapLayout | null>(null);
	const [error, setError] = useState<string | null>(null);

	useEffect(() => {
		fetch(PLAN_URL)
			.then((response) => {
				if (!response.ok) throw new Error(`Could not load the plan (${response.status})`);
				return response.json();
			})
			.then((raw: unknown) => setLayout(buildLayout(parsePlan(raw))))
			.catch((err: unknown) => setError(err instanceof Error ? err.message : "Could not load the plan"));
	}, []);

	if (!layout) {
		return (
			<main className="flex h-dvh items-center justify-center bg-map-sea p-6 font-map-mono text-sm text-map-ink">
				{error ? <p role="alert">{error}</p> : <p>Drawing your map…</p>}
			</main>
		);
	}
	return <PlanView layout={layout} />;
}

function PlanView({ layout }: { layout: MapLayout }) {
	const map = useRef<MapHandle>(null);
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

	const { goal } = layout.plan;
	const finish = layout.modules.reduce((latest, { module }) => (module.last_day > latest ? module.last_day : latest), "");

	return (
		<main className="relative h-dvh w-full overflow-hidden bg-map-sea text-map-ink">
			<PlanMap ref={map} layout={layout} selectedId={selectedId} onLevel={setLevel} onFocus={setFocus} onSelect={selectById} />

			{/* Title: a poster heading over the whole land, a breadcrumb once the view moves in */}
			<header className="pointer-events-none absolute left-4 top-16 max-w-[calc(100%-2rem)] sm:top-4 sm:max-w-md">
				{level === "goal" ? (
					<>
						<p className="pointer-events-auto inline-block font-map-mono text-[11px] uppercase tracking-[0.18em] text-map-muted">
							<Link to="/" className="hover:text-map-route">
								Learning Buddy
							</Link>
						</p>
						<h1 className="font-map-display text-6xl font-black uppercase leading-[0.86] text-map-route sm:text-7xl">
							Recommended
							<br />
							plan
						</h1>
						<p className="mt-2 font-map-mono text-xs font-bold uppercase tracking-wider">
							{goal.name} · {goal.variant.name}
						</p>
						<p className="mt-1 font-map-mono text-[11px] leading-relaxed text-map-muted">
							{layout.totals.done} of {layout.totals.modules} stops done · {formatHours(layout.totals.minutesDone)} of {formatHours(layout.totals.minutes)}
							<br />
							Finishes {formatDay(finish)}
							{layout.plan.hard_date && <> · deadline {formatDay(layout.plan.hard_date)}</>}
						</p>
					</>
				) : (
					<h1 className="pointer-events-auto flex flex-wrap items-center gap-x-1 gap-y-0.5 border-2 border-map-ink bg-map-paper px-2.5 py-1.5 font-map-mono text-xs shadow-[3px_3px_0_var(--color-map-ink)]">
						<Link to="/" aria-label="Learning Buddy home" title="Learning Buddy" className="mr-1 text-map-route hover:text-map-ink">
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
				className={`absolute bottom-4 right-4 flex flex-col border-2 border-map-ink bg-map-paper shadow-[3px_3px_0_var(--color-map-ink)] ${selected ? "max-md:hidden md:right-(--beside-panel)" : ""}`}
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
						<DetailPanel layout={layout} stop={selected} onClose={() => setSelectedId(null)} onStop={openModule} onTopic={openTopic} />
					</div>
				</div>
			)}
		</main>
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
