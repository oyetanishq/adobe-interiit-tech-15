/**
 * The island map's plan-to-map code (src/components/journey-map), checked without a browser.
 * Run with `pnpm test`. The placement checks are the FORK template's own (tests/journey.test.js there);
 * the rest feed it roadmaps of odd shapes and sizes, made here and saved nowhere.
 */
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import test from "node:test";

import { choosePictures, islandParts, PAIRING } from "../src/components/journey-map/islands.ts";
import { namesThatFit } from "../src/components/journey-map/names.ts";
import { atlasLayout, groundTrail, islandAnchors, MAX_ISLAND_STOPS, onGround, placeStops, rowLength } from "../src/components/journey-map/placement.ts";
import { TERRAINS, type Terrain } from "../src/components/journey-map/terrain.ts";
import { alongWalk, CLOSEST, closestPair, layStops, STOP_GAP, walkHolds, WALKS, WIDEST_ISLAND, type Walk } from "../src/components/journey-map/walks.ts";
import { buildWorld, detailOf, ISLAND_WIDTH, type World } from "../src/components/journey-map/world.ts";
import { statusLabel, type Plan, type PlanSkill } from "../src/components/journey-map/plan.ts";

const file = (path: string) => new URL(path, import.meta.url);
const sample = JSON.parse(readFileSync(file("./fixtures/sample-plan.json"), "utf8")) as Plan;

/** A roadmap with the given skills; each skill lists how many modules its topics hold. Stops are numbered in the order given. */
function roadmap(skills: { id: string; topics: number[] }[], goalId = "sde", done = 0): Plan {
	let order = 0;
	const made = skills.map(
		({ id, topics }): PlanSkill => ({
			skill_id: id,
			name: `Skill ${id}`,
			importance: "MUST",
			required_level: 2,
			topics: topics.map((count, t) => ({
				topic_id: `${id}.t${t}`,
				name: `Topic ${t} of ${id}`,
				level: 1,
				modules: Array.from({ length: count }, (_, m) => {
					order += 1;
					return { module_id: `${id}.t${t}.m${m}`, title: `Module ${order}`, order, status: order <= done ? "done" : order === done + 1 ? "current" : "upcoming", level: 1, minutes: 60, first_day: "2025-08-04", last_day: "2025-08-05" };
				}),
			})),
		}),
	);
	return { version: 1, student_id: "test", hard_date: null, goal: { goal_id: goalId, name: "Goal", description: "", variant: { variant_id: "v", name: "Variant", description: "", skills: made } } };
}

const everyModule = (world: World) => world.islands.flatMap((island) => island.modules.map((module) => module.module_id));
const pictures = (world: World) => world.islands.map((island) => island.terrain.asset);

test("there are thirty pictures, each with its file and room for 28 stops", () => {
	const all = Object.values(TERRAINS);
	assert.equal(all.length, 30);
	for (const terrain of all) {
		assert(existsSync(file(`../public/fork/journey/${terrain.asset}.webp`)), `${terrain.asset}.webp is missing from public/fork/journey`);
		assert.equal(islandAnchors(terrain).length, MAX_ISLAND_STOPS, `${terrain.asset} has too little ground`);
	}
	for (const asset of Object.values(PAIRING)) assert(TERRAINS[asset], `the pairing table names a picture that does not exist: ${asset}`);
});

test("any number of stops from 1 to 28 finds its own place on the ground of every island", () => {
	for (const terrain of Object.values(TERRAINS)) {
		for (let count = 1; count <= MAX_ISLAND_STOPS; count++) {
			const places = placeStops(terrain, count);
			assert.equal(places.length, count);
			assert.equal(new Set(places.map(({ x, y }) => `${x},${y}`)).size, count, `${terrain.asset} put two of ${count} stops in one place`);
			assert(places.every(({ x, y }) => onGround(terrain, x, y)), `${terrain.asset} put a stop off the ground`);
		}
	}
});

test("ground trails turn around buildings rather than crossing them", () => {
	const terrain: Terrain = {
		asset: "test",
		family: "software",
		width: 1536,
		height: 1024,
		bounds: [0, 0, 100, 100],
		polygon: [[0, 0], [100, 0], [100, 100], [0, 100]],
		obstacles: [[[35, 35], [60, 35], [60, 65], [35, 65]]],
	};
	const from = { x: 10, y: 50 };
	const to = { x: 90, y: 50 };
	const path = groundTrail(terrain, from, to);
	assert.equal(path[0], from);
	assert.equal(path.at(-1), to);
	const turns = path.slice(1, -1);
	assert.equal(turns.length, 2);
	assert(turns.every(({ y }) => y === 35) || turns.every(({ y }) => y === 65));
});

test("rows grow with the roadmap, and islands never share a cell", () => {
	assert.deepEqual([1, 3, 4, 12, 14, 40, 100].map(rowLength), [1, 3, 4, 5, 5, 9, 14]);
	for (const count of [1, 2, 7, 14, 40, 137]) {
		const { size, positions } = atlasLayout(count);
		assert.equal(positions.length, count);
		assert.equal(new Set(positions.map(([x, y]) => `${Math.round(x / 340)}/${Math.round(y / 285)}`)).size, count);
		assert(positions.every(([x, y]) => x > 0 && y > 0 && x < size[0] && y < size[1]));
	}
});

test("on the line map islands grow with their topics, go left to right, and rise and fall in turn", () => {
	const world = buildWorld(sample);
	const { islands } = world;
	for (let i = 1; i < islands.length; i++) {
		assert(islands[i].box.x0 > islands[i - 1].box.x1, `${islands[i].id} overlaps the island before it`);
		const [a, b] = [islands[i - 1], islands[i]];
		if (a.topics.length < b.topics.length) assert(a.width < b.width, `${a.id} has fewer topics but is not smaller`);
		if (a.topics.length === b.topics.length) assert.equal(a.width, b.width);
	}
	const widths = islands.map((island) => island.width / ISLAND_WIDTH);
	assert(Math.abs(Math.min(...widths) - 0.7) < 0.01 && Math.abs(Math.max(...widths) - 1.4) < 0.01);
	// every other island is above the line through the middles, the rest below
	const middle = (Math.min(...islands.map((island) => island.y)) + Math.max(...islands.map((island) => island.y))) / 2;
	assert(islands.every((island, i) => (i % 2 ? island.y > middle - 1 : island.y < middle + 1)));
	assert.deepEqual(buildWorld(sample).islands.map((island) => [island.x, island.y]), islands.map((island) => [island.x, island.y]), "the same roadmap gives the same wave");
});

test("switched back to rows, every island is the template's size", () => {
	const world = buildWorld(sample, undefined, "rows");
	assert(world.islands.every((island) => island.width === ISLAND_WIDTH));
	assert(world.islands.every((island) => island.box.x0 >= 0 && island.box.x1 <= world.width && island.box.y1 <= world.height));
});

test("the sample roadmap becomes fourteen islands in study order, each with its own picture", () => {
	const world = buildWorld(sample);
	assert.equal(world.islands.length, 14);
	assert.equal(world.routes.length, 13);
	assert.equal(new Set(pictures(world)).size, 14);
	// the route leaves web backend for a networks module it needs, and comes back to both later
	assert.deepEqual(
		world.islands.slice(7, 10).map((island) => island.name),
		["Web and backend development · part 1 of 2", "Computer networks · part 1 of 2", "Web and backend development · part 2 of 2"],
	);
	assert.equal(world.islands[13].id, "networks#2");
	// so the topics on every island are numbered one after another
	for (const island of world.islands) {
		island.topics.forEach((topic, i) => assert.equal(topic.number, island.topics[0].number + i, `${island.id} skips a number`));
	}
	assert.equal(world.islands.find((island) => island.id === "dsa")?.terrain.asset, "algorithms");
	assert.equal(world.islands.find((island) => island.id === "databases_sql")?.terrain.asset, "software-query-delta");

	assert.equal(world.totals.modules, 77);
	assert.equal(new Set(everyModule(world)).size, 77);
	assert.deepEqual(world.order.map(({ module }) => module.order), Array.from({ length: 77 }, (_, i) => i + 1));
	assert.equal(world.current?.module.title, "Binary search");
	assert.equal(world.current?.topic.topic.name, "Sorting and searching");
	assert.equal(world.current?.island.id, "dsa");

	// topics are numbered along the whole roadmap, in the order they are first studied
	assert.equal(world.topics.length, 51);
	assert.deepEqual(world.topics.map((topic) => topic.number), Array.from({ length: 51 }, (_, i) => i + 1));
	assert.equal(world.topics.filter((topic) => topic.here).length, 1);

	const firsts = world.islands.map((island) => Math.min(...island.modules.map((module) => module.order)));
	assert.deepEqual(firsts, [...firsts].sort((a, b) => a - b));
	for (const island of world.islands) {
		assert(island.box.x0 >= 0 && island.box.y0 >= 0 && island.box.x1 <= world.width && island.box.y1 <= world.height, `${island.id} is off the map`);
	}
});

test("an opened island has one stop for each topic, on its picture, and a trail between them", () => {
	const world = buildWorld(sample);
	for (const island of world.islands) {
		const { stops, legs, gap } = detailOf(island);
		assert.deepEqual(stops.map((stop) => stop.id), island.topics.map((topic) => topic.id));
		assert.equal(legs.length, Math.max(0, stops.length - 1));
		assert(stops.every((stop) => stop.x > island.box.x0 && stop.x < island.box.x1 && stop.y > island.box.y0 && stop.y < island.box.y1));
		// a topic's modules are counted on its stop, not drawn
		assert.equal(stops.reduce((all, stop) => all + stop.total, 0), island.total);
		// the map can be zoomed in far enough for the island to open
		if (stops.length > 1) assert(STOP_GAP / gap <= WIDEST_ISLAND / Math.min(...world.islands.map((other) => other.width)), `${island.id} has stops too close together to open`);
		assert.equal(detailOf(island), detailOf(island), "the stops are worked out once");
	}
	const dsa = world.islands.find((island) => island.id === "dsa")!;
	assert.equal(dsa.topics.length, 8);
	assert.equal(dsa.total, 25);
	const sorting = detailOf(dsa).stops.find((stop) => stop.here)!;
	assert.deepEqual([sorting.topic.name, sorting.done, sorting.total, sorting.status], ["Sorting and searching", 1, 3, "current"]);
});

test("a roadmap with one skill and one module is one island with one stop", () => {
	const world = buildWorld(roadmap([{ id: "only", topics: [1] }]));
	assert.equal(world.islands.length, 1);
	assert.equal(world.routes.length, 0);
	assert.equal(detailOf(world.islands[0]).stops.length, 1);
	assert.equal(detailOf(world.islands[0]).legs.length, 0);
});

test("a skill with more topics than an island holds continues on another island, in even shares", () => {
	const topics = (count: number, modules = 2) => Array.from({ length: count }, () => modules);
	const shares = (count: number) => islandParts(roadmap([{ id: "long", topics: topics(count) }]).goal.variant.skills).map((part) => part.topics.length);
	assert.deepEqual(shares(28), [28]);
	assert.deepEqual(shares(30), [15, 15]);
	assert.deepEqual(shares(60), [20, 20, 20]);
	// a topic is never cut, however many modules it holds
	assert.deepEqual(islandParts(roadmap([{ id: "deep", topics: [3, 90] }]).goal.variant.skills).map((part) => part.modules.length), [93]);

	const world = buildWorld(roadmap([{ id: "a", topics: [2] }, { id: "long", topics: topics(60) }, { id: "z", topics: [2] }]));
	assert.deepEqual(world.islands.map((island) => island.id), ["a", "long", "long#2", "long#3", "z"]);
	assert.equal(world.islands[2].name, "Skill long · part 2 of 3");
	assert.equal(new Set(pictures(world)).size, 5);
});

test("a skill the route leaves and comes back to continues on a later island", () => {
	// topic orders: a.t0 = 1–2, b.t0 = 3, a.t1 = 4, b.t1 = 5–6, a.t2 = 7
	const plan = roadmap([{ id: "a", topics: [2, 1, 1] }, { id: "b", topics: [1, 2] }]);
	const [a, b] = plan.goal.variant.skills;
	const at = (module: { order: number }, order: number) => (module.order = order);
	at(a.topics[0].modules[0], 1);
	at(a.topics[0].modules[1], 2);
	at(b.topics[0].modules[0], 3);
	at(a.topics[1].modules[0], 4);
	at(b.topics[1].modules[0], 5);
	at(b.topics[1].modules[1], 6);
	at(a.topics[2].modules[0], 7);
	const world = buildWorld(plan);
	assert.deepEqual(world.islands.map((island) => island.id), ["a", "b", "a#2", "b#2", "a#3"]);
	assert.deepEqual(world.islands.map((island) => island.name), ["Skill a · part 1 of 3", "Skill b · part 1 of 2", "Skill a · part 2 of 3", "Skill b · part 2 of 2", "Skill a · part 3 of 3"]);
	assert.deepEqual(world.islands.map((island) => island.topics.map((topic) => topic.number)), [[1], [2], [3], [4], [5]]);
	// a topic stays whole, on the island where it is first studied, even when its modules are apart on the route
	const moved = structuredClone(plan);
	moved.goal.variant.skills[0].topics[0].modules[1].order = 8;
	assert.deepEqual(buildWorld(moved).islands[0].modules.map((module) => module.order), [1, 8]);
});

test("a hundred skills nobody paired, of 1 to 60 topics, all get islands", () => {
	let seed = 7;
	const random = () => (seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648;
	const skills = Array.from({ length: 100 }, (_, i) => {
		const topics = Array.from({ length: 1 + Math.floor(random() * 12) }, () => 1 + Math.floor(random() * 10));
		return { id: `unknown_${i}`, topics };
	});
	skills[40] = { id: "unknown_40", topics: Array.from({ length: 60 }, () => 2) };
	const plan = roadmap(skills, "some_new_goal", 30);
	const world = buildWorld(plan);

	const modules = skills.reduce((all, skill) => all + skill.topics.reduce((a, b) => a + b, 0), 0);
	const topics = skills.reduce((all, skill) => all + skill.topics.length, 0);
	assert.equal(world.totals.modules, modules);
	assert.equal(new Set(everyModule(world)).size, modules, "every module is on exactly one island");
	assert.equal(world.topics.length, topics);
	assert.equal(world.islands.length, 102);
	assert(world.islands.every((island) => island.topics.length <= MAX_ISLAND_STOPS));
	assert.equal(world.islands.filter((island) => island.skill.skill_id === "unknown_40").length, 3);
	for (const island of world.islands) assert.equal(detailOf(island).stops.length, island.topics.length);

	// thirty pictures: each is used before any repeats, and the same picture is never close to itself
	assert.equal(new Set(pictures(world)).size, 30);
	const last = new Map<string, number>();
	pictures(world).forEach((asset, index) => {
		if (last.has(asset)) assert(index - last.get(asset)! >= 8, `${asset} repeats ${index - last.get(asset)!} islands apart`);
		last.set(asset, index);
	});
});

test("two skills paired with the same picture: the earlier keeps it, the other is given one", () => {
	const plan = roadmap([{ id: "system_design", topics: [4] }, { id: "process_design", topics: [2] }]);
	assert.equal(PAIRING.system_design, PAIRING.process_design);
	const world = buildWorld(plan);
	assert.equal(world.islands[0].terrain.asset, "engineering-summit");
	assert.notEqual(world.islands[1].terrain.asset, "engineering-summit");
	// a picture the roadmap names itself comes before the table
	plan.goal.variant.skills[1].art = "island-kinetics-basin";
	assert.equal(buildWorld(plan).islands[1].terrain.asset, "island-kinetics-basin");
});

test("an automatic picture comes from the goal's own sets first, large ones first", () => {
	const parts = islandParts(roadmap([{ id: "new_a", topics: [3] }, { id: "new_b", topics: [9] }], "chemical_new").goal.variant.skills);
	const chosen = choosePictures(parts, "chemical_new");
	assert(chosen.every((terrain) => terrain.family === "engineering" && terrain.width === 1536));
	assert.notEqual(chosen[0].asset, chosen[1].asset);
	assert.deepEqual(choosePictures(parts, "chemical_new"), chosen, "the choice is the same every time");
});

test("the same roadmap gives the same map, and a changed one rebuilds only what changed", () => {
	const plan = roadmap([{ id: "a", topics: [3, 2] }, { id: "b", topics: [4] }, { id: "c", topics: [2, 2] }], "sde", 2);
	const world = buildWorld(plan);
	const shape = (w: World) => JSON.stringify(w.islands.map((island) => [island.id, island.terrain.asset, island.x, island.y, detailOf(island).stops.map((stop) => [stop.id, stop.number, stop.x, stop.y, stop.status]), detailOf(island).legs]));
	assert.equal(shape(buildWorld(structuredClone(plan))), shape(world));

	// the student finishes the stop they are on: only that island is new
	const next = structuredClone(plan);
	const modules = next.goal.variant.skills.flatMap((skill) => skill.topics.flatMap((topic) => topic.modules));
	modules[2].status = "done";
	modules[3].status = "current";
	const after = buildWorld(next, world);
	assert.notEqual(after.islands[0], world.islands[0]);
	assert.equal(after.islands[1], world.islands[1]);
	assert.equal(after.islands[2], world.islands[2]);
	assert.equal(after.totals.done, 3);
	assert.equal(after.current?.module.order, 4);
});

test("topic names show only where they cover nothing, the one being studied first, and more as you zoom in", () => {
	const dsa = buildWorld(sample).islands.find((island) => island.id === "dsa")!;
	const { stops } = detailOf(dsa);
	const current = stops.find((stop) => stop.here)!;
	const counts = [0.3, 0.6, 1.2, 2.4].map((zoom) => {
		const names = namesThatFit(stops, zoom, [current.id]);
		assert(names.has(current.id), "the topic being studied always shows its name");
		// no two names showing overlap, and none covers another stop's pin
		const shown = stops.filter((stop) => names.has(stop.id));
		const card = (x: number, y: number) => ({ l: x * zoom + 29, t: y * zoom - 25, r: x * zoom + 191, b: y * zoom + 31 });
		for (const a of shown) {
			if (a === current) continue;
			const box = card(a.x, a.y);
			for (const b of shown) if (b !== a) assert(!(box.l < card(b.x, b.y).r && box.r > card(b.x, b.y).l && box.t < card(b.x, b.y).b && box.b > card(b.x, b.y).t), "two names overlap");
			for (const b of stops) if (b !== a) assert(!(box.l < b.x * zoom + 23 && box.r > b.x * zoom - 23 && box.t < b.y * zoom + 14 && box.b > b.y * zoom - 32), "a name covers a pin");
		}
		return names.size;
	});
	assert(counts[0] <= counts[1] && counts[1] <= counts[2] && counts[2] <= counts[3]);
	assert(counts[3] > counts[0]);
	assert.equal(namesThatFit(stops, 50).size, stops.length, "far enough in, every name fits");
});

// A walk as the marking page saves one: up the left, across the top and down the right of a picture
const walk: Walk = [[20, 80], [20, 30], [50, 20], [80, 30], [80, 80]];
const ASPECT = 1.5;

test("stops stand evenly along a marked walk, from its first point to its last, for any number of them", () => {
	const onWalk = (spot: { x: number; y: number }) =>
		walk.slice(1).some(([bx, by], i) => {
			const [ax, ay] = walk[i];
			const along = ((spot.x - ax) * (bx - ax) + (spot.y - ay) * (by - ay)) / ((bx - ax) ** 2 + (by - ay) ** 2);
			return along >= -1e-9 && along <= 1 + 1e-9 && Math.hypot(ax + (bx - ax) * along - spot.x, ay + (by - ay) * along - spot.y) < 1e-9;
		});
	// measured as on screen: a percent across is half as long again as a percent down
	const length = (points: { x: number; y: number }[]) => points.slice(1).reduce((sum, to, i) => sum + Math.hypot(to.x - points[i].x, (to.y - points[i].y) / ASPECT), 0);

	for (let count = 1; count <= MAX_ISLAND_STOPS; count += 1) {
		const { stops, legs } = alongWalk(walk, count, ASPECT);
		assert.equal(stops.length, count);
		assert.equal(legs.length, count - 1);
		assert(stops.every(onWalk), `a stop is off the walk at ${count}`);
		assert.equal(new Set(stops.map(({ x, y }) => `${x},${y}`)).size, count, `two stops share a place at ${count}`);
		if (count === 1) continue;

		assert.deepEqual([stops[0], stops[count - 1]], [{ x: 20, y: 80 }, { x: 80, y: 80 }]);
		const walked = legs.map(length);
		for (const leg of walked) assert(Math.abs(leg - walked[0]) < 1e-9, `the stops are not evenly spaced at ${count}`);
		// each leg runs from its stop to the next and turns only at the walk's own points
		legs.forEach((leg, i) => {
			assert.deepEqual([leg[0], leg[leg.length - 1]], [stops[i], stops[i + 1]]);
			assert(leg.every(onWalk));
		});
	}
	assert.deepEqual(alongWalk(walk, 1, ASPECT).stops, [{ x: 50, y: 20 }], "one stop stands in the middle");
	assert.deepEqual(alongWalk(walk, 2, ASPECT).legs, [[{ x: 20, y: 80 }, { x: 20, y: 30 }, { x: 50, y: 20 }, { x: 80, y: 30 }, { x: 80, y: 80 }]]);
});

test("a picture uses its walk while the walk keeps the stops apart, and the worked-out places otherwise", () => {
	const terrain = TERRAINS["software-systems"];
	const aspect = terrain.width / terrain.height;
	const automatic = (count: number) => assert.deepEqual(layStops(terrain, count, undefined).stops, placeStops(terrain, count));

	// no walk, or less than a line: the worked-out places
	assert.equal(layStops(terrain, 5, undefined).marked, false);
	assert.equal(layStops(terrain, 5, [[40, 40]]).marked, false);
	automatic(5);

	// a long walk holds a full island
	assert.equal(walkHolds(walk, aspect), MAX_ISLAND_STOPS);
	for (let count = 1; count <= MAX_ISLAND_STOPS; count += 1) {
		const laid = layStops(terrain, count, walk);
		assert.equal(laid.marked, true);
		assert.deepEqual(laid.stops, alongWalk(walk, count, aspect).stops);
		assert(count === 1 || closestPair(laid.stops, aspect) >= CLOSEST);
	}

	// a short walk holds only what it can keep apart; past that the island falls back, and still opens
	const short: Walk = [[40, 50], [60, 50]];
	const holds = walkHolds(short, aspect);
	assert.equal(holds, Math.floor(20 / CLOSEST) + 1);
	assert.equal(layStops(terrain, holds, short).marked, true);
	const over = layStops(terrain, holds + 1, short);
	assert.equal(over.marked, false);
	assert.deepEqual(over.stops, placeStops(terrain, holds + 1));
	assert.equal(walkHolds(undefined, aspect), 0);
	assert.equal(walkHolds([[40, 50], [40, 50]], aspect), 1, "a walk with no length holds one stop");

	// a walk that comes back along itself holds few: its two passes put stops side by side
	const doubled: Walk = [[20, 50], [80, 50], [80, 51], [45, 51]];
	const few = walkHolds(doubled, aspect);
	assert(few >= 2 && few < MAX_ISLAND_STOPS);
	for (let count = 1; count <= MAX_ISLAND_STOPS; count += 1) assert.equal(layStops(terrain, count, doubled).marked, count <= few, `the walk is used for ${count} stops, or not, against what it holds`);

	// whatever the walk, the map can be zoomed in far enough to open the island
	for (const laid of [layStops(terrain, MAX_ISLAND_STOPS, walk), over, layStops(terrain, MAX_ISLAND_STOPS, short)]) {
		assert(STOP_GAP / ((closestPair(laid.stops, aspect) * ISLAND_WIDTH) / 100) <= WIDEST_ISLAND / ISLAND_WIDTH);
	}
});

test("every walk in walks.json is for one of the pictures and is a line on it", () => {
	for (const [asset, points] of Object.entries(WALKS)) {
		assert(TERRAINS[asset], `walks.json has a walk for ${asset}, which is not a picture`);
		assert(points.length >= 2, `${asset}'s walk needs two points or more`);
		assert(points.every((point) => point.length === 2 && point.every((value) => Number.isFinite(value) && value >= 0 && value <= 100)), `${asset}'s walk leaves the picture`);
		assert(walkHolds(points, TERRAINS[asset].width / TERRAINS[asset].height) >= 2, `${asset}'s walk has no length`);
	}
});

test("modules the student's answers already show are on the map as known, and take none of the roadmap's time", () => {
	// a.t0 is known (two modules, never scheduled); a.t1 and b.t0 are the roadmap's work, the first done
	const plan = roadmap([{ id: "a", topics: [2, 1] }, { id: "b", topics: [2] }], "sde", 3);
	const [a] = plan.goal.variant.skills;
	for (const module of a.topics[0].modules) module.kind = "known";
	const world = buildWorld(plan);

	assert.deepEqual(world.totals, { modules: 3, done: 1, minutes: 180, minutesDone: 60 });
	const known = world.topics.find((topic) => topic.id === "a.t0")!;
	assert.deepEqual([known.status, known.done, known.total, known.minutes], ["done", 2, 2, 0]);
	assert.equal(world.islands[0].minutes, 60, "the island's time is its one scheduled module");
	assert.equal(statusLabel("known", "done"), "Proved");
	assert.equal(world.current?.module.module_id, "b.t0.m0");
});
