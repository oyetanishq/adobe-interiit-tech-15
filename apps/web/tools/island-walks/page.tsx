/**
 * The marking page for island walks: a tool for whoever looks after the island map, not part of the app.
 * Open http://localhost:5173/tools/island-walks while `pnpm dev` runs. The production build leaves it out.
 *
 * On each of the map's pictures you draw the walk its stops should follow. The page shows where the map
 * would stand any number of stops on that walk, using the map's own code (components/journey-map/walks.ts),
 * so what you see here is what the map draws. Work is kept in this browser as you go. "Download" gives
 * walks.json, which replaces src/components/journey-map/walks.json; the map then uses the walks.
 */
import { useEffect, useMemo, useRef, useState, type CSSProperties, type PointerEvent as ReactPointerEvent } from "react";
import { MAX_ISLAND_STOPS } from "@/components/journey-map/placement";
import { TERRAINS, type Terrain } from "@/components/journey-map/terrain";
import { closestPair, layStops, STOP_GAP, walkHolds, WALKS, type Laid, type Walk } from "@/components/journey-map/walks";
import { ISLAND_WIDTH } from "@/components/journey-map/world";
import "./page.css";

type Walks = Record<string, Walk>;
/** A change that can be undone: the walk a picture had before it. */
type Step = { asset: string; walk: Walk };

const STORE = "island-walks:v1";
const pictures = Object.values(TERRAINS);
const aspectOf = (terrain: Terrain) => terrain.width / terrain.height;
const same = (a: Walk | undefined, b: Walk | undefined) => JSON.stringify(a ?? []) === JSON.stringify(b ?? []);
const title = (asset: string) => asset.charAt(0).toUpperCase() + asset.slice(1).replaceAll("-", " ");
const line = (points: { x: number; y: number }[]) => points.map(({ x, y }) => `${x},${y}`).join(" ");

/** The walks to start from: those in walks.json, with this browser's unsaved changes over them. */
function load(): Walks {
	try {
		return { ...WALKS, ...(JSON.parse(localStorage.getItem(STORE) ?? "{}") as Walks) };
	} catch {
		return { ...WALKS };
	}
}

/** walks.json as it is kept in the project: one picture to a line, in the pictures' order. */
function fileText(walks: Walks): string {
	const lines = pictures.filter(({ asset }) => (walks[asset]?.length ?? 0) >= 2).map(({ asset }) => `\t${JSON.stringify(asset)}: ${JSON.stringify(walks[asset])}`);
	return lines.length ? `{\n${lines.join(",\n")}\n}\n` : "{}\n";
}

function download(walks: Walks) {
	const url = URL.createObjectURL(new Blob([fileText(walks)], { type: "application/json" }));
	const link = document.createElement("a");
	link.href = url;
	link.download = "walks.json";
	link.click();
	URL.revokeObjectURL(url);
}

export function IslandWalks() {
	const [walks, setWalks] = useState(load);
	const [past, setPast] = useState<Step[]>([]);
	// Start on the first picture still to be marked
	const [asset, setAsset] = useState(() => {
		const start = load();
		return (pictures.find((picture) => (start[picture.asset]?.length ?? 0) < 2) ?? pictures[0]).asset;
	});
	const [picked, setPicked] = useState<number | null>(null);
	const [count, setCount] = useState(8);
	const [ground, setGround] = useState(false);

	const terrain = TERRAINS[asset];
	const walk = useMemo(() => walks[asset] ?? [], [walks, asset]);
	const index = pictures.indexOf(terrain);
	const changed = pictures.filter((picture) => !same(walks[picture.asset], WALKS[picture.asset]));
	const marked = pictures.filter((picture) => (walks[picture.asset]?.length ?? 0) >= 2).length;

	// Only what differs from walks.json is kept in the browser, so a newer walks.json is never hidden by old work
	useEffect(() => {
		const unsaved = Object.fromEntries(pictures.filter(({ asset: name }) => !same(walks[name], WALKS[name])).map(({ asset: name }) => [name, walks[name] ?? []]));
		localStorage.setItem(STORE, JSON.stringify(unsaved));
	}, [walks]);

	const draw = (update: (walk: Walk) => Walk) => setWalks((all) => ({ ...all, [asset]: update(all[asset] ?? []) }));
	const remember = (before: Walk) => {
		if (!same(before, walks[asset])) setPast((steps) => [...steps, { asset, walk: before }]);
	};
	const change = (next: Walk) => {
		if (same(next, walk)) return;
		setPast((steps) => [...steps, { asset, walk }]);
		setWalks((all) => ({ ...all, [asset]: next }));
		setPicked(null);
	};
	const undo = () => {
		const step = past[past.length - 1];
		if (!step) return;
		setPast(past.slice(0, -1));
		setWalks((all) => ({ ...all, [step.asset]: step.walk }));
		setAsset(step.asset);
		setPicked(null);
	};
	const remove = (point = picked ?? walk.length - 1) => change(walk.filter((_, i) => i !== point));
	const show = (step: number) => {
		setAsset(pictures[(index + step + pictures.length) % pictures.length].asset);
		setPicked(null);
	};

	useEffect(() => {
		const onKey = (event: KeyboardEvent) => {
			if (event.target instanceof HTMLInputElement) return;
			if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "z") undo();
			else if (event.key === "Delete" || event.key === "Backspace") remove();
			else if (event.key === "ArrowLeft") show(-1);
			else if (event.key === "ArrowRight") show(1);
			else return;
			event.preventDefault();
		};
		window.addEventListener("keydown", onKey);
		return () => window.removeEventListener("keydown", onKey);
	});

	const aspect = aspectOf(terrain);
	const laid = useMemo(() => layStops(terrain, count, walk), [terrain, count, walk]);
	const holds = useMemo(() => walkHolds(walk, aspect), [walk, aspect]);

	return (
		<div className="page">
			<header className="top">
				<div>
					<h1>Island walks</h1>
					<p>Draw the walk on each picture. The map stands an island's stops evenly along it, however many it has.</p>
				</div>
				<div className="top-save">
					<p>
						<b>
							{marked} of {pictures.length} marked
						</b>
						<br />
						{changed.length ? (
							<>
								<i className="dot" /> {changed.length} changed since walks.json
							</>
						) : (
							"Nothing changed since walks.json"
						)}
					</p>
					<button type="button" className="primary" onClick={() => download(walks)}>
						Download walks.json
					</button>
				</div>
			</header>

			<nav className="list" aria-label="Pictures">
				{pictures.map((picture) => {
					const points = walks[picture.asset] ?? [];
					const room = points.length >= 2 ? walkHolds(points, aspectOf(picture)) : 0;
					return (
						<button key={picture.asset} type="button" className={picture.asset === asset ? "is-current" : ""} aria-current={picture.asset === asset} onClick={() => (setAsset(picture.asset), setPicked(null))}>
							<img src={`/fork/journey/${picture.asset}.webp`} alt="" loading="lazy" />
							<span>
								<b>
									{title(picture.asset)}
									{!same(points, WALKS[picture.asset]) && <i title="Changed since walks.json" aria-label="changed since walks.json" />}
								</b>
								<small className={points.length < 2 ? "todo" : room < MAX_ISLAND_STOPS ? "short" : "ok"}>
									{points.length < 2 ? "Not marked" : room < MAX_ISLAND_STOPS ? `Holds up to ${room} stops` : "Marked"}
								</small>
							</span>
						</button>
					);
				})}
			</nav>

			<main className="work">
				<div className="bar">
					<h2>
						{title(asset)}
						<small>
							{index + 1} of {pictures.length} · {walk.length} {walk.length === 1 ? "point" : "points"}
						</small>
					</h2>
					<div className="buttons">
						<button type="button" onClick={() => show(-1)}>
							← Previous
						</button>
						<button type="button" onClick={() => show(1)}>
							Next →
						</button>
						<span className="rule" />
						<button type="button" disabled={!past.length} onClick={undo}>
							Undo
						</button>
						<button type="button" disabled={!walk.length} onClick={() => remove()}>
							{picked === null ? "Remove last point" : "Remove point"}
						</button>
						<button type="button" disabled={walk.length < 2} onClick={() => change([...walk].reverse())}>
							Reverse
						</button>
						<button type="button" disabled={!walk.length} onClick={() => change([])}>
							Clear
						</button>
						<button type="button" disabled={same(walk, WALKS[asset])} onClick={() => change(WALKS[asset] ?? [])}>
							Back to walks.json
						</button>
					</div>
				</div>

				<div className="bar">
					<label className="slider">
						Preview with
						<input type="range" min={1} max={MAX_ISLAND_STOPS} value={count} onChange={(event) => setCount(Number(event.target.value))} />
						<output>
							{count} {count === 1 ? "stop" : "stops"}
						</output>
					</label>
					<label className="check">
						<input type="checkbox" checked={ground} onChange={(event) => setGround(event.target.checked)} />
						Show the ground the map works from
					</label>
				</div>

				<Stage key={asset} terrain={terrain} walk={walk} laid={laid} picked={picked} ground={ground} onDraw={draw} onDone={remember} onPick={setPicked} onRemove={remove} />

				<Verdict walk={walk} laid={laid} count={count} holds={holds} aspect={aspect} />
				<p className="help">
					Click the picture to add a point to the end of the walk, starting where the first stop should stand. Drag a point to move it. Drag a small dot on the line to add a point between two. Right-click a point, or
					click it and press Delete, to remove it. Cmd/Ctrl+Z undoes; ← and → change picture.
				</p>
			</main>
		</div>
	);
}

/** What the map will do with this walk for the number of stops in the preview. */
function Verdict({ walk, laid, count, holds, aspect }: { walk: Walk; laid: Laid; count: number; holds: number; aspect: number }) {
	const stops = `${count} ${count === 1 ? "stop" : "stops"}`;
	if (walk.length < 2) {
		return (
			<p className="verdict">
				<b>{walk.length ? "A walk needs two points or more." : "No walk yet."}</b> The grey pins show where the map places {stops} on this picture today.
			</p>
		);
	}
	if (!laid.marked) {
		return (
			<p className="verdict is-short">
				<b>This walk holds up to {holds} stops.</b> With {count} they would stand closer than the map can zoom in to, so for that many the map uses its own places (the grey pins). Make the walk longer, or keep it
				from passing close to itself, to hold more.
			</p>
		);
	}
	// How wide the island must be on screen before its two closest stops are far enough apart to show
	const width = Math.round((STOP_GAP * 100) / closestPair(laid.stops, aspect));
	return (
		<p className="verdict is-used">
			<b>{holds < MAX_ISLAND_STOPS ? `This walk holds up to ${holds} stops.` : `This walk holds a full island of ${MAX_ISLAND_STOPS} stops.`}</b>{" "}
			{count === 1
				? "One stop stands in the middle of the walk."
				: width > ISLAND_WIDTH
					? `${stops} stand close together: the island opens only once it is ${width.toLocaleString()}px wide, wider than most windows.`
					: `${stops} stand well apart.`}
		</p>
	);
}

type StageProps = {
	terrain: Terrain;
	walk: Walk;
	laid: Laid;
	picked: number | null;
	ground: boolean;
	/** The walk is changing under the pointer */
	onDraw(update: (walk: Walk) => Walk): void;
	/** The pointer let go: `before` is the walk as it was when it went down */
	onDone(before: Walk): void;
	onPick(point: number | null): void;
	onRemove(point: number): void;
};

/** The picture, the walk drawn on it, and the stops the map would stand on it. */
function Stage({ terrain, walk, laid, picked, ground, onDraw, onDone, onPick, onRemove }: StageProps) {
	const stage = useRef<HTMLDivElement>(null);
	const drag = useRef<{ point: number; before: Walk } | null>(null);

	/** Where the pointer is, in percentages of the picture */
	const at = (event: ReactPointerEvent): [number, number] => {
		const box = stage.current!.getBoundingClientRect();
		const percent = (value: number) => Math.round(Math.min(100, Math.max(0, value)) * 10) / 10;
		return [percent(((event.clientX - box.left) / box.width) * 100), percent(((event.clientY - box.top) / box.height) * 100)];
	};
	/** Take hold of a point; `added` puts a new one there first */
	const hold = (event: ReactPointerEvent, point: number, added = false) => {
		if (event.button !== 0) return;
		event.preventDefault();
		event.stopPropagation();
		stage.current!.setPointerCapture(event.pointerId);
		drag.current = { point, before: walk };
		if (added) {
			const spot = at(event);
			onDraw((current) => [...current.slice(0, point), spot, ...current.slice(point)]);
		}
		onPick(point);
	};
	const move = (event: ReactPointerEvent) => {
		if (!drag.current) return;
		const { point } = drag.current;
		const spot = at(event);
		onDraw((current) => current.map((old, i) => (i === point ? spot : old)));
	};
	const letGo = () => {
		if (!drag.current) return;
		onDone(drag.current.before);
		drag.current = null;
	};

	const points = walk.map(([x, y]) => ({ x, y }));
	return (
		<div className="stage-fit" style={{ "--shape": terrain.width / terrain.height } as CSSProperties}>
			<div ref={stage} className="stage" onPointerDown={(event) => hold(event, walk.length, true)} onPointerMove={move} onPointerUp={letGo} onPointerCancel={letGo}>
				<img src={`/fork/journey/${terrain.asset}.webp`} alt="" draggable={false} />
				<svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden>
					{ground && (
						<>
							<polygon className="ground" points={terrain.polygon.join(" ")} />
							{terrain.obstacles.map((outline, i) => (
								<polygon key={i} className="ground-gap" points={outline.join(" ")} />
							))}
						</>
					)}
					{/* The trail the map draws when it is not following the walk */}
					{!laid.marked && laid.legs.map((leg, i) => <polyline key={i} className="trail" points={line(leg)} />)}
					{points.length > 1 && (
						<>
							<polyline className={`walk-edge${laid.marked ? "" : " is-unused"}`} points={line(points)} />
							<polyline className={`walk${laid.marked ? "" : " is-unused"}`} points={line(points)} />
						</>
					)}
				</svg>

				{laid.stops.map((stop, i) => (
					<span key={i} className={`stop${laid.marked ? "" : " is-automatic"}`} style={{ left: `${stop.x}%`, top: `${stop.y}%` }}>
						{i + 1}
					</span>
				))}

				{points.slice(1).map((to, i) => (
					<button
						key={`between${i}`}
						type="button"
						className="between"
						aria-label={`Add a point after point ${i + 1}`}
						style={{ left: `${(points[i].x + to.x) / 2}%`, top: `${(points[i].y + to.y) / 2}%` }}
						onPointerDown={(event) => hold(event, i + 1, true)}
					/>
				))}
				{points.map((point, i) => (
					<button
						key={i}
						type="button"
						className={`point${i === picked ? " is-picked" : ""}`}
						aria-label={`Point ${i + 1} of ${points.length}`}
						style={{ left: `${point.x}%`, top: `${point.y}%` }}
						onPointerDown={(event) => hold(event, i)}
						onContextMenu={(event) => {
							event.preventDefault();
							onRemove(i);
						}}
					>
						{i === 0 ? <i>Start</i> : i === points.length - 1 ? <i>End</i> : null}
					</button>
				))}
			</div>
		</div>
	);
}
