import { memo, type CSSProperties } from "react";
import { formatMinutes } from "./plan";
import { Icon } from "./icons";
import { detailOf, type Island, type Stop, type World } from "./world";

type Props = {
	world: World;
	/** Ids of the islands that are open: their stops and trails are drawn */
	open: string[];
	/** The topic whose details are open, or whose module's are */
	selectedStop: string | null;
	/** The island the header card is naming, which then needs no tag of its own */
	headed: string | null;
	/** The picture of the buddy who stands by the topic being studied */
	buddy: string;
	onIsland(island: Island): void;
	onStop(stop: Stop): void;
};

const sentence = (word: string) => word.charAt(0) + word.slice(1).toLowerCase();
const trail = (points: { x: number; y: number }[]) => points.map(({ x, y }, i) => `${i ? "L" : "M"}${x},${y}`).join(" ");

/**
 * Everything drawn on the map, in map units: islands, sea routes, and on an open island one stop for each
 * of its topics. Modules are not drawn; they are in the details panel. It depends on the roadmap, on which
 * islands are open and on the open topic, so moving and zooming never re-render it: the camera moves the
 * element all this sits in.
 * Sizes that must hold on screen (labels, pins, line widths) are scaled back by --inv in styles/journey.css.
 */
export const Scene = memo(function Scene({ world, open, selectedStop, headed, buddy, onIsland, onStop }: Props) {
	const opened = world.islands.filter((island) => open.includes(island.id));
	const here = world.current;
	// The buddy stands by the topic being studied, or on the left of its island, clear of the label, while that is closed
	const hereStop = here && opened.includes(here.island) ? detailOf(here.island).stops.find((stop) => stop.id === here.topic.id) : undefined;
	const guide = hereStop ? { x: hereStop.x, y: hereStop.y } : here ? { x: here.island.x - here.island.width * 0.18, y: here.island.box.y0 + here.island.height * 0.6 } : null;

	return (
		<>
			<svg className="journey-map-lines" viewBox={`0 0 ${world.width} ${world.height}`} aria-hidden>
				{world.routes.map((route, i) => (
					<path key={`wake${i}`} className="atlas-wake" d={route.d} />
				))}
				{world.routes.map((route, i) => (
					<path key={i} className={`atlas-passage${route.done ? " passage-done" : ""}`} d={route.d} />
				))}
			</svg>

			{world.islands.map((island) => (
				<IslandPicture key={island.id} island={island} open={opened.includes(island)} tagged={island.id !== headed} onIsland={onIsland} />
			))}

			<svg className="journey-map-lines" viewBox={`0 0 ${world.width} ${world.height}`} aria-hidden>
				{opened.map((island) => (
					<g key={island.id}>
						{detailOf(island).legs.map((leg, i) => (
							<g key={i} className={`journey-trail-leg${leg.current ? " trail-current" : leg.walked ? " trail-stitched" : ""}`}>
								<path className="trail-bed" d={trail(leg.points)} />
								<path className="trail-stitch" d={trail(leg.points)} />
							</g>
						))}
					</g>
				))}
			</svg>

			{opened.map((island) => detailOf(island).stops.map((stop) => <Pin key={stop.id} stop={stop} selected={stop.id === selectedStop} onStop={onStop} />))}

			{guide && <img className="journey-map-guide" src={buddy} alt="" draggable={false} style={{ left: guide.x, top: guide.y }} />}
		</>
	);
});

const IslandPicture = memo(function IslandPicture({ island, open, tagged, onIsland }: { island: Island; open: boolean; tagged: boolean; onIsland(island: Island): void }) {
	const { box, terrain } = island;
	const progress = `${island.done} of ${island.total} done`;
	return (
		<div className={`journey-isle map-${island.status}${open ? " is-open" : ""}`} data-island={island.id} style={{ left: box.x0, top: box.y0, width: island.width, height: island.height }}>
			<button type="button" className="journey-isle-button" aria-label={`${island.name}, ${progress}`} onClick={() => onIsland(island)}>
				<img className="journey-isle-art" src={`/fork/journey/${terrain.asset}.webp`} alt="" width={terrain.width} height={terrain.height} draggable={false} decoding="async" />
				{!open && (
					<span className="journey-island-label">
						<span className="journey-island-mark">{island.status === "done" ? <Icon name="check" /> : island.status === "current" ? <Icon name="trail" /> : island.index + 1}</span>
						<span>
							<b>{island.name}</b>
							<small>
								{island.status === "current" ? "You are here · " : ""}
								{progress} · {sentence(island.skill.importance)}
							</small>
						</span>
					</span>
				)}
			</button>
			{open && tagged && (
				<span className="journey-isle-tag">
					{island.name} · {progress}
				</span>
			)}
		</div>
	);
});

const Pin = memo(function Pin({ stop, selected, onStop }: { stop: Stop; selected: boolean; onStop(stop: Stop): void }) {
	const { island } = stop;
	// The large pin is the topic being studied; a topic is ticked once every module in it is done
	const state = stop.here ? "current" : stop.status === "done" ? "done" : "upcoming";
	const progress = `${stop.done} of ${stop.total} ${stop.total === 1 ? "module" : "modules"}`;
	// A topic the student's answers already show: on the map, never scheduled
	const known = stop.modules.every((module) => module.kind === "known");
	// Where the stop unfolds from when its island opens: the island's middle
	const back = { "--dx": `${island.x - stop.x}px`, "--dy": `${island.y - stop.y}px` } as CSSProperties;
	return (
		<button
			type="button"
			className={`journey-step-pin map-${state}${selected ? " is-selected" : ""}`}
			data-stop={stop.id}
			aria-current={stop.here ? "step" : undefined}
			aria-label={`Topic ${stop.number}: ${stop.topic.name}, ${known ? "proved by your answers" : `${progress} done`}`}
			style={{ left: stop.x, top: stop.y, ...back }}
			onClick={() => onStop(stop)}
		>
			<span className="journey-pin-icon">
				{state === "done" ? <Icon name="check" /> : stop.number}
				{stop.modules.every((module) => module.kind === "test") && (
					<span className="journey-pin-flag">
						<Icon name="flag" />
					</span>
				)}
			</span>
			<span className="journey-pin-label">
				<small>{known ? "✓ Proved" : `${progress} · ${formatMinutes(stop.minutes)}`}</small>
				<b>{stop.topic.name}</b>
			</span>
		</button>
	);
});
