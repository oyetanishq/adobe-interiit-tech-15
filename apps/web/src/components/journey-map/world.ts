/**
 * Turns a roadmap into the island map's geometry. The roadmap carries no coordinates: everything here
 * is worked out from its skills, topics and modules and the study order, and the same roadmap always
 * gives the same map. Any roadmap in the plan's shape works, whatever its goal or size.
 *
 *   1. cut the route into islands: unbroken stretches of one skill's topics, in study order
 *   2. share a stretch with more topics than one island holds over several
 *   3. give each island a picture
 *   4. size each island by its topics and place them in one wavy line (or, switched back, in rows)
 *   5. place a stop for each topic on its island   (worked out only when an island is opened)
 *   6. walk a trail between the stops               (the same)
 *
 * Steps 5 and 6 follow the walk marked by hand on the island's picture, where it has one (walks.ts).
 *
 * A stop on the map is a topic. Its modules are not drawn: they are listed in the details panel.
 *
 * No React and no DOM in here, so it can be tested on its own.
 */
import type { ModuleStatus, Plan, PlanModule, PlanSkill, PlanTopic } from "./plan";
import { choosePictures, islandParts, type Part } from "./islands.ts";
import { atlasLayout, GRID, islandScales, lineLayout, type Spot } from "./placement.ts";
import type { Terrain } from "./terrain.ts";
import { layStops } from "./walks.ts";

/**
 * Map units per unit of the template's grid. At this size an island is about as wide as a laptop
 * window, so the view's zoom stays near 1 when one island fills it.
 */
const UNIT = 4;
/** An island at the template's size. On the line map each island is drawn bigger or smaller than this. */
export const ISLAND_WIDTH = GRID.islandWidth * UNIT;
export const ISLAND_HEIGHT = (ISLAND_WIDTH * 2) / 3; // every picture is 3:2

/**
 * How the islands are laid out. "line": one wavy line, each island sized by its number of topics.
 * "rows": the template's rows, every island the same size. Flip this to go back to the rows.
 */
export type Layout = "line" | "rows";
export const LAYOUT: Layout = "line";

export type Box = { x0: number; y0: number; x1: number; y1: number };

type Progress = {
	done: number;
	total: number;
	/** The roadmap's time for these modules; "known" ones take none */
	minutes: number;
	minutesDone: number;
	/** done: every module is; current: some are, or the one being studied is here; upcoming: none yet */
	status: ModuleStatus;
	firstDay: string;
	lastDay: string;
};

/** A topic on the roadmap: one stop on its island. */
export type Topic = Progress & {
	/** The topic's id */
	id: string;
	topic: PlanTopic;
	/** Its modules on the roadmap, in study order */
	modules: PlanModule[];
	island: Island;
	/** Position among all the roadmap's topics, from 1 */
	number: number;
	/** The module being studied now is one of these */
	here: boolean;
};

export type Island = Progress & {
	/** The skill's id, with "#2" and so on for its later parts: where the route comes back to it, or it fills more than one island */
	id: string;
	skill: PlanSkill;
	part: number;
	parts: number;
	/** The skill's name, with "part 2 of 3" when it is split */
	name: string;
	/** Position on the route, from 0 */
	index: number;
	terrain: Terrain;
	/** The middle of the picture, its size on the map, and its edges */
	x: number;
	y: number;
	width: number;
	height: number;
	box: Box;
	/** The island's stops, in the order its trail visits them */
	topics: Topic[];
	/** Every module of those topics */
	modules: PlanModule[];
	/** Changes when anything drawn on the island changes; an island with the same key can be reused */
	key: string;
};

/** A topic with the place it stands on its island. */
export type Stop = Topic & { x: number; y: number };

export type Leg = {
	/** The trail from one stop to the next */
	points: Spot[];
	/** Both ends are done: this stretch has been walked */
	walked: boolean;
	/** It leads to the topic being studied now */
	current: boolean;
};

/** What an open island shows. Worked out the first time it is asked for, then kept. */
export type IslandDetail = {
	stops: Stop[];
	legs: Leg[];
	/** The distance between the two closest stops, in map units: how far in the view must be before they all fit */
	gap: number;
};

/** A module with where it is on the map. */
export type Entry = { module: PlanModule; topic: Topic; island: Island };

export type World = {
	plan: Plan;
	width: number;
	height: number;
	islands: Island[];
	/** The sea route into each island after the first */
	routes: { d: string; done: boolean }[];
	/** Every topic on the roadmap, in study order */
	topics: Topic[];
	/** Every module on the roadmap in true study order */
	order: Entry[];
	/** The module being studied now, if the roadmap marks one */
	current: Entry | null;
	/** The roadmap's work: "known" modules (shown by answers, never scheduled) are left out */
	totals: { modules: number; done: number; minutes: number; minutesDone: number };
	/** The last scheduled day */
	finish: string;
};

const sum = (values: number[]) => values.reduce((total, value) => total + value, 0);

function progress(modules: PlanModule[]): Progress {
	const finished = modules.filter((module) => module.status === "done");
	const started = finished.length > 0 || modules.some((module) => module.status === "current");
	// time is the roadmap's: a "known" module counts as done but was never scheduled, so it takes none
	const timed = (list: PlanModule[]) => sum(list.filter((module) => module.kind !== "known").map((module) => module.minutes));
	return {
		done: finished.length,
		total: modules.length,
		minutes: timed(modules),
		minutesDone: timed(finished),
		status: finished.length === modules.length ? "done" : started ? "current" : "upcoming",
		firstDay: modules.reduce((first, module) => (module.first_day < first ? module.first_day : first), modules[0].first_day),
		lastDay: modules.reduce((last, module) => (module.last_day > last ? module.last_day : last), modules[0].last_day),
	};
}

const round = (value: number) => Math.round(value * 10) / 10;

/** Where an island's ground reaches furthest to one side, on the map: the rope leaves or lands there. */
function groundEdge(island: Island, side: "left" | "right"): Spot {
	const pick = side === "right" ? Math.max : Math.min;
	const edge = pick(...island.terrain.polygon.map(([x]) => x));
	// Of the points on that edge, the one in the middle of its height
	const ys = island.terrain.polygon.filter(([x]) => Math.abs(x - edge) < 2).map(([, y]) => y);
	const y = (Math.min(...ys) + Math.max(...ys)) / 2;
	return { x: island.box.x0 + (island.width * edge) / 100, y: island.box.y0 + (island.height * y) / 100 };
}

/**
 * The rope between two islands: from the far end of one island's ground to the near end of the next,
 * leaving and landing level and sagging a little between, as a rope would.
 */
function seaRoute(from: Island, to: Island): string {
	const a = groundEdge(from, "right");
	const b = groundEdge(to, "left");
	const pull = Math.max(0, b.x - a.x) * 0.45;
	const sag = Math.max(0, b.x - a.x) * 0.25;
	const [ax, ay, bx, by, c1x, c1y, c2x, c2y] = [a.x, a.y, b.x, b.y, a.x + pull, a.y + sag, b.x - pull, b.y + sag].map(round);
	return `M${ax} ${ay} C${c1x} ${c1y} ${c2x} ${c2y} ${bx} ${by}`;
}

/**
 * The whole map for a roadmap. `previous` is the map this one replaces, if any: an island whose skill
 * did not change is handed over as it is, with the stops already worked out for it.
 */
export function buildWorld(plan: Plan, previous?: World, layout: Layout = LAYOUT): World {
	// Study order decides the order of the islands, whatever order the roadmap lists its skills in
	const parts: Part[] = islandParts(plan.goal.variant.skills);

	// Topics are numbered along the whole roadmap, in the order they are first studied: island by island,
	// since an island is an unbroken stretch of the route
	const numberOf = new Map(parts.flatMap((part) => part.topics).map((item, index) => [item.topic, index + 1]));

	const pictures = choosePictures(parts, plan.goal.goal_id ?? "");
	const scales = layout === "line" ? islandScales(parts.map((part) => part.topics.length)) : parts.map(() => 1);
	// On the rows, the grid's first cell, top left, is left empty: the header card sits there when the whole map is in view
	const grid =
		layout === "line"
			? lineLayout(scales, parts.map((part) => `${part.skill.skill_id}#${part.part}`))
			: (({ size, positions }) => ({ size, positions: positions.slice(1) }))(atlasLayout(parts.length + 1));
	const kept = new Map(previous?.islands.map((island) => [island.key, island]));

	const islands = parts.map((part, index): Island => {
		const terrain = pictures[index];
		const x = grid.positions[index][0] * UNIT;
		const y = grid.positions[index][1] * UNIT;
		const width = round(ISLAND_WIDTH * scales[index]);
		const height = round(ISLAND_HEIGHT * scales[index]);
		const numbers = part.topics.map((item) => numberOf.get(item.topic)!);
		const key = JSON.stringify([part.skill.skill_id, part.part, part.parts, part.skill.name, part.skill.importance, part.skill.required_level, terrain.asset, index, x, y, width, numbers, part.topics]);
		const same = kept.get(key);
		if (same) return same;

		const island: Island = {
			id: part.part === 1 ? part.skill.skill_id : `${part.skill.skill_id}#${part.part}`,
			skill: part.skill,
			part: part.part,
			parts: part.parts,
			name: part.parts === 1 ? part.skill.name : `${part.skill.name} · part ${part.part} of ${part.parts}`,
			index,
			terrain,
			x,
			y,
			width,
			height,
			box: { x0: x - width / 2, y0: y - height / 2, x1: x + width / 2, y1: y + height / 2 },
			topics: [],
			modules: part.modules,
			...progress(part.modules),
			key,
		};
		island.topics = part.topics.map(({ topic, modules }, i) => ({
			id: topic.topic_id,
			topic,
			modules,
			island,
			number: numbers[i],
			here: modules.some((module) => module.status === "current"),
			...progress(modules),
		}));
		return island;
	});

	const topics = islands.flatMap((island) => island.topics).sort((a, b) => a.number - b.number);
	const order = topics.flatMap((topic) => topic.modules.map((module): Entry => ({ module, topic, island: topic.island }))).sort((a, b) => a.module.order - b.module.order);
	const work = order.filter(({ module }) => module.kind !== "known");
	const finished = work.filter(({ module }) => module.status === "done");
	return {
		plan,
		width: grid.size[0] * UNIT,
		height: grid.size[1] * UNIT,
		islands,
		routes: islands.slice(1).map((island, index) => ({ d: seaRoute(islands[index], island), done: islands[index].status === "done" })),
		topics,
		order,
		current: order.find(({ module }) => module.status === "current") ?? null,
		totals: {
			modules: work.length,
			done: finished.length,
			minutes: sum(work.map(({ module }) => module.minutes)),
			minutesDone: sum(finished.map(({ module }) => module.minutes)),
		},
		finish: plan.finish_date ?? order.reduce((latest, { module }) => (module.last_day > latest ? module.last_day : latest), ""),
	};
}

const details = new WeakMap<Island, IslandDetail>();

/** An island's stops and trail. Nothing is worked out for an island until it is first opened. */
export function detailOf(island: Island): IslandDetail {
	const known = details.get(island);
	if (known) return known;

	const { terrain, box, width, height } = island;
	const onMap = (spot: Spot): Spot => ({ x: round(box.x0 + (width * spot.x) / 100), y: round(box.y0 + (height * spot.y) / 100) });
	// Along the walk marked on the picture, if it has one; otherwise on places worked out from its ground
	const laid = layStops(terrain, island.topics.length);
	const stops = island.topics.map((topic, i): Stop => ({ ...topic, ...onMap(laid.stops[i]) }));
	const legs = laid.legs.map((points, i): Leg => ({
		points: points.map(onMap),
		walked: stops[i].status === "done" && stops[i + 1].status === "done",
		current: stops[i + 1].here,
	}));

	let gap = Infinity;
	for (let a = 0; a < stops.length; a++) {
		for (let b = a + 1; b < stops.length; b++) gap = Math.min(gap, Math.hypot(stops[a].x - stops[b].x, stops[a].y - stops[b].y));
	}
	const detail = { stops, legs, gap };
	details.set(island, detail);
	return detail;
}
