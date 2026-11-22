/**
 * Turns a plan into map geometry. The plan file carries no coordinates: everything here is worked
 * out from the hierarchy and the study order, and the same plan always gives the same map.
 *
 * The land is split into skill regions, each region into topic districts, each district into one
 * plot per module. Every split is a weighted Voronoi map, so a cell's area follows the study time
 * inside it. Siblings are seeded along a zigzag in study order, which keeps the route flowing from
 * one neighbour to the next instead of jumping across the map.
 */
import { polygonArea, polygonCentroid, polygonContains } from "d3-polygon";
import { curveCatmullRom, line } from "d3-shape";
import { voronoiMapSimulation } from "d3-voronoi-map";
import { boundsOf, densify, hash, landPolygon, lerp, makeWarp, mulberry32, round, toPath, UNIT, wound, type Bounds, type Pt } from "./coast";
import type { ModuleStatus, Plan, PlanModule, PlanSkill, PlanTopic } from "./types";

// The coastline itself is drawn by coast.ts, which the login page uses too
export { UNIT, type Bounds, type Pt } from "./coast";

export type MapModule = {
	id: string;
	module: PlanModule;
	topicId: string;
	skillId: string;
	/** Where its stop is drawn */
	at: Pt;
	/** Outline of its plot inside the district */
	plot: string;
};

type Region = {
	/** 1-based position on the route among its own kind */
	index: number;
	at: Pt;
	polygon: Pt[];
	path: string;
	bounds: Bounds;
	/** Side of a square with the same area: how much room there is for lettering */
	span: number;
	done: number;
	total: number;
	minutes: number;
	status: ModuleStatus;
};

export type MapTopic = Region & { id: string; topic: PlanTopic; skillId: string; modules: MapModule[] };
export type MapSkill = Region & { id: string; skill: PlanSkill; topics: MapTopic[] };

/** A route drawn in two parts: the stretch already walked and the stretch ahead. */
export type RoutePaths = { done: string; upcoming: string };

export type MapLayout = {
	plan: Plan;
	/** The whole drawing, sea included */
	bounds: Bounds;
	land: { path: string; polygon: Pt[]; bounds: Bounds; at: Pt };
	/** All three lists are in route order */
	skills: MapSkill[];
	topics: MapTopic[];
	modules: MapModule[];
	routes: { skills: RoutePaths; topics: RoutePaths; modules: RoutePaths };
	start: Pt;
	finish: Pt;
	/** The module being studied now, if the plan marks one */
	current: MapModule | null;
	/** Typical distance between neighbouring stops of each kind, in map units */
	spacing: { skills: number; topics: number; modules: number };
	waves: Pt[];
	boats: Pt[];
	/** Small trees dotted over the land, clear of every stop and its label */
	trees: Pt[];
	/** A patch of open sea for the compass */
	compass: Pt;
	/** Size of the coast, waves and compass: 1 for a plan of normal size, smaller for a very small one */
	decor: number;
	totals: { modules: number; done: number; minutes: number; minutesDone: number };
};

// ---------------------------------------------------------------------------------------------
// Small helpers

const sub = (a: Pt, b: Pt): Pt => [a[0] - b[0], a[1] - b[1]];
const dot = (a: Pt, b: Pt) => a[0] * b[0] + a[1] * b[1];
const sum = (values: number[]) => values.reduce((total, value) => total + value, 0);

function unit(v: Pt, fallback: Pt): Pt {
	const length = Math.hypot(v[0], v[1]);
	return length < 1e-6 ? fallback : [v[0] / length, v[1] / length];
}

// ---------------------------------------------------------------------------------------------
// Geometry

/**
 * Starting points for the children of a cell, in order, along a zigzag that advances in `direction`.
 * Heavier children get a longer stretch of the zigzag. `entry` is where the route comes in from;
 * the zigzag starts on that side.
 */
function seedAlong(polygon: Pt[], weights: number[], direction: Pt, entry: Pt | null): Pt[] {
	const centre = polygonCentroid(polygon);
	if (weights.length === 1) return [centre];

	const u = unit(direction, [1, 0]);
	const v: Pt = [-u[1], u[0]];
	const local = polygon.map((point): Pt => [dot(sub(point, centre), u), dot(sub(point, centre), v)]);
	const frame = boundsOf(local);
	const columns = Math.min(weights.length, Math.max(1, Math.round(Math.sqrt((weights.length * (frame.x1 - frame.x0)) / (frame.y1 - frame.y0)))));
	const startHigh = entry ? dot(sub(entry, centre), v) > 0 : false;
	const total = sum(weights);

	let before = 0;
	return weights.map((weight) => {
		const along = ((before + weight / 2) / total) * columns;
		before += weight;
		const column = Math.min(columns - 1, Math.floor(along));
		let across = along - column;
		if ((column % 2 === 1) !== startHigh) across = 1 - across;

		// How far the cell reaches across this column
		const x = frame.x0 + ((column + 0.5) / columns) * (frame.x1 - frame.x0);
		let low = Infinity,
			high = -Infinity;
		local.forEach((a, i) => {
			const b = local[(i + 1) % local.length];
			if ((a[0] - x) * (b[0] - x) > 0 || a[0] === b[0]) return;
			const y = a[1] + ((x - a[0]) / (b[0] - a[0])) * (b[1] - a[1]);
			low = Math.min(low, y);
			high = Math.max(high, y);
		});
		if (low > high) return centre;
		const y = low + (0.15 + 0.7 * across) * (high - low);

		let point: Pt = [centre[0] + u[0] * x + v[0] * y, centre[1] + u[1] * x + v[1] * y];
		for (let i = 0; i < 8 && !polygonContains(polygon, point); i++) point = lerp(point, centre, 0.2);
		return point;
	});
}

/** Splits a convex cell among items so that each item's area follows its weight. */
function partition<T>(items: T[], weight: (item: T) => number, clip: Pt[], seeds: Pt[], seed: number): Map<T, Pt[]> {
	const cells = new Map<T, Pt[]>();
	if (items.length === 1) return cells.set(items[0], clip);

	const simulation = voronoiMapSimulation(items)
		.weight(weight)
		.clip(wound(clip))
		.prng(mulberry32(seed))
		.initialPosition((_item, i) => seeds[i])
		.convergenceRatio(0.004)
		.maxIterationCount(160);
	simulation.stop(); // it would otherwise run on a timer; here it is stepped to the end at once
	let state = simulation.state();
	while (!state.ended) {
		simulation.tick();
		state = simulation.state();
	}
	for (const polygon of state.polygons) {
		if (polygon) cells.set(polygon.site.originalObject.data.originalData, wound(polygon.map(([x, y]): Pt => [x, y])));
	}
	// The library can drop a cell in a degenerate case. Give it a small one so nothing vanishes.
	items.forEach((item, i) => {
		if (cells.has(item)) return;
		const [x, y] = seeds[i];
		const r = UNIT * 0.12;
		cells.set(
			item,
			wound([
				[x - r, y - r],
				[x - r, y + r],
				[x + r, y + r],
				[x + r, y - r],
			]),
		);
	});
	return cells;
}

/** Which way the route passes through item i of a sequence, and where it comes in from. */
function flow(centres: Pt[], i: number): { direction: Pt; entry: Pt | null } {
	const previous = centres[i - 1] ?? null;
	const next = centres[i + 1] ?? null;
	const from = previous ?? centres[i];
	const to = next ?? centres[i];
	return { direction: sub(to, from), entry: previous };
}

const curve = line<Pt>()
	.x((point) => point[0])
	.y((point) => point[1])
	.curve(curveCatmullRom.alpha(0.5))
	.digits(1);

/** One smooth line through the stops, cut at the furthest stop reached so far. */
function routePaths(points: Pt[], reached: number): RoutePaths {
	if (points.length < 2) return { done: "", upcoming: "" };
	const whole = curve(points) ?? "";
	const [head, ...segments] = whole.split("C");
	// One curve segment per pair of neighbouring stops; cutting there keeps the two parts flush
	if (segments.length !== points.length - 1) {
		return {
			done: reached >= 1 ? (curve(points.slice(0, reached + 1)) ?? "") : "",
			upcoming: reached < points.length - 1 ? (curve(points.slice(Math.max(reached, 0))) ?? "") : "",
		};
	}
	const cut = Math.max(reached, 0);
	const at = points[cut];
	return {
		done: cut >= 1 ? head + "C" + segments.slice(0, cut).join("C") : "",
		upcoming: cut < points.length - 1 ? `M${round(at[0])},${round(at[1])}C` + segments.slice(cut).join("C") : "",
	};
}

// ---------------------------------------------------------------------------------------------
// The layout

const moduleWeight = (module: PlanModule) => Math.sqrt(Math.max(module.minutes, 15));
const topicWeight = (topic: PlanTopic) => sum(topic.modules.map(moduleWeight));
const firstOrder = (topic: PlanTopic) => Math.min(...topic.modules.map((module) => module.order));

function progress(modules: PlanModule[]): Pick<Region, "done" | "total" | "minutes" | "status"> {
	const done = modules.filter((module) => module.status === "done").length;
	const started = done > 0 || modules.some((module) => module.status === "current");
	return {
		done,
		total: modules.length,
		minutes: sum(modules.map((module) => module.minutes)),
		status: done === modules.length ? "done" : started ? "current" : "upcoming",
	};
}

/** Index of the furthest stop that has been reached, or -1 when the walk has not begun. */
const reachedIndex = (statuses: ModuleStatus[]) => statuses.reduce((last, status, i) => (status === "upcoming" ? last : i), -1);

export function buildLayout(plan: Plan): MapLayout {
	const variant = plan.goal.variant;
	const seed = hash(variant.variant_id);

	// Study order decides the order of everything, whatever order the file lists it in
	const skills = variant.skills
		.map((skill) => ({ skill, topics: [...skill.topics].sort((a, b) => firstOrder(a) - firstOrder(b)) }))
		.sort((a, b) => firstOrder(a.topics[0]) - firstOrder(b.topics[0]));
	const moduleCount = sum(skills.flatMap(({ topics }) => topics.map((topic) => topic.modules.length)));

	// 1. Land, then skills on it
	const land = landPolygon(moduleCount * UNIT * UNIT, mulberry32(seed));
	const skillWeights = skills.map(({ topics }) => sum(topics.map(topicWeight)));
	const skillCells = partition(skills, (item) => skillWeights[skills.indexOf(item)], land, seedAlong(land, skillWeights, [1, 0], null), seed + 1);
	const skillCentres = skills.map((item) => polygonCentroid(skillCells.get(item)!));

	// 2. Topics inside each skill, entering from the previous skill and leaving toward the next
	const topicCells = new Map<PlanTopic, Pt[]>();
	const skillOf = new Map<PlanTopic, PlanSkill>();
	skills.forEach((item, i) => {
		const cell = skillCells.get(item)!;
		const weights = item.topics.map(topicWeight);
		const { direction, entry } = flow(skillCentres, i);
		const cells = partition(item.topics, topicWeight, cell, seedAlong(cell, weights, direction, entry), hash(item.skill.skill_id));
		for (const topic of item.topics) {
			topicCells.set(topic, cells.get(topic)!);
			skillOf.set(topic, item.skill);
		}
	});

	// 3. Modules inside each topic, following the order topics are visited across the whole plan
	const topicsInOrder = skills.flatMap(({ topics }) => topics).sort((a, b) => firstOrder(a) - firstOrder(b));
	const topicCentres = topicsInOrder.map((topic) => polygonCentroid(topicCells.get(topic)!));
	const moduleCells = new Map<PlanModule, Pt[]>();
	topicsInOrder.forEach((topic, i) => {
		const cell = topicCells.get(topic)!;
		const modules = [...topic.modules].sort((a, b) => a.order - b.order);
		const { direction, entry } = flow(topicCentres, i);
		const cells = partition(modules, moduleWeight, cell, seedAlong(cell, modules.map(moduleWeight), direction, entry), hash(topic.topic_id));
		for (const module of modules) moduleCells.set(module, cells.get(module)!);
	});

	// 4. Bend everything by hand-drawn wobble, then assemble
	const warp = makeWarp(seed + 2);
	const shape = (polygon: Pt[]) => densify(polygon, UNIT * 0.09).map(warp);
	const region = (polygon: Pt[], modules: PlanModule[], index: number): Region => {
		const warped = shape(polygon);
		return {
			index,
			at: warp(polygonCentroid(polygon)),
			polygon: warped,
			path: toPath(warped),
			bounds: boundsOf(warped),
			span: Math.sqrt(Math.abs(polygonArea(polygon))),
			...progress(modules),
		};
	};

	const topicIndex = new Map(topicsInOrder.map((topic, i) => [topic, i + 1]));
	const mapSkills: MapSkill[] = skills.map((item, i) => {
		const topics: MapTopic[] = item.topics.map((topic) => ({
			...region(topicCells.get(topic)!, topic.modules, topicIndex.get(topic)!),
			id: topic.topic_id,
			topic,
			skillId: item.skill.skill_id,
			modules: [...topic.modules]
				.sort((a, b) => a.order - b.order)
				.map((module) => ({
					id: module.module_id,
					module,
					topicId: topic.topic_id,
					skillId: item.skill.skill_id,
					at: warp(polygonCentroid(moduleCells.get(module)!)),
					plot: toPath(shape(moduleCells.get(module)!)),
				})),
		}));
		return {
			...region(
				skillCells.get(item)!,
				item.topics.flatMap((topic) => topic.modules),
				i + 1,
			),
			id: item.skill.skill_id,
			skill: item.skill,
			topics,
		};
	});
	const mapTopics = mapSkills.flatMap((skill) => skill.topics).sort((a, b) => a.index - b.index);
	const mapModules = mapTopics.flatMap((topic) => topic.modules).sort((a, b) => a.module.order - b.module.order);

	const landShape = shape(land);
	const landBounds = boundsOf(landShape);
	// A plan of a handful of modules makes a small island; the sea and its decoration shrink with it
	const decor = Math.min(1, Math.sqrt(moduleCount) / 8);
	const margin = UNIT * 3.2 * decor;
	const bounds: Bounds = { x0: landBounds.x0 - margin, y0: landBounds.y0 - margin, x1: landBounds.x1 + margin, y1: landBounds.y1 + margin };
	const landCentre = warp(polygonCentroid(land));

	// Little waves scattered over the sea, kept clear of the coast
	const random = mulberry32(seed + 3);
	const shore = landShape.map((point) => lerp(landCentre, point, 1.12));
	const waves: Pt[] = [];
	for (let i = 0; i < 400 && waves.length < 70; i++) {
		const point: Pt = [bounds.x0 + random() * (bounds.x1 - bounds.x0), bounds.y0 + random() * (bounds.y1 - bounds.y0)];
		if (!polygonContains(shore, point)) waves.push(point);
	}

	// The compass goes in whichever right-hand corner of the land's bounding box is further from the
	// coast. The left-hand corners sit under the title and the key.
	const corners: Pt[] = [
		[landBounds.x1, landBounds.y0],
		[landBounds.x1, landBounds.y1],
	];
	const clearance = (corner: Pt) => Math.min(...landShape.map((point) => Math.hypot(point[0] - corner[0], point[1] - corner[1])));
	const compass = corners.reduce((best, corner) => (clearance(corner) > clearance(best) ? corner : best));

	// Trees: up to two per plot, kept away from the plot's corners and from the room that the
	// module's stop and its topic's stop take with their labels
	const topicAt = new Map(mapTopics.map((topic) => [topic.id, topic.at]));
	const crowds = (point: Pt, stop: Pt) => Math.abs(point[0] - stop[0]) < UNIT * 0.42 && point[1] - stop[1] > -UNIT * 0.2 && point[1] - stop[1] < UNIT * 0.5;
	const trees: Pt[] = [];
	for (const stop of mapModules) {
		const plot = moduleCells.get(stop.module)!;
		const box = boundsOf(plot);
		let planted = 0;
		for (let attempt = 0; attempt < 14 && planted < 2; attempt++) {
			const raw: Pt = [box.x0 + random() * (box.x1 - box.x0), box.y0 + random() * (box.y1 - box.y0)];
			if (!polygonContains(plot, raw)) continue;
			if (plot.some((corner) => Math.hypot(corner[0] - raw[0], corner[1] - raw[1]) < UNIT * 0.16)) continue;
			const point = warp(raw);
			if (crowds(point, stop.at) || crowds(point, topicAt.get(stop.topicId)!)) continue;
			trees.push(point);
			planted++;
		}
	}

	const start = mapModules[0].at;
	const finish = mapModules[mapModules.length - 1].at;
	/** A coarse route is the same walk seen from further out: start flag, each region once, finish flag. */
	const coarse = (regions: Region[]) => {
		const reached = reachedIndex(regions.map((item) => item.status));
		const allDone = regions.every((item) => item.status === "done");
		return routePaths([start, ...regions.map((item) => item.at), finish], allDone ? regions.length + 1 : reached + 1);
	};

	const landArea = moduleCount * UNIT * UNIT;
	const doneModules = mapModules.filter(({ module }) => module.status === "done");
	return {
		plan,
		bounds,
		land: { path: toPath(landShape), polygon: landShape, bounds: landBounds, at: landCentre },
		skills: mapSkills,
		topics: mapTopics,
		modules: mapModules,
		routes: {
			skills: coarse(mapSkills),
			topics: coarse(mapTopics),
			modules: routePaths(
				mapModules.map((stop) => stop.at),
				reachedIndex(mapModules.map((stop) => stop.module.status)),
			),
		},
		start,
		finish,
		current: mapModules.find(({ module }) => module.status === "current") ?? null,
		spacing: {
			skills: Math.sqrt(landArea / mapSkills.length),
			topics: Math.sqrt(landArea / mapTopics.length),
			modules: UNIT,
		},
		waves,
		boats: waves.splice(0, 3),
		trees,
		compass,
		decor,
		totals: {
			modules: mapModules.length,
			done: doneModules.length,
			minutes: sum(mapModules.map(({ module }) => module.minutes)),
			minutesDone: sum(doneModules.map(({ module }) => module.minutes)),
		},
	};
}

/** The region of a list that contains a point, if any. */
export function regionAt<T extends { polygon: Pt[] }>(regions: T[], point: Pt): T | null {
	return regions.find((item) => polygonContains(item.polygon, point)) ?? null;
}
