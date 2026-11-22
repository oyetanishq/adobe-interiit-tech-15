import { memo } from "react";
import { formatMinutes, wrap } from "./format";
import { UNIT, type MapLayout, type MapModule, type MapSkill, type MapTopic, type Pt, type RoutePaths } from "./layout";
import { Boat, CoastLines, Compass, LandName, Wave } from "./marks";

/**
 * Everything drawn on the map, in map units. It depends only on the layout and the selected
 * module, so zooming and panning never re-render it: which parts show at which zoom level is
 * decided by the lv-<level> classes (see map.css), and `fixed` groups hold their size on screen.
 */
export const MapLayers = memo(function MapLayers({ layout, selectedId }: { layout: MapLayout; selectedId: string | null }) {
	const { land, skills, topics, modules, routes, plan } = layout;
	const topicName = new Map(topics.map((topic) => [topic.id, topic.topic.name]));

	return (
		<>
			<Sea layout={layout} />

			{/* Land: the paper it is cut from, then one block per topic */}
			<path className="beach" d={land.path} strokeWidth={UNIT * 0.24 * layout.decor} />
			{skills.map((skill) => (
				<g key={skill.id} data-skill={skill.id}>
					{skill.topics.map((topic) => (
						<path key={topic.id} className={`block ${skill.skill.importance}`} data-topic={topic.id} d={topic.path} fillOpacity={shade(topic.id)} />
					))}
				</g>
			))}

			{/* Streets: plots inside a district, streets between districts, avenues between skills */}
			<g className="lv-modules">
				{modules.map((stop) => (
					<path key={stop.id} className="street" d={stop.plot} strokeWidth={UNIT * 0.012} opacity={0.6} />
				))}
			</g>
			<g className="lv-skills lv-topics lv-modules">
				{topics.map((topic) => (
					<path key={topic.id} className="street" d={topic.path} strokeWidth={UNIT * 0.045} />
				))}
			</g>
			<g className="lv-variant lv-skills lv-topics lv-modules">
				{skills.map((skill) => (
					<path key={skill.id} className="street" d={skill.path} strokeWidth={UNIT * 0.12} />
				))}
			</g>

			<g className="lv-topics lv-modules" fill="var(--color-map-shade)" stroke="var(--color-map-shade)" opacity={0.6}>
				{layout.trees.map((point, i) => (
					<g key={i} transform={at(point)}>
						<path d="M0,0v4.5" fill="none" strokeWidth={1.3} strokeLinecap="round" />
						<circle cy={-3} r={4.2} stroke="none" />
					</g>
				))}
			</g>

			{/* Skill names lettered across their regions, once the view is inside them */}
			<g className="lv-topics lv-modules">
				{skills.map((skill) => (
					<RegionName key={skill.id} skill={skill} />
				))}
			</g>

			{/* Routes, coarsest first */}
			<Route className="lv-goal lv-variant lv-skills" paths={routes.skills} />
			<Route className="lv-topics" paths={routes.topics} />
			<Route className="lv-modules" paths={routes.modules} />

			{/* The name of the land itself: the goal when fully zoomed out, then the variant */}
			<LandName className="lv-goal" text={plan.goal.name} at={land.at} width={land.bounds.x1 - land.bounds.x0} height={(land.bounds.y1 - land.bounds.y0) * 0.4} widthShare={0.78} lineLength={9} />
			<LandName
				className="lv-variant"
				text={plan.goal.variant.name}
				at={land.at}
				width={land.bounds.x1 - land.bounds.x0}
				height={(land.bounds.y1 - land.bounds.y0) * 0.2}
				widthShare={0.62}
				lineLength={16}
			/>

			{/* Stops */}
			<g className="lv-skills">
				{skills.map((skill) => (
					<SkillStop key={skill.id} skill={skill} />
				))}
			</g>
			<g className="lv-topics">
				{topics.map((topic) => (
					<TopicStop key={topic.id} topic={topic} />
				))}
			</g>
			<g className="lv-modules">
				{modules.map((stop) => (
					<ModuleStop key={stop.id} stop={stop} topic={topicName.get(stop.topicId) ?? ""} selected={stop.id === selectedId} />
				))}
			</g>

			<Pins layout={layout} />
		</>
	);
});

/** A small, repeatable variation in tone so neighbouring districts read as separate blocks. */
function shade(id: string) {
	let h = 0;
	for (let i = 0; i < id.length; i++) h = (h * 31 + id.charCodeAt(i)) >>> 0;
	return 1 - (h % 5) * 0.045;
}

const at = ([x, y]: Pt) => `translate(${x} ${y})`;

function Lines({ lines, y, size, className, fill, weight }: { lines: string[]; y: number; size: number; className?: string; fill: string; weight?: number }) {
	return (
		<text y={y} fontSize={size} fontWeight={weight} className={className} fill={fill} textAnchor="middle">
			{lines.map((text, i) => (
				<tspan key={i} x={0} dy={i === 0 ? 0 : size * 1.2}>
					{text}
				</tspan>
			))}
		</text>
	);
}

function Sea({ layout }: { layout: MapLayout }) {
	const { land, waves, boats, compass, decor } = layout;
	return (
		<g>
			<CoastLines path={land.path} decor={decor} />
			{waves.map((point, i) => (
				<Wave key={i} at={point} scale={decor} />
			))}
			{boats.map((point, i) => (
				<Boat key={i} at={point} scale={decor} />
			))}
			<Compass at={[compass[0] + (land.at[0] - compass[0]) * 0.07, compass[1] + (land.at[1] - compass[1]) * 0.1]} size={UNIT * 0.5 * decor} />
		</g>
	);
}

function Route({ paths, className }: { paths: RoutePaths; className: string }) {
	return (
		<g className={className}>
			{paths.upcoming && <path className="route upcoming" d={paths.upcoming} />}
			{paths.done && <path className="route done" d={paths.done} />}
		</g>
	);
}

/** A skill's name written large and faint across its region, like a district name on a city map. */
function RegionName({ skill }: { skill: MapSkill }) {
	const lines = wrap(skill.skill.name, 14, 3);
	const longest = Math.max(...lines.map((text) => text.length));
	const size = Math.min((skill.span * 0.82) / (longest * 0.5), (skill.span * 0.52) / (lines.length * 1.05));
	return (
		<text className="region-name" transform={at(skill.at)} fontSize={size} fontWeight={900}>
			{lines.map((text, i) => (
				<tspan key={i} x={0} y={(i - (lines.length - 1) / 2) * size * 1.05 + size * 0.36}>
					{text}
				</tspan>
			))}
		</text>
	);
}

function SkillStop({ skill }: { skill: MapSkill }) {
	const lines = wrap(skill.skill.name, 18, 3);
	return (
		<g transform={at(skill.at)}>
			<g className={`fixed stop ${skill.status}`}>
				<circle className="dot" r={18} />
				<text className="num display" y={7.5} fontSize={22}>
					{skill.index}
				</text>
				<Lines lines={lines} y={44} size={21} className="display halo" fill="var(--color-map-ink)" />
				<text className="halo" y={44 + (lines.length - 1) * 25.2 + 19} fontSize={11} textAnchor="middle" fill="var(--color-map-ink)">
					{skill.skill.importance} · {skill.done}/{skill.total} done
				</text>
			</g>
		</g>
	);
}

function TopicStop({ topic }: { topic: MapTopic }) {
	const lines = wrap(topic.topic.name, 18, 3);
	return (
		<g transform={at(topic.at)}>
			<g className={`fixed stop ${topic.status}`}>
				<circle className="dot" r={7} />
				<Lines lines={lines} y={25} size={12} weight={700} className="halo" fill="var(--color-map-ink)" />
				<text className="halo" y={25 + (lines.length - 1) * 14.4 + 15} fontSize={10.5} textAnchor="middle" fill="var(--color-map-ink)">
					{topic.done}/{topic.total} done
				</text>
			</g>
		</g>
	);
}

function ModuleStop({ stop, topic, selected }: { stop: MapModule; topic: string; selected: boolean }) {
	const { module } = stop;
	const lines = wrap(module.title, 22, 3);
	const shared = module.also_topics?.length ?? 0;
	const overline = topic.length > 28 ? topic.slice(0, 27).trimEnd() + "…" : topic;
	return (
		<g transform={at(stop.at)}>
			<g
				className={`fixed stop module ${module.status}${selected ? " selected" : ""}`}
				data-module={stop.id}
				role="button"
				tabIndex={0}
				aria-label={`Stop ${module.order}: ${module.title}, ${module.status === "current" ? "in progress" : module.status}`}
			>
				{module.status === "current" && <circle className="pulse" r={16} />}
				<circle className="ring" r={21} />
				<circle className="dot" r={15.5} />
				<text className="num" y={4.5} fontSize={12.5}>
					{module.order}
				</text>
				{shared > 0 && (
					<g transform="translate(14 -14)">
						<circle r={8.5} fill="var(--color-map-ink)" stroke="var(--color-map-paper)" strokeWidth={1.5} />
						<text y={3.2} fontSize={9} fontWeight={700} textAnchor="middle" fill="var(--color-map-paper)">
							+{shared}
						</text>
					</g>
				)}
				{module.status === "current" && (
					<text className="display halo" y={-27} fontSize={16} textAnchor="middle" fill="var(--color-map-here)">
						YOU ARE HERE
					</text>
				)}
				<text className="halo" y={36} fontSize={9} letterSpacing="0.06em" textAnchor="middle" fill="var(--color-map-route)">
					{overline.toUpperCase()}
				</text>
				<Lines lines={lines} y={51} size={12} weight={700} className="halo" fill="var(--color-map-ink)" />
				<text className="halo" y={51 + (lines.length - 1) * 14.4 + 15} fontSize={10.5} textAnchor="middle" fill="var(--color-map-ink)">
					{formatMinutes(module.minutes)} · level {module.level}
				</text>
			</g>
		</g>
	);
}

/** Start, finish and you-are-here: the same three places at every zoom level. */
function Pins({ layout }: { layout: MapLayout }) {
	const beforeModules = "lv-goal lv-variant lv-skills lv-topics";
	// The flags are lettered where nothing else is labelled at that spot: over the whole land, and
	// at module level, where they point at stop 1 and the last stop
	const flagged = "lv-goal lv-variant lv-modules";
	return (
		<g>
			<g transform={at(layout.start)}>
				<g className="fixed">
					<circle className={beforeModules} r={4.5} fill="var(--color-map-route)" />
					<g className={flagged}>
						<path d="M-27,-44C-12,-47 -6,-37 -9,-23M-9,-23l-6,-4M-9,-23l4.5,-6.5" fill="none" stroke="var(--color-map-route)" strokeWidth={2} strokeLinecap="round" />
						<text className="display halo" x={-31} y={-38} fontSize={18} textAnchor="end" fill="var(--color-map-route)">
							START HERE
						</text>
					</g>
				</g>
			</g>
			<g transform={at(layout.finish)}>
				<g className="fixed">
					<circle className={beforeModules} r={4.5} fill="var(--color-map-route)" />
					<g className={flagged}>
						<path d="M27,-44C12,-47 6,-37 9,-23M9,-23l6,-4M9,-23l-4.5,-6.5" fill="none" stroke="var(--color-map-route)" strokeWidth={2} strokeLinecap="round" />
						<text className="display halo" x={31} y={-38} fontSize={18} textAnchor="start" fill="var(--color-map-route)">
							FINISH
						</text>
					</g>
				</g>
			</g>
			{layout.current && (
				<g className={beforeModules} transform={at(layout.current.at)}>
					<g className="fixed">
						<circle className="pulse" r={10} />
						<circle r={7} fill="var(--color-map-here)" stroke="var(--color-map-paper)" strokeWidth={2.5} />
						<text className="display halo" y={-15} fontSize={15} textAnchor="middle" fill="var(--color-map-here)">
							YOU ARE HERE
						</text>
					</g>
				</g>
			)}
		</g>
	);
}
