import { memo, useEffect, useMemo, useRef, useState } from "react";
import { polygonCentroid, polygonContains } from "d3-polygon";
import { ChevronRight, Map as MapIcon } from "lucide-react";
import { boundsOf, densify, hash, landPolygon, lerp, makeWarp, mulberry32, toPath, UNIT, type Pt } from "@/pages/recommended-plan/coast";
import { Boat, CoastLines, Compass, LandName, Wave } from "@/pages/recommended-plan/marks";
import "@/pages/recommended-plan/map.css";

/**
 * The goal variants the tour calls at, in order. Ids and names are the ones in the KB taxonomy
 * (apps/kb/taxonomy/goals.json). An island's shape comes from its id, so it never changes.
 */
const STOPS = [
	{ id: "sde_entry_level", goal: "SDE", name: "Entry-level SDE" },
	{ id: "sde_backend", goal: "SDE", name: "Backend Engineer" },
	{ id: "chemical_core_process_engineer", goal: "Chemical Core", name: "Process Engineer" },
	{ id: "ai_ml_ml_engineer", goal: "AI/ML", name: "ML Engineer" },
	{ id: "sde_data_engineer", goal: "SDE", name: "Data Engineer" },
	{ id: "chemical_core_gate", goal: "Chemical Core", name: "GATE Chemical Engineering (CH)" },
];

/** Every island is the land a plan of this many modules would get. */
const AREA = 30 * UNIT * UNIT;
/**
 * Size of the coast lines, waves, boats and compass. The plan map draws them at 1 on a whole
 * screen; this view is a fraction of that, so they are drawn larger to read the same.
 */
const DECOR = 1.6;
/** Open water kept around an island while the view rests on it */
const MARGIN = UNIT * 1.1;
/** Distance between neighbouring islands, in view widths: far enough that a resting view shows only one */
const HOP = 1.6;
const HOLD_MS = 4500;
const SAIL_MS = 1600;
/** How far the view pulls back in the middle of a crossing */
const LIFT = 0.14;
/** Typical distance between wave marks */
const WAVE_SPACING = UNIT * 2.3;

// ---------------------------------------------------------------------------------------------
// The sea behind the card: one tile of scattered wave marks, repeated to fill any window

const TILE = { width: UNIT * 15, height: UNIT * 13 };
const TILE_WAVES = scatterWaves();

function scatterWaves(): Pt[] {
	const random = mulberry32(11);
	const edge = 14; // half a wave mark and its stroke: no mark is cut by the edge of the tile
	const apart = UNIT * 0.9;
	// Distance as the repeated tile sees it, so marks do not crowd across a seam either
	const gap = (a: number, b: number, size: number) => Math.min(Math.abs(a - b), size - Math.abs(a - b));
	const points: Pt[] = [];
	for (let i = 0; i < 2000 && points.length < 90; i++) {
		const point: Pt = [edge + random() * (TILE.width - 2 * edge), edge + random() * (TILE.height - 2 * edge)];
		if (points.every((other) => Math.hypot(gap(other[0], point[0], TILE.width), gap(other[1], point[1], TILE.height)) > apart)) points.push(point);
	}
	return points;
}

function WavePattern({ id, scale = 1 }: { id: string; scale?: number }) {
	return (
		<pattern id={id} width={TILE.width} height={TILE.height} patternUnits="userSpaceOnUse" patternTransform={`scale(${scale})`}>
			{TILE_WAVES.map((point, i) => (
				<Wave key={i} at={point} scale={1} />
			))}
		</pattern>
	);
}

/** The sea behind the login card: the map's wave marks, a compass and two boats, standing still. */
export function OpenSea() {
	return (
		<svg aria-hidden className="plan-map still absolute inset-0">
			<defs>
				<WavePattern id="open-sea-waves" scale={0.7} />
			</defs>
			<rect width="100%" height="100%" fill="url(#open-sea-waves)" />
			{/* A nested svg places its mark by a share of the window. Each mark gets calm water under it. */}
			<svg x="8%" y="26%" overflow="visible">
				<circle cy={-12} r={40} fill="var(--color-map-sea)" />
				<Boat at={[0, 0]} scale={1.5} />
			</svg>
			<svg x="90%" y="74%" overflow="visible">
				<circle cy={-10} r={32} fill="var(--color-map-sea)" />
				<Boat at={[0, 0]} scale={1.2} />
			</svg>
			<svg x="91%" y="17%" overflow="visible">
				<circle cy={-6} r={52} fill="var(--color-map-sea)" />
				<Compass at={[0, 0]} size={34} />
			</svg>
		</svg>
	);
}

// ---------------------------------------------------------------------------------------------
// The islands

type Island = {
	id: string;
	name: string;
	path: string;
	/** Where its name is lettered, and how much land there is to letter across */
	at: Pt;
	width: number;
	height: number;
	compass: Pt;
	boat: Pt;
};

type Tour = {
	/** The view that rests on one island */
	frame: { width: number; height: number };
	/** Where the view rests for each stop */
	ports: Pt[];
	islands: Island[];
	/** A boat met halfway on each crossing */
	boats: Pt[];
	/** Wave marks over all the water the view passes, clear of every coast, compass and boat */
	waves: Pt[];
};

const distance = (a: Pt, b: Pt) => Math.hypot(a[0] - b[0], a[1] - b[1]);

/** Of some points off a coast, the one with the most open water around it. */
function clearest(points: Pt[], coast: Pt[]): Pt {
	const room = (point: Pt) => Math.min(...coast.map((other) => distance(other, point)));
	return points.reduce((best, point) => (room(point) > room(best) ? point : best));
}

function chartTour(): Tour {
	// Each island is first drawn around the origin, by the plan map's recipe for its land
	// (see buildLayout): a blob, bent by that variant's own wobble
	const drawn = STOPS.map((stop) => {
		const seed = hash(stop.id);
		const blob = landPolygon(AREA, mulberry32(seed));
		const warp = makeWarp(seed + 2);
		const coast = densify(blob, UNIT * 0.09).map(warp);
		return { stop, coast, bounds: boundsOf(coast), at: warp(polygonCentroid(blob)) };
	});
	const frame = {
		width: Math.max(...drawn.map(({ bounds }) => bounds.x1 - bounds.x0)) + 2 * MARGIN,
		height: Math.max(...drawn.map(({ bounds }) => bounds.y1 - bounds.y0)) + 2 * MARGIN,
	};

	// The islands sit on a ring, so the crossing from the last back to the first is like any other.
	// The first island is at the origin, where the view starts.
	const turn = (Math.PI * 2) / drawn.length;
	const radius = (HOP * frame.width) / (2 * Math.sin(turn / 2));
	const first = -Math.PI / 2 - turn / 2; // puts the first crossing due east
	const ports = drawn.map((_island, i): Pt => [radius * (Math.cos(first + i * turn) - Math.cos(first)), radius * (Math.sin(first + i * turn) - Math.sin(first))]);

	// Carry each island to its port, the middle of its bounding box on the spot the view rests at
	const lands = drawn.map(({ stop, coast, bounds, at }, i) => {
		const dx = ports[i][0] - (bounds.x0 + bounds.x1) / 2;
		const dy = ports[i][1] - (bounds.y0 + bounds.y1) / 2;
		const moved = coast.map(([x, y]): Pt => [x + dx, y + dy]);
		return { stop, coast: moved, bounds: boundsOf(moved), at: [at[0] + dx, at[1] + dy] as Pt };
	});

	const islands = lands.map(({ stop, coast, bounds, at }): Island => {
		// As on the plan map, the compass goes in a right-hand corner of the land's bounding box,
		// pulled a little toward the land. The boat takes a left-hand corner.
		const compass = clearest(
			[
				[bounds.x1, bounds.y0],
				[bounds.x1, bounds.y1],
			],
			coast,
		);
		const boat = clearest(
			[
				[bounds.x0, bounds.y0],
				[bounds.x0, bounds.y1],
			],
			coast,
		);
		return {
			id: stop.id,
			name: stop.name,
			path: toPath(coast),
			at,
			width: bounds.x1 - bounds.x0,
			height: bounds.y1 - bounds.y0,
			compass: [compass[0] + (at[0] - compass[0]) * 0.07, compass[1] + (at[1] - compass[1]) * 0.1],
			boat: lerp(boat, at, 0.05),
		};
	});

	const boats = ports.map((port, i): Pt => {
		const next = ports[(i + 1) % ports.length];
		const [x, y] = lerp(port, next, 0.5);
		// A little to one side of the course, alternating, so the view passes it instead of running it down
		const side = (i % 2 === 0 ? 1 : -1) * frame.height * 0.2;
		const length = distance(port, next);
		return [x - ((next[1] - port[1]) / length) * side, y + ((next[0] - port[0]) / length) * side];
	});

	// Wave marks, scattered as on the plan map: anywhere the view can reach, except close to a coast
	// (the coast pushed outward clears its contour lines), a compass or a boat
	const shores = lands.map(({ coast }, i) => coast.map((point) => lerp(ports[i], point, 1.4)));
	const marks = [...islands.map((island) => ({ at: island.compass, room: UNIT * 0.85 * DECOR })), ...[...islands.map((island) => island.boat), ...boats].map((at) => ({ at, room: UNIT * 0.55 * DECOR }))];
	const reach = frame.width * 1.25;
	const sea = boundsOf(ports);
	const width = sea.x1 - sea.x0 + 2 * reach;
	const height = sea.y1 - sea.y0 + 2 * reach;
	const wanted = (width * height) / WAVE_SPACING ** 2;
	const random = mulberry32(7);
	const waves: Pt[] = [];
	for (let i = 0; i < wanted * 4 && waves.length < wanted; i++) {
		const point: Pt = [sea.x0 - reach + random() * width, sea.y0 - reach + random() * height];
		if (shores.some((shore) => polygonContains(shore, point))) continue;
		if (marks.some((mark) => distance(mark.at, point) < mark.room)) continue;
		if (waves.some((other) => distance(other, point) < WAVE_SPACING * 0.55)) continue;
		waves.push(point);
	}

	return { frame, ports, islands, boats, waves };
}

/** Everything in the sea. It never changes, so sailing never re-renders it. */
const Sea = memo(function Sea({ tour }: { tour: Tour }) {
	return (
		<>
			{tour.waves.map((point, i) => (
				<Wave key={i} at={point} scale={DECOR} />
			))}
			{tour.boats.map((point, i) => (
				<Boat key={i} at={point} scale={DECOR} />
			))}

			{tour.islands.map((island) => (
				<g key={island.id}>
					<CoastLines path={island.path} decor={DECOR} />
					<path className="beach" d={island.path} strokeWidth={UNIT * 0.24 * DECOR} />
					<path d={island.path} fill="var(--color-map-land)" />
					<LandName text={island.name} at={island.at} width={island.width} height={island.height * 0.5} widthShare={0.78} lineLength={13} maxLines={3} />
					<Compass at={island.compass} size={UNIT * 0.5 * DECOR} />
					<Boat at={island.boat} scale={DECOR} />
				</g>
			))}
		</>
	);
});

const ease = (t: number) => (t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2);

/**
 * A slow tour of goal variants, each drawn as the plan map would draw its land from far out: one
 * island with its name across it. The view rests on an island, then sails to the next. It is
 * decoration: it cannot be moved by hand and is hidden from screen readers.
 */
export function IslandTour() {
	const tour = useMemo(() => chartTour(), []);
	const view = useRef<SVGGElement>(null);
	const [port, setPort] = useState(0);

	useEffect(() => {
		const group = view.current;
		if (!group || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

		let frame = 0;
		let last = performance.now();
		let clock = 0; // time spent at the current island, then leaving it
		let here = 0;
		let named = 0; // the island the label names
		const tick = (now: number) => {
			// A tab left in the background comes back with one long gap: count it as a single frame
			clock += Math.min(now - last, 50);
			last = now;
			if (clock > HOLD_MS) {
				const next = (here + 1) % tour.ports.length;
				const t = ease(Math.min((clock - HOLD_MS) / SAIL_MS, 1));
				const [x, y] = lerp(tour.ports[here], tour.ports[next], t);
				// Straight to the DOM, as the plan map does: no React render while the view moves
				group.setAttribute("transform", `scale(${1 - LIFT * Math.sin(Math.PI * t)}) translate(${-x} ${-y})`);
				// The label changes halfway across, when the next island becomes the nearer one
				if (t >= 0.5 && named !== next) {
					named = next;
					setPort(next);
				}
				if (t === 1) {
					here = next;
					clock = 0;
				}
			}
			frame = requestAnimationFrame(tick);
		};
		frame = requestAnimationFrame(tick);
		return () => {
			cancelAnimationFrame(frame);
			group.removeAttribute("transform");
		};
	}, [tour]);

	const { width, height } = tour.frame;
	const stop = STOPS[port];
	return (
		<div aria-hidden className="relative size-full">
			<svg className="plan-map still" viewBox={`${-width / 2} ${-height / 2} ${width} ${height}`} preserveAspectRatio="xMidYMid meet">
				<g ref={view}>
					<Sea tour={tour} />
				</g>
			</svg>

			{/*
			  Which island this is, as the plan map's breadcrumb would put it. Beside the form it sits in the
			  corner of the map. Above the form the map is a short strip, so it hangs from the frame's lower
			  edge and gives only the goal: the variant is already lettered on the island.
			*/}
			<p className="absolute -bottom-4 left-3 flex max-w-[calc(100%-1.5rem)] flex-wrap md:bottom-3 items-center gap-x-1 gap-y-0.5 border-2 border-map-ink bg-map-paper px-2.5 py-1.5 font-map-mono text-xs text-map-ink shadow-[3px_3px_0_var(--color-map-ink)]">
				<MapIcon size={15} className="mr-1 text-map-route" />
				{stop.goal}
				<ChevronRight size={12} className="text-map-muted max-md:hidden" />
				<span className="max-md:hidden">{stop.name}</span>
			</p>
		</div>
	);
}
