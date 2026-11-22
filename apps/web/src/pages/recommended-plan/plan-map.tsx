import { useEffect, useImperativeHandle, useRef, type KeyboardEvent, type MouseEvent, type Ref } from "react";
import { select } from "d3-selection";
import "d3-transition";
import { zoom, zoomIdentity, zoomTransform, type D3ZoomEvent, type ZoomTransform } from "d3-zoom";
import { regionAt, type Bounds, type MapLayout, type Pt } from "./layout";
import { MapLayers } from "./map-layers";
import { LEVELS, type Level } from "./types";

/** The skill and topic under the middle of the view. */
export type Focus = { skillId: string | null; topicId: string | null };

/** Width of the module panel, which the map leaves room for when it flies to a module. */
export const PANEL_WIDTH = 340;

export type MapHandle = {
	/** Fly so the bounds fill the view, at a zoom that shows the given level */
	toBounds(bounds: Bounds, level: Level, panel?: boolean): void;
	/** Fly to a level's resting zoom, around a point (default: the middle of the view) */
	toLevel(level: Level, around?: Pt): void;
	/** Centre a point, zooming in if needed so the given level shows */
	toPoint(point: Pt, level: Level, panel?: boolean): void;
	zoomBy(factor: number): void;
};

type Props = {
	layout: MapLayout;
	selectedId: string | null;
	ref?: Ref<MapHandle>;
	onLevel(level: Level): void;
	onFocus(focus: Focus): void;
	onSelect(moduleId: string | null): void;
};

/** Zoom, in screen pixels per map unit, at which each level starts. */
type Scales = { min: number; max: number; from: Record<Level, number> };

/**
 * A level starts where its stops are far enough apart on screen to label (the pixel figures
 * below), and never closer than a fixed step from the level before, so each level gets its own
 * stretch of zoom on any screen size and for any size of plan.
 */
function scalesFor(layout: MapLayout, width: number, height: number): Scales {
	const land = layout.land.bounds;
	const goal = Math.min(width / (land.x1 - land.x0), height / (land.y1 - land.y0)) * 0.66;
	const variant = goal * 1.22;
	const skills = Math.max(250 / layout.spacing.skills, goal * 1.7);
	const topics = Math.max(215 / layout.spacing.topics, skills * 1.5);
	const modules = Math.max(240 / layout.spacing.modules, topics * 1.5);
	return { min: goal * 0.8, max: modules * 2.6, from: { goal, variant, skills, topics, modules } };
}

const levelAt = (scales: Scales, k: number): Level => [...LEVELS].reverse().find((level) => k >= scales.from[level]) ?? "goal";

function band(scales: Scales, level: Level): [number, number] {
	const next = LEVELS[LEVELS.indexOf(level) + 1];
	return [level === "goal" ? scales.min : scales.from[level], next ? scales.from[next] : scales.max];
}

/** The zoom a level settles at when you jump to it. */
function rest(scales: Scales, level: Level) {
	if (level === "goal") return scales.from.goal;
	if (level === "variant") return scales.from.variant * 1.1; // the variant is the whole land too: keep all of it in view
	if (level === "modules") return scales.from.modules * 1.2;
	const [low, high] = band(scales, level);
	return Math.sqrt(low * high);
}

const clamp = (value: number, low: number, high: number) => Math.min(high, Math.max(low, value));

export default function PlanMap({ layout, selectedId, ref, onLevel, onFocus, onSelect }: Props) {
	const svgRef = useRef<SVGSVGElement>(null);
	const viewRef = useRef<SVGGElement>(null);
	const handle = useRef<MapHandle | null>(null);

	// The zoom behaviour below is set up once per layout, so it reads the newest callbacks from here
	const latest = useRef({ onLevel, onFocus, onSelect });
	useEffect(() => {
		latest.current = { onLevel, onFocus, onSelect };
	});

	useEffect(() => {
		const svg = svgRef.current;
		const view = viewRef.current;
		if (!svg || !view) return;

		const selection = select<SVGSVGElement, unknown>(svg);
		const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
		const world = layout.bounds;
		let scales = scalesFor(layout, svg.clientWidth, svg.clientHeight);
		let level: Level | null = null;
		let focus = "";

		const behaviour = zoom<SVGSVGElement, unknown>().on("zoom", (event: D3ZoomEvent<SVGSVGElement, unknown>) => {
			const transform = event.transform;
			// Straight to the DOM: no React render while the map moves
			view.setAttribute("transform", transform.toString());
			svg.style.setProperty("--k", String(transform.k));

			const next = levelAt(scales, transform.k);
			if (next !== level) {
				level = next;
				svg.dataset.level = next;
				latest.current.onLevel(next);
			}

			const centre = transform.invert([svg.clientWidth / 2, svg.clientHeight / 2]) as Pt;
			const skill = regionAt(layout.skills, centre);
			const topic = skill && regionAt(skill.topics, centre);
			const key = `${skill?.id}/${topic?.id}`;
			if (key !== focus) {
				focus = key;
				latest.current.onFocus({ skillId: skill?.id ?? null, topicId: topic?.id ?? null });
			}
		});
		const applyExtents = () =>
			behaviour.scaleExtent([scales.min, scales.max]).translateExtent([
				[world.x0, world.y0],
				[world.x1, world.y1],
			]);

		/** The part of the view not covered by the title, or by the module panel when it is open. */
		const frame = (panel: boolean) => {
			const width = svg.clientWidth;
			const height = svg.clientHeight;
			const wide = width >= 768;
			const left = 16;
			const top = 72;
			const right = panel && wide ? PANEL_WIDTH + 32 : 16;
			const bottom = panel && !wide ? height * 0.5 : 16;
			return { x: left + (width - left - right) / 2, y: top + (height - top - bottom) / 2, width: width - left - right, height: height - top - bottom };
		};
		const centreOn = (point: Pt, k: number, panel = false) => {
			const { x, y } = frame(panel);
			return zoomIdentity.translate(x - k * point[0], y - k * point[1]).scale(k);
		};
		/** The whole land in the middle of the view: the goal level. */
		const home = () => {
			const land = layout.land.bounds;
			const k = scales.from.goal;
			return zoomIdentity.translate(svg.clientWidth / 2 - (k * (land.x0 + land.x1)) / 2, svg.clientHeight / 2 - (k * (land.y0 + land.y1)) / 2).scale(k);
		};
		const fly = (target: ZoomTransform) => {
			// Keep flights inside the same limits as dragging, or the first drag afterwards would jump
			const viewport: [Pt, Pt] = [
				[0, 0],
				[svg.clientWidth, svg.clientHeight],
			];
			const allowed = behaviour.constrain()(target, viewport, behaviour.translateExtent());
			if (still) selection.call(behaviour.transform, allowed);
			else selection.transition().duration(750).call(behaviour.transform, allowed);
		};

		applyExtents();
		selection.call(behaviour).on("dblclick.zoom", null);
		selection.call(behaviour.transform, home());

		// A new window size moves every threshold; re-apply the current view so level and limits follow
		const observer = new ResizeObserver(() => {
			scales = scalesFor(layout, svg.clientWidth, svg.clientHeight);
			applyExtents();
			selection.call(behaviour.scaleBy, 1);
		});
		observer.observe(svg);

		handle.current = {
			toBounds(bounds, target, panel = false) {
				const { width, height } = frame(panel);
				const [low, high] = band(scales, target);
				const fit = Math.min(width / (bounds.x1 - bounds.x0), height / (bounds.y1 - bounds.y0)) * 0.84;
				fly(centreOn([(bounds.x0 + bounds.x1) / 2, (bounds.y0 + bounds.y1) / 2], clamp(fit, low * 1.03, high * 0.97), panel));
			},
			toLevel(target, around) {
				if (target === "goal") return fly(home());
				const point = around ?? (zoomTransform(svg).invert([svg.clientWidth / 2, svg.clientHeight / 2]) as Pt);
				fly(centreOn(point, rest(scales, target)));
			},
			toPoint(point, target, panel = false) {
				const k = zoomTransform(svg).k;
				fly(centreOn(point, k >= scales.from[target] ? k : rest(scales, target), panel));
			},
			zoomBy(factor) {
				if (still) selection.call(behaviour.scaleBy, factor);
				else selection.transition().duration(220).call(behaviour.scaleBy, factor);
			},
		};

		return () => {
			observer.disconnect();
			selection.interrupt().on(".zoom", null);
			handle.current = null;
		};
	}, [layout]);

	useImperativeHandle(
		ref,
		() => ({
			toBounds: (...args) => handle.current?.toBounds(...args),
			toLevel: (...args) => handle.current?.toLevel(...args),
			toPoint: (...args) => handle.current?.toPoint(...args),
			zoomBy: (...args) => handle.current?.zoomBy(...args),
		}),
		[],
	);

	// One click handler for the whole map: a click means "take me one level further in, here"
	const onClick = (event: MouseEvent<SVGSVGElement>) => {
		const svg = svgRef.current;
		const map = handle.current;
		if (!svg || !map) return;
		const target = event.target as Element;

		const moduleId = target.closest("[data-module]")?.getAttribute("data-module");
		if (moduleId) return onSelect(moduleId);

		const level = svg.dataset.level as Level;
		if (level === "modules") return onSelect(null);

		const topic = layout.topics.find((item) => item.id === target.closest("[data-topic]")?.getAttribute("data-topic"));
		if (!topic) return; // open sea
		const box = svg.getBoundingClientRect();
		const point = zoomTransform(svg).invert([event.clientX - box.left, event.clientY - box.top]) as Pt;

		if (level === "goal") map.toLevel("variant", layout.land.at);
		else if (level === "variant") map.toLevel("skills", point);
		else if (level === "skills") map.toBounds(layout.skills.find((skill) => skill.id === topic.skillId)!.bounds, "topics");
		else map.toBounds(topic.bounds, "modules");
	};

	const onKeyDown = (event: KeyboardEvent<SVGSVGElement>) => {
		if (event.key !== "Enter" && event.key !== " ") return;
		const moduleId = (event.target as Element).closest("[data-module]")?.getAttribute("data-module");
		if (!moduleId) return;
		event.preventDefault();
		onSelect(moduleId);
	};

	return (
		<svg ref={svgRef} className="plan-map" aria-label={`Map of the plan for ${layout.plan.goal.variant.name}`} onClick={onClick} onKeyDown={onKeyDown}>
			<g ref={viewRef}>
				<MapLayers layout={layout} selectedId={selectedId} />
			</g>
		</svg>
	);
}
