/**
 * A roadmap drawn as origami islands (docs/fork-redesign/journey-islands.md): each skill is an island on
 * a sea route in study order, and an island opens into its topics as you zoom in. Modules are not drawn
 * on the map: they are listed in the details panel at the top right.
 *
 * The roadmap comes in as the `plan` prop and everything else is worked out from it, so any goal and any
 * size of roadmap can be drawn, and a new `plan` redraws the map in place. The component fetches nothing
 * and reads nothing from the address bar. It fills its parent.
 */
import { useCallback, useEffect, useLayoutEffect, useRef, useState, type CSSProperties, type KeyboardEvent, type MouseEvent, type ReactNode } from "react";
import { Link } from "react-router";
import type { ZoomTransform } from "d3-zoom";
import "@/styles/journey.css";

import { buddySrc, type Animal } from "@/lib/buddy";
import { formatDay, formatHours, formatMinutes, type Plan, type PlanModule } from "./plan";
import { mountCamera, PANEL_WIDTH, type Camera, type CameraEvents } from "./camera";
import { Icon, type IconName } from "./icons";
import { namesThatFit } from "./names";
import { Outline } from "./outline";
import { ModulePanel, SkillPanel, TopicPanel } from "./panel";
import { Scene } from "./scene";
import { buildWorld, detailOf, type Island, type Topic } from "./world";

export type JourneyMapProps = {
	/** The roadmap: goal → skills → topics → modules, in the shape `parsePlan` checks and /api/me/plan/map returns */
	plan: Plan;
	/** The heading over the whole map */
	title?: string;
	/** Where the header's way out leads, and what it is called. Without `back` there is none */
	back?: string;
	backLabel?: string;
	/** Who stands by the topic being studied */
	buddy?: Animal;
	/** Buttons for a module, shown in its details: a student's page puts "Check & complete" and "Practise" here */
	actions?: (module: PlanModule) => ReactNode;
	/** Buttons for a topic, shown in its details: a student's page puts "Study this first" here */
	topicActions?: (topicId: string) => ReactNode;
	/** A module to open once the map is drawn, e.g. from a link to /journey?module=… (each new value opens once) */
	focus?: string | null;
	/** More buttons beside "Whole roadmap": a student's page puts "Tracks" here */
	tools?: ReactNode;
};

type Selected = { kind: "island" | "topic" | "module"; id: string } | null;

const sentence = (word: string) => word.charAt(0) + word.slice(1).toLowerCase();
/** A topic's stop: the topic with its place on its island. */
const stopOf = (topic: Topic) => detailOf(topic.island).stops.find((item) => item.id === topic.id);

export default function JourneyMap({ plan, title = "Your roadmap", back, backLabel = "Back", buddy, actions, topicActions, focus: focusModule, tools }: JourneyMapProps) {
	// The map for this roadmap. When the roadmap changes, islands whose skill did not change are kept as they are.
	const [held, setHeld] = useState(() => ({ plan, world: buildWorld(plan) }));
	let world = held.world;
	if (held.plan !== plan) {
		world = buildWorld(plan, held.world);
		setHeld({ plan, world });
	}

	const viewport = useRef<HTMLDivElement>(null);
	const worldEl = useRef<HTMLDivElement>(null);
	const readout = useRef<HTMLOutputElement>(null);
	const camera = useRef<Camera | null>(null);
	const zoom = useRef(1);
	/** Where the view was when the map was last rebuilt, and the size of that map */
	const lastView = useRef<{ view: ZoomTransform; width: number; height: number } | null>(null);

	const [open, setOpen] = useState<string[]>([]);
	const [focusId, setFocusId] = useState<string | null>(null);
	const [selected, setSelected] = useState<Selected>(null);
	const [outline, setOutline] = useState(false);

	// What is open, looked up in the current roadmap: a skill, topic or module that is no longer there closes its panel
	const selectedIsland = selected?.kind === "island" ? (world.islands.find((island) => island.id === selected.id) ?? null) : null;
	const selectedTopic = selected?.kind === "topic" ? (world.topics.find((topic) => topic.id === selected.id) ?? null) : null;
	const selectedEntry = selected?.kind === "module" ? (world.order.find(({ module }) => module.module_id === selected.id) ?? null) : null;
	// The stop that is lit on the map: the open topic, or the topic the open module belongs to
	const selectedStop = (selectedTopic ?? selectedEntry?.topic)?.id ?? null;
	const panel = selectedIsland !== null || selectedTopic !== null || selectedEntry !== null;
	// The header names an island once the view is inside one: the island of whatever is open first (a stop near
	// an island's edge is centred with sea in the middle of the view), otherwise the island under the middle
	const focus =
		[selectedEntry?.island, selectedTopic?.island, selectedIsland, world.islands.find((island) => island.id === focusId)].find((island) => island && open.includes(island.id)) ?? null;

	/**
	 * Names on open islands: a name shows only where it covers nothing. Worked out again when the zoom
	 * has changed enough to matter, and written straight to the pins, as the camera writes the view.
	 */
	const pins = useRef(new Map<string, Element>());
	const named = useRef(new Map<string, string>());
	const latest = useRef({ world, open, selectedStop });
	const fitNames = useCallback(() => {
		const { world: map, open: ids, selectedStop: chosen } = latest.current;
		const step = Math.round(Math.log(zoom.current) / 0.04);
		for (const island of map.islands) {
			if (!ids.includes(island.id)) continue;
			const first = [chosen, map.current?.topic.id].filter((id): id is string => Boolean(id));
			const key = `${step}|${first.join("|")}`;
			if (named.current.get(island.id) === key) continue;
			named.current.set(island.id, key);
			const { stops } = detailOf(island);
			const names = namesThatFit(stops, zoom.current, first);
			for (const stop of stops) pins.current.get(stop.id)?.classList.toggle("map-show-label", names.has(stop.id));
		}
	}, []);

	// After every drawing, find the pins again: React has just rewritten the classes fitNames set
	useLayoutEffect(() => {
		latest.current = { world, open, selectedStop };
		pins.current = new Map([...(worldEl.current?.querySelectorAll("[data-stop]") ?? [])].map((node) => [node.getAttribute("data-stop")!, node]));
		named.current.clear();
		fitNames();
	}, [world, open, selectedStop, fitNames]);

	// The camera is set up once per map, so it reads the newest callbacks from here
	const events = useRef<CameraEvents>({ onOpen: setOpen, onFocus: setFocusId, onMove: () => {} });
	useEffect(() => {
		events.current = {
			onOpen: setOpen,
			onFocus: setFocusId,
			onMove(scale, percent) {
				zoom.current = scale;
				if (readout.current) readout.current.textContent = `${percent}%`;
				fitNames();
			},
		};
	}, [fitNames]);

	useEffect(() => {
		if (!viewport.current || !worldEl.current) return;
		// A redrawn map of the same size keeps the view where it was; a different one starts fitted
		const kept = lastView.current;
		const start = kept && kept.width === world.width && kept.height === world.height ? kept.view : null;
		const mounted = mountCamera(viewport.current, worldEl.current, world, () => events.current, start);
		camera.current = mounted;
		return () => {
			lastView.current = { view: mounted.view(), width: world.width, height: world.height };
			mounted.destroy();
			camera.current = null;
		};
	}, [world]);

	const openIsland = useCallback((island: Island) => {
		setSelected({ kind: "island", id: island.id });
		camera.current?.toIsland(island, true);
	}, []);
	const openTopic = useCallback((topic: Topic) => {
		setSelected({ kind: "topic", id: topic.id });
		const stop = stopOf(topic);
		if (stop) camera.current?.toStop(stop, true);
	}, []);
	// A module has no place of its own on the map: its details open with the view on its topic
	const openModule = (module: PlanModule) => {
		const entry = world.order.find((item) => item.module === module);
		if (!entry) return;
		setSelected({ kind: "module", id: module.module_id });
		const stop = stopOf(entry.topic);
		if (stop) camera.current?.toStop(stop, true);
	};
	const goToCurrent = () => world.current && openModule(world.current.module);

	// A module asked for from outside (the focus prop) opens once: its details now, then the view flies to it
	// once the camera is on this map
	const [focused, setFocused] = useState<string | null>(null);
	if (focusModule && focusModule !== focused && world.order.some(({ module }) => module.module_id === focusModule)) {
		setFocused(focusModule);
		setSelected({ kind: "module", id: focusModule });
	}
	useEffect(() => {
		const entry = focused ? world.order.find(({ module }) => module.module_id === focused) : undefined;
		const stop = entry && stopOf(entry.topic);
		if (stop) camera.current?.toStop(stop, true);
		// only when a new module is asked for, not on every redraw of the map
		// eslint-disable-next-line react-hooks/exhaustive-deps
	}, [focused]);

	useEffect(() => {
		const onKey = (event: globalThis.KeyboardEvent) => {
			if (event.key === "Escape") setSelected(null);
		};
		window.addEventListener("keydown", onKey);
		return () => window.removeEventListener("keydown", onKey);
	}, []);

	// The template's map keys: arrows move, plus and minus zoom, 0 fits everything, Home finds where you are
	const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
		if (event.altKey || event.ctrlKey || event.metaKey || event.target !== event.currentTarget) return;
		const arrows: Record<string, [number, number]> = { ArrowLeft: [60, 0], ArrowRight: [-60, 0], ArrowUp: [0, 60], ArrowDown: [0, -60] };
		const move = arrows[event.key];
		if (move) camera.current?.panBy(...move);
		else if (event.key === "+" || event.key === "=") camera.current?.zoomBy(1.25);
		else if (event.key === "-") camera.current?.zoomBy(0.8);
		else if (event.key === "0") camera.current?.fit();
		else if (event.key === "Home") goToCurrent();
		else return;
		event.preventDefault();
	};
	// A click on open sky closes the details. (A drag does not count: the camera swallows its click.)
	const onSky = (event: MouseEvent<HTMLDivElement>) => {
		if (!(event.target as Element).closest("button")) setSelected(null);
	};

	const { goal } = plan;
	const here = world.current;
	// How the details panel moves about: close, or open another skill, topic or module
	const moves = { onClose: () => setSelected(null), onIsland: openIsland, onTopic: openTopic, onModule: openModule };

	return (
		<div className="fork-map journey-map h-full w-full font-fork">
			<div ref={viewport} className="journey-viewport" tabIndex={0} aria-label={`Map of the roadmap for ${goal.name}. Arrow keys move, plus and minus zoom, zero shows everything.`} onKeyDown={onKeyDown} onClick={onSky}>
				<div ref={worldEl} className="journey-world" style={{ width: world.width, height: world.height }}>
					<Scene world={world} open={open} selectedStop={selectedStop} headed={focus?.id ?? null} buddy={buddySrc("exploring", buddy)} onIsland={openIsland} onStop={openTopic} />
				</div>
			</div>

			{/* Title: the roadmap over the whole map, the island once the view is inside one */}
			<header className="journey-map-hud absolute left-[calc(1rem+var(--map-left,0px))] top-4 max-w-[calc(100%-2rem-var(--map-left,0px))] sm:max-w-md">
				{focus ? (
					<>
						<button type="button" className="journey-crumb" onClick={() => camera.current?.fit()}>
							<Icon name="back" />
							All islands
						</button>
						<h1>{focus.name}</h1>
						<p>
							{focus.done} of {focus.total} modules done · {focus.topics.length} {focus.topics.length === 1 ? "topic" : "topics"} · {sentence(focus.skill.importance)}
						</p>
					</>
				) : (
					<>
						{back && (
							<Link to={back} className="journey-crumb">
								<Icon name="back" />
								{backLabel}
							</Link>
						)}
						<h1>{title}</h1>
						<p>
							{goal.name}
							{goal.variant.name !== goal.name && <> · {goal.variant.name}</>}
						</p>
						<p className="journey-hud-facts">
							{world.totals.done} of {world.totals.modules} modules done · {formatHours(world.totals.minutesDone)} of {formatHours(world.totals.minutes)}
							{world.finish && (
								<>
									<br />
									Finishes {formatDay(world.finish)}
									{plan.hard_date && <> · deadline {formatDay(plan.hard_date)}</>}
								</>
							)}
							{plan.today && (
								<>
									<br />
									Today is {formatDay(plan.today)}
								</>
							)}
						</p>
					</>
				)}
			</header>

			{/* On a phone the details sheet covers this corner, so the card steps aside for it */}
			<div className={`absolute bottom-4 left-[calc(1rem+var(--map-left,0px))] ${panel ? "max-md:hidden" : ""}`}>
				<section className="journey-map-stop journey-next" aria-label="Next on the roadmap">
					<div>
						<p>{here ? `Next up · ${formatMinutes(here.module.minutes)} · ${here.topic.topic.name}` : world.totals.done === world.totals.modules ? "Roadmap complete" : "Nothing in progress"}</p>
						<h2>{here ? here.module.title : "Explore the islands"}</h2>
					</div>
					<div className="journey-map-stop-actions">
						{here && (
							<button type="button" className="journey-cta" onClick={goToCurrent}>
								Go to it <Icon name="arrow" />
							</button>
						)}
						<button type="button" className="journey-text-action" aria-haspopup="dialog" onClick={() => setOutline(true)}>
							Whole roadmap
						</button>
						{tools}
					</div>
				</section>
			</div>

			{/* The controls keep their corner; the details panel ends above them */}
			<div className={`journey-map-bottom absolute right-4 bottom-4 ${panel ? "max-md:hidden" : ""}`}>
				<div className="journey-map-controls">
					{here && <Tool label="Go to where you are" icon="target" onClick={goToCurrent} />}
					<Tool label="Show the whole roadmap" icon="fit" onClick={() => camera.current?.fit()} />
					<span className="map-control-divider" aria-hidden />
					<Tool label="Zoom out" icon="minus" onClick={() => camera.current?.zoomBy(1 / 1.5)} />
					<output ref={readout} aria-label="Map zoom">
						100%
					</output>
					<Tool label="Zoom in" icon="plus" onClick={() => camera.current?.zoomBy(1.5)} />
				</div>
			</div>

			{panel && (
				<div
					className="journey-panel-dock pointer-events-none absolute inset-x-0 bottom-0 flex max-h-[50%] flex-col md:inset-x-auto md:bottom-[68px] md:right-4 md:top-4 md:max-h-none md:w-(--panel)"
					style={{ "--panel": `${PANEL_WIDTH}px` } as CSSProperties}
				>
					<div className="pointer-events-auto flex min-h-0 flex-col">
						{selectedIsland && <SkillPanel world={world} island={selectedIsland} {...moves} />}
						{selectedTopic && <TopicPanel world={world} topic={selectedTopic} actions={topicActions?.(selectedTopic.topic.topic_id)} {...moves} />}
						{selectedEntry && <ModulePanel world={world} entry={selectedEntry} actions={actions?.(selectedEntry.module)} {...moves} />}
					</div>
				</div>
			)}

			{outline && (
				<Outline
					world={world}
					onClose={() => setOutline(false)}
					onIsland={(island) => {
						setOutline(false);
						openIsland(island);
					}}
					onTopic={(topic) => {
						setOutline(false);
						openTopic(topic);
					}}
					onModule={(module) => {
						setOutline(false);
						openModule(module);
					}}
				/>
			)}
		</div>
	);
}

function Tool({ label, icon, onClick }: { label: string; icon: IconName; onClick(): void }) {
	return (
		<button type="button" aria-label={label} title={label} onClick={onClick}>
			<Icon name={icon} />
		</button>
	);
}
