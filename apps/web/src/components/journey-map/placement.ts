/**
 * Where things go on the island map: the places a stop can stand on an island, the order a route
 * visits them in, the trail between two stops, and the grid the islands sit on.
 *
 * A port of the FORK template's journey-placement.js (template/fork-react), kept as it is so the map
 * matches the template's. Three things differ:
 *   - functions take a terrain, where the template looks one up by track and island;
 *   - the grid's rows grow with the number of islands (the template always uses four to a row);
 *   - two parts of the template are left out because nothing here would use them: stops pinned to a
 *     chosen place (a roadmap's stops are placed afresh each time), and the gaps it cuts where a trail
 *     crosses itself.
 *
 * Positions on an island are percentages of its picture, from the top left. No React and no DOM in
 * here: it runs the same in a test.
 */
import type { Outline, Terrain } from "./terrain.ts";

/** The most stops one island holds. */
export const MAX_ISLAND_STOPS = 28;

export type Spot = { x: number; y: number };

const anchorsByTerrain = new WeakMap<Terrain, readonly Spot[]>();
const groundGraphs = new WeakMap<Terrain, { vertices: Spot[]; graph: boolean[][] }>();
const squaredDistance = (a: Spot, b: Spot, aspect = 1) => ((a.x - b.x) * aspect) ** 2 + (a.y - b.y) ** 2;

function landContains(polygon: Outline, x: number, y: number): boolean {
	let inside = false;
	for (let index = 0; index < polygon.length; index += 1) {
		const [ax, ay] = polygon[index];
		const [bx, by] = polygon[(index + 1) % polygon.length];
		if (ay > y !== by > y && x < ax + ((bx - ax) * (y - ay)) / (by - ay)) inside = !inside;
	}
	return inside;
}

function touchesOutline(polygon: Outline, x: number, y: number): boolean {
	return polygon.some(([ax, ay], index) => {
		const [bx, by] = polygon[(index + 1) % polygon.length];
		const along = (x - ax) * (bx - ax) + (y - ay) * (by - ay);
		const area = (x - ax) * (by - ay) - (y - ay) * (bx - ax);
		return Math.abs(area) < 0.001 && along >= -0.001 && along <= (bx - ax) ** 2 + (by - ay) ** 2 + 0.001;
	});
}

/** Whether a point is on the island's ground and not inside a building. */
export function onGround(terrain: Terrain, x: number, y: number, allowEdge = false): boolean {
	const { polygon, obstacles } = terrain;
	return (
		(landContains(polygon, x, y) || (allowEdge && touchesOutline(polygon, x, y))) &&
		!obstacles.some((outline) => landContains(outline, x, y) && !(allowEdge && touchesOutline(outline, x, y)))
	);
}

function makeAnchors(terrain: Terrain): readonly Spot[] {
	const { polygon, width, height } = terrain;
	const aspect = width / height;
	const columns = polygon.map(([x]) => x);
	const rows = polygon.map(([, y]) => y);
	const left = Math.min(...columns);
	const right = Math.max(...columns);
	const top = Math.min(...rows);
	const bottom = Math.max(...rows);
	// Where a route arrives: low on the left, as on the template's islands
	const arrival = { x: left + (right - left) * 0.23, y: bottom - (bottom - top) * 0.15 };
	const candidates: (Spot & { spacing: number })[] = [];

	for (let row = 0; row <= 27; row += 1) {
		const y = 3.5 * row + 2;
		for (let col = 0; col <= 35; col += 1) {
			const x = 2.75 * col + 1.5 + (row % 2) * 1.375;
			const clear = [
				[x, y],
				[x - 1.5, y],
				[x + 1.5, y],
				[x, y - 2],
				[x, y + 2],
			].every(([px, py]) => onGround(terrain, px, py));
			if (clear) candidates.push({ x, y, spacing: Infinity });
		}
	}

	// Each new anchor fills the widest gap left by those already selected.
	let next = candidates.reduce<(Spot & { spacing: number }) | null>(
		(nearest, point) => (!nearest || squaredDistance(point, arrival, aspect) < squaredDistance(nearest, arrival, aspect) ? point : nearest),
		null,
	);
	const anchors: Spot[] = [];
	while (next && anchors.length < MAX_ISLAND_STOPS) {
		const selected = next;
		anchors.push(Object.freeze({ x: selected.x, y: selected.y }));
		next = null;
		for (const point of candidates) {
			point.spacing = Math.min(point.spacing, squaredDistance(point, selected, aspect));
			if (point.spacing && (!next || point.spacing > next.spacing)) next = point;
		}
	}
	return Object.freeze(anchors);
}

/** The places a stop can stand on an island, most widely spread first. */
export function islandAnchors(terrain: Terrain): readonly Spot[] {
	let anchors = anchorsByTerrain.get(terrain);
	if (!anchors) {
		anchors = makeAnchors(terrain);
		anchorsByTerrain.set(terrain, anchors);
	}
	return anchors;
}

function directTrail(terrain: Terrain, a: Spot, b: Spot): boolean {
	const samples = Math.ceil(Math.hypot(b.x - a.x, b.y - a.y) / 0.75);
	for (let index = 1; index < samples; index += 1) {
		const t = index / samples;
		if (!onGround(terrain, a.x + (b.x - a.x) * t, a.y + (b.y - a.y) * t, true)) return false;
	}
	return true;
}

function groundGraph(terrain: Terrain) {
	const known = groundGraphs.get(terrain);
	if (known) return known;
	const vertices = [terrain.polygon, ...terrain.obstacles].flatMap((outline) => outline.map(([x, y]) => ({ x, y })).filter(({ x, y }) => onGround(terrain, x, y, true)));
	const graph = vertices.map((point, index) => vertices.map((other, adjacent) => index !== adjacent && directTrail(terrain, point, other)));
	const result = { vertices, graph };
	groundGraphs.set(terrain, result);
	return result;
}

/** The trail from one stop to the next: straight where the ground allows, otherwise around what is in the way. */
export function groundTrail(terrain: Terrain, from: Spot, to: Spot): Spot[] {
	if (directTrail(terrain, from, to)) return [from, to];

	// A shortest path around terrace corners keeps routes over the artwork even
	// where a straight segment would cut across a roof, cliff or inlet.
	const { vertices, graph } = groundGraph(terrain);
	const points = [from, to, ...vertices];
	const remaining = new Set(points.keys());
	const distance = points.map((_, index) => (index === 0 ? 0 : Infinity));
	const previous: (number | undefined)[] = [];
	const aspect = terrain.width / terrain.height;
	while (remaining.size) {
		const index = [...remaining].reduce((best, candidate) => (distance[candidate] < distance[best] ? candidate : best));
		if (!Number.isFinite(distance[index]) || index === 1) break;
		remaining.delete(index);
		for (const adjacent of remaining) {
			const canWalk = index >= 2 && adjacent >= 2 ? graph[index - 2][adjacent - 2] : directTrail(terrain, points[index], points[adjacent]);
			if (!canWalk) continue;
			const length = distance[index] + Math.sqrt(squaredDistance(points[index], points[adjacent], aspect));
			if (length < distance[adjacent]) {
				distance[adjacent] = length;
				previous[adjacent] = index;
			}
		}
	}
	if (previous[1] === undefined) return [from, to];
	const trail = [to];
	for (let point: number | undefined = previous[1]; point !== undefined; point = previous[point]) trail.push(points[point]);
	return trail.reverse();
}

function walkOrder(anchors: readonly Spot[], aspect: number): Spot[] {
	const remaining = [...anchors];
	const ordered = remaining.splice(0, 1);
	while (remaining.length) {
		const prior = ordered[ordered.length - 1];
		const closest = remaining.reduce((best, point, index) => (squaredDistance(point, prior, aspect) < squaredDistance(remaining[best], prior, aspect) ? index : best), 0);
		ordered.push(remaining.splice(closest, 1)[0]);
	}

	// Reverse a detour when joining its ends creates a shorter trail.
	const distance = (a: Spot, b: Spot | undefined) => (b ? Math.sqrt(squaredDistance(a, b, aspect)) : 0);
	let shortened: boolean;
	do {
		shortened = false;
		for (let start = 1; start < ordered.length - 1; start += 1) {
			for (let end = start + 1; end < ordered.length; end += 1) {
				const before = ordered[start - 1];
				const after = ordered[end + 1];
				const old = distance(before, ordered[start]) + distance(ordered[end], after);
				const next = distance(before, ordered[end]) + distance(ordered[start], after);
				if (next < old - 0.01) {
					ordered.splice(start, end - start + 1, ...ordered.slice(start, end + 1).reverse());
					shortened = true;
				}
			}
		}
	} while (shortened);
	return ordered;
}

/**
 * The places for an island's stops, in the order the route visits them. The stops take the most widely
 * spread places the island has for that many, and visit them along a short walk.
 */
export function placeStops(terrain: Terrain, count: number): Spot[] {
	const anchors = islandAnchors(terrain).slice(0, count);
	if (anchors.length < count) throw new Error(`${terrain.asset} has room for ${anchors.length} stops, not ${count}`);
	return walkOrder(anchors, terrain.width / terrain.height);
}

/** The template's grid, in its own units: a cell for each island, and the island's width inside it. */
export const GRID = { cellWidth: 340, cellHeight: 285, islandWidth: 304 };

/**
 * How many islands go in a row. The template stops at four; a longer roadmap gets longer rows, so the
 * whole map keeps roughly the shape of a window instead of growing into a tall strip.
 */
export function rowLength(count: number): number {
	if (count <= 4) return Math.max(1, count);
	return Math.max(4, Math.round(Math.sqrt(count * 1.9)));
}

/**
 * Where each island's middle sits, for any number of islands: rows that run left to right, then right
 * to left, so that an island's neighbour is the next one on the route. Neighbours are nudged up and
 * down a little, as in the template, so the rows do not look ruled.
 */
export function atlasLayout(count: number, columns = rowLength(count)): { size: [number, number]; positions: [number, number][] } {
	const size: [number, number] = [columns * GRID.cellWidth + 124, Math.ceil(count / columns) * GRID.cellHeight + 188];
	const positions = Array.from({ length: count }, (_, index): [number, number] => {
		const row = Math.floor(index / columns);
		const column = row % 2 ? columns - 1 - (index % columns) : index % columns;
		return [232 + column * GRID.cellWidth + (row % 2 ? 19 : -19), 209 + row * GRID.cellHeight + (column % 2 ? -28 : 24)];
	});
	return { size, positions };
}

/** The smallest and largest island on a line map, against the template's island width. */
export const ISLAND_SCALE = { min: 0.7, max: 1.4 };

/**
 * How big each island is drawn, from its number of topics: the island with the fewest topics on the
 * roadmap is the smallest, the one with the most the largest. The square root keeps the middle sizes
 * apart, so one very full island does not make every other one look the same.
 */
export function islandScales(topicCounts: number[]): number[] {
	const fewest = Math.min(...topicCounts);
	const most = Math.max(...topicCounts);
	if (most === fewest) return topicCounts.map(() => 1);
	const span = Math.sqrt(most) - Math.sqrt(fewest);
	return topicCounts.map((count) => ISLAND_SCALE.min + ((Math.sqrt(count) - Math.sqrt(fewest)) / span) * (ISLAND_SCALE.max - ISLAND_SCALE.min));
}

/** A number in [0, 1) from a string, the same every time: a fixed "random" for each island. */
export function seeded(text: string): number {
	let hash = 2166136261;
	for (let i = 0; i < text.length; i++) hash = Math.imul(hash ^ text.charCodeAt(i), 16777619);
	return ((hash >>> 0) % 10007) / 10007;
}

/**
 * Islands in one line, left to right in study order, each its own size, rising and falling like a wave:
 * every other island is above the middle line and the rest below, each by its own fixed amount, so the
 * line looks loose and not ruled. Neighbours keep the template's gap between them.
 */
export function lineLayout(scales: number[], seeds: string[]): { size: [number, number]; positions: [number, number][] } {
	const islandHeight = (GRID.islandWidth * 2) / 3;
	const gap = GRID.cellWidth - GRID.islandWidth;
	const margin = 80;
	const amplitude = islandHeight * 0.42;
	const positions: [number, number][] = [];
	let right = margin;
	let top = Infinity;
	let bottom = -Infinity;
	scales.forEach((scale, index) => {
		const width = GRID.islandWidth * scale;
		const x = right + (index ? gap : 0) + width / 2;
		right = x + width / 2;
		const lift = (index % 2 ? 1 : -1) * amplitude * (0.35 + 0.65 * seeded(seeds[index]));
		positions.push([x, lift]);
		top = Math.min(top, lift - (islandHeight * scale) / 2);
		bottom = Math.max(bottom, lift + (islandHeight * scale) / 2);
	});
	// Move the line down so its highest island sits a margin below the top
	const shift = margin - top;
	return {
		size: [right + margin, bottom - top + 2 * margin],
		positions: positions.map(([x, y]) => [x, y + shift]),
	};
}
