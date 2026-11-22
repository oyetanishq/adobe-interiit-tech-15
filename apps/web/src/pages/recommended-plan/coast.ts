/**
 * The coastline: the part of the map's geometry that needs only a seed and a size. The plan map
 * builds its land from it, and the login page draws its tour of islands with it without loading
 * the rest of the layout code.
 */
import { polygonArea, polygonHull } from "d3-polygon";

export type Pt = [number, number];
export type Bounds = { x0: number; y0: number; x1: number; y1: number };

/** Map units of room each module gets, on a side. Every other size on the map is relative to this. */
export const UNIT = 100;

export const lerp = (a: Pt, b: Pt, t: number): Pt => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];

/** Seeded random numbers in [0, 1), so the map does not change between page loads. */
export function mulberry32(seed: number) {
	let a = seed >>> 0;
	return () => {
		a = (a + 0x6d2b79f5) | 0;
		let t = Math.imul(a ^ (a >>> 15), 1 | a);
		t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
		return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
	};
}

/** A number from a string id, used as a seed: a region's inner layout depends only on itself. */
export function hash(text: string) {
	let h = 2166136261;
	for (let i = 0; i < text.length; i++) h = Math.imul(h ^ text.charCodeAt(i), 16777619);
	return h >>> 0;
}

export function boundsOf(points: Pt[]): Bounds {
	let x0 = Infinity,
		y0 = Infinity,
		x1 = -Infinity,
		y1 = -Infinity;
	for (const [x, y] of points) {
		if (x < x0) x0 = x;
		if (y < y0) y0 = y;
		if (x > x1) x1 = x;
		if (y > y1) y1 = y;
	}
	return { x0, y0, x1, y1 };
}

export const round = (value: number) => Math.round(value * 10) / 10;
export const toPath = (points: Pt[]) => "M" + points.map(([x, y]) => `${round(x)},${round(y)}`).join("L") + "Z";

/** Adds points along each edge, so a straight edge can bend when the map is warped. */
export function densify(polygon: Pt[], step: number): Pt[] {
	const out: Pt[] = [];
	polygon.forEach((a, i) => {
		const b = polygon[(i + 1) % polygon.length];
		const pieces = Math.max(1, Math.ceil(Math.hypot(b[0] - a[0], b[1] - a[1]) / step));
		for (let k = 0; k < pieces; k++) out.push(lerp(a, b, k / pieces));
	});
	return out;
}

// The Voronoi library wants its clip polygon wound the way its own default square is
const WINDING = Math.sign(
	polygonArea([
		[0, 0],
		[0, 1],
		[1, 1],
		[1, 0],
	]),
);
export const wound = (polygon: Pt[]): Pt[] => (Math.sign(polygonArea(polygon)) === WINDING ? polygon : [...polygon].reverse());

/**
 * The same gentle distortion applied to every point of the map. Layout is done on straight-edged
 * convex cells; this bends them afterwards so borders and coastline look drawn by hand. Because
 * it depends only on position, neighbours that share an edge still share it after warping.
 */
export function makeWarp(seed: number) {
	const random = mulberry32(seed);
	const waves = [
		{ amplitude: 0.26 * UNIT, length: 5.4 * UNIT },
		{ amplitude: 0.12 * UNIT, length: 2.1 * UNIT },
		{ amplitude: 0.018 * UNIT, length: 0.45 * UNIT },
	].flatMap(({ amplitude, length }) =>
		// one wave pushes along x, one along y, each travelling in its own direction
		[0, 1].map((axis) => {
			const angle = random() * Math.PI * 2;
			const frequency = (Math.PI * 2) / length;
			return { axis, amplitude, kx: Math.cos(angle) * frequency, ky: Math.sin(angle) * frequency, phase: random() * Math.PI * 2 };
		}),
	);
	return ([x, y]: Pt): Pt => {
		const out: Pt = [x, y];
		for (const wave of waves) out[wave.axis] += wave.amplitude * Math.sin(x * wave.kx + y * wave.ky + wave.phase);
		return out;
	};
}

/** The landmass before warping: a convex blob of the given area, centred on the origin. */
export function landPolygon(area: number, random: () => number): Pt[] {
	const aspect = 1.5;
	const phases = [random(), random(), random()].map((value) => value * Math.PI * 2);
	const points: Pt[] = [];
	const count = 40;
	for (let i = 0; i < count; i++) {
		const angle = (i / count) * Math.PI * 2;
		const radius = 1 + 0.07 * Math.sin(2 * angle + phases[0]) + 0.05 * Math.sin(3 * angle + phases[1]) + 0.03 * Math.sin(5 * angle + phases[2]);
		points.push([aspect * radius * Math.cos(angle), radius * Math.sin(angle)]);
	}
	const hull = polygonHull(points) ?? points;
	const scale = Math.sqrt(area / Math.abs(polygonArea(hull)));
	return wound(hull.map(([x, y]): Pt => [x * scale, y * scale]));
}
