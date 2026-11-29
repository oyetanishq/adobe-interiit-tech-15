/**
 * Turns a roadmap into the island map's geometry. The roadmap carries no coordinates: everything here
 * is worked out from its skills, topics and modules and the study order, and the same roadmap always
 * gives the same map. Any roadmap in the plan's shape works, whatever its goal or size.
 *
 *   1. put the skills in study order
 *   2. split a skill that has more topics than one island holds
 *   3. give each island a picture
 *   4. place the islands in rows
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
import { choosePictures, splitSkill, type Part } from "./islands.ts";
import { atlasLayout, GRID, type Spot } from "./placement.ts";
import type { Terrain } from "./terrain.ts";
import { layStops } from "./walks.ts";

/**
 * Map units per unit of the template's grid. At this size an island is about as wide as a laptop
 * window, so the view's zoom stays near 1 when one island fills it.
 */
const UNIT = 4;
export const ISLAND_WIDTH = GRID.islandWidth * UNIT;
export const ISLAND_HEIGHT = (ISLAND_WIDTH * 2) / 3; // every picture is 3:2

export type Box = { x0: number; y0: number; x1: number; y1: number };

type Progress = {
	done: number;
	total: number;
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
	/** The skill's id, with "#2" and so on for the later parts of a split skill */
	id: string;
	skill: PlanSkill;
	part: number;
	parts: number;
	/** The skill's name, with "part 2 of 3" when it is split */
	name: string;
	/** Position on the route, from 0 */
	index: number;
	terrain: Terrain;
	/** The middle of the picture, and the picture's edges */
	x: number;
	y: number;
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
	totals: { modules: number; done: number; minutes: number; minutesDone: number };
	/** The last scheduled day */
	finish: string;
};

const sum = (values: number[]) => values.reduce((total, value) => total + value, 0);
const firstOrder = (modules: PlanModule[]) => Math.min(...modules.map((module) => module.order));

function progress(modules: PlanModule[]): Progress {
	const finished = modules.filter((module) => module.status === "done");
	const started = finished.length > 0 || modules.some((module) => module.status === "current");
	return {
		done: finished.length,
		total: modules.length,
		minutes: sum(modules.map((module) => module.minutes)),
		minutesDone: sum(finished.map((module) => module.minutes)),
		status: finished.length === modules.length ? "done" : started ? "current" : "upcoming",
		firstDay: modules.reduce((first, module) => (module.first_day < first ? module.first_day : first), modules[0].first_day),
		lastDay: modules.reduce((last, module) => (module.last_day > last ? module.last_day : last), modules[0].last_day),
	};
}

const round = (value: number) => Math.round(value * 10) / 10;

/** The template's sea route between two islands: a sagging curve, or an S where one is right below the other. */
function seaRoute(from: Island, to: Island): string {
	const [ax, ay, bx, by] = [from.x, from.y + 18 * UNIT, to.x, to.y + 18 * UNIT].map(round);
	const midX = round((ax + bx) / 2);
	const midY = round((ay + by) / 2);
	const sag = 76 * UNIT;
	return Math.abs(ax - bx) < 80 * UNIT ? `M${ax} ${ay} C${ax} ${midY} ${bx} ${midY} ${bx} ${by}` : `M${ax} ${ay} C${midX} ${ay + sag} ${midX} ${by + sag} ${bx} ${by}`;
}

/**
 * The whole map for a roadmap. `previous` is the map this one replaces, if any: an island whose skill
 * did not change is handed over as it is, with the stops already worked out for it.
 */
export function buildWorld(plan: Plan, previous?: World): World {
	const variant = plan.goal.variant;
	const parts: Part[] = variant.skills.flatMap((skill) => splitSkill(skill));
	// Study order decides the order of the islands, whatever order the roadmap lists its skills in
	parts.sort((a, b) => firstOrder(a.modules) - firstOrder(b.modules));

	// Topics are numbered along the whole roadmap, in the order they are first studied
	const numbered = parts.flatMap((part) => part.topics).sort((a, b) => firstOrder(a.modules) - firstOrder(b.modules));
	const numberOf = new Map(numbered.map((item, index) => [item.topic, index + 1]));

	const pictures = choosePictures(parts, plan.goal.goal_id ?? "");
	// The grid's first cell, top left, is left empty: the header card sits there when the whole map is in view
	const grid = atlasLayout(parts.length + 1);
	const kept = new Map(previous?.islands.map((island) => [island.key, island]));

	const islands = parts.map((part, index): Island => {
		const terrain = pictures[index];
		const x = grid.positions[index + 1][0] * UNIT;
		const y = grid.positions[index + 1][1] * UNIT;
		const numbers = part.topics.map((item) => numberOf.get(item.topic)!);
		const key = JSON.stringify([part.skill.skill_id, part.part, part.parts, part.skill.name, part.skill.importance, part.skill.required_level, terrain.asset, index, x, y, numbers, part.topics]);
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
			box: { x0: x - ISLAND_WIDTH / 2, y0: y - ISLAND_HEIGHT / 2, x1: x + ISLAND_WIDTH / 2, y1: y + ISLAND_HEIGHT / 2 },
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
	const finished = order.filter(({ module }) => module.status === "done");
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
			modules: order.length,
			done: finished.length,
			minutes: sum(order.map(({ module }) => module.minutes)),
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

	const { terrain, box } = island;
	const onMap = (spot: Spot): Spot => ({ x: round(box.x0 + (ISLAND_WIDTH * spot.x) / 100), y: round(box.y0 + (ISLAND_HEIGHT * spot.y) / 100) });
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
