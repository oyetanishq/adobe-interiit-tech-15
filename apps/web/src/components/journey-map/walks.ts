/**
 * Walks marked by hand on the island pictures.
 *
 * Left to itself the map works out where an island's stops stand from the outline of its ground
 * (placement.ts). A picture can instead carry a walk: a line a person drew over it, the way the eye
 * would walk the island. That island's stops then stand evenly along the line, however many there
 * are, and the trail between them follows it.
 *
 * The walks are in walks.json, one for each marked picture, as points in percentages of the picture
 * from its top left. The file is made with the marking page (tools/island-walks: open
 * /tools/island-walks while `pnpm dev` runs), so do not edit it by hand. A picture with no walk, or
 * with a walk too short for the stops it is given, keeps the worked-out places.
 *
 * No React and no DOM in here: it runs the same in a test.
 */
import marked from "./walks.json" with { type: "json" };
import { groundTrail, MAX_ISLAND_STOPS, placeStops, type Spot } from "./placement.ts";
import type { Terrain } from "./terrain.ts";

/** Stops can be told apart once they are this many pixels from each other (the template's figure). */
export const STOP_GAP = 51;
/** The map can always be zoomed in until an island is this many pixels wide. */
export const WIDEST_ISLAND = 2000;
/**
 * The closest two stops may stand on a walk, as a percentage of the picture's width. Any closer and
 * the map could not be zoomed in far enough for the island to open. The 5% is room for rounding.
 */
export const CLOSEST = ((STOP_GAP * 100) / WIDEST_ISLAND) * 1.05;

/** A walk: its points in the order they are walked, each [x, y]. */
export type Walk = number[][];

/** The marked walks, by picture. */
export const WALKS: Record<string, Walk> = marked;

export type Laid = {
	/** Where each stop stands, in the order the route visits them */
	stops: Spot[];
	/** The trail from each stop to the next */
	legs: Spot[][];
	/** The stops stand on a marked walk, not on places worked out from the ground's outline */
	marked: boolean;
};

/** Distance as a percentage of the picture's width, whichever way it runs. */
const apart = (a: Spot, b: Spot, aspect: number) => Math.hypot(a.x - b.x, (a.y - b.y) / aspect);

/** The distance between the two closest of some stops, as a percentage of the picture's width. */
export function closestPair(stops: Spot[], aspect: number): number {
	let gap = Infinity;
	for (let a = 0; a < stops.length; a += 1) {
		for (let b = a + 1; b < stops.length; b += 1) gap = Math.min(gap, apart(stops[a], stops[b], aspect));
	}
	return gap;
}

/**
 * Stops spread evenly along a walk, from its first point to its last; a single stop stands in the
 * middle. Each leg of the trail is the stretch of the walk between two stops.
 */
export function alongWalk(walk: Walk, count: number, aspect: number): { stops: Spot[]; legs: Spot[][] } {
	const points = walk.map(([x, y]): Spot => ({ x, y }));
	// How far along the walk each of its points is
	const reached = [0];
	for (let i = 1; i < points.length; i += 1) reached.push(reached[i - 1] + apart(points[i - 1], points[i], aspect));
	const length = reached[reached.length - 1];
	const marks = count === 1 ? [length / 2] : Array.from({ length: count }, (_, i) => (i === count - 1 ? length : (length * i) / (count - 1)));

	let end = 1;
	const stops = marks.map((mark): Spot => {
		while (end < points.length - 1 && reached[end] < mark) end += 1;
		const from = points[end - 1];
		const to = points[end];
		const span = reached[end] - reached[end - 1];
		const t = span ? (mark - reached[end - 1]) / span : 0;
		return { x: from.x + (to.x - from.x) * t, y: from.y + (to.y - from.y) * t };
	});
	const legs = stops.slice(1).map((to, i) => [stops[i], ...points.filter((_, p) => reached[p] > marks[i] && reached[p] < marks[i + 1]), to]);
	return { stops, legs };
}

/**
 * How many stops a walk holds: every number of stops up to this one stays far enough apart on it.
 * A walk that doubles back on itself holds fewer than its length suggests, because stops on its two
 * passes come close to each other.
 */
export function walkHolds(walk: Walk | undefined, aspect: number): number {
	if (!walk || walk.length < 2) return 0;
	let count = 0;
	while (count < MAX_ISLAND_STOPS && closestPair(alongWalk(walk, count + 1, aspect).stops, aspect) >= CLOSEST) count += 1;
	return count;
}

/**
 * Where an island's stops stand and the trail between them: along the picture's marked walk where it
 * has one that holds this many, otherwise on the places worked out from the outline of its ground.
 */
export function layStops(terrain: Terrain, count: number, walk: Walk | undefined = WALKS[terrain.asset]): Laid {
	const aspect = terrain.width / terrain.height;
	if (walk && count <= walkHolds(walk, aspect)) return { ...alongWalk(walk, count, aspect), marked: true };
	const stops = placeStops(terrain, count);
	return { stops, legs: stops.slice(1).map((to, i) => groundTrail(terrain, stops[i], to)), marked: false };
}
