import { useLayoutEffect, useRef, useState, type KeyboardEvent } from "react";
import { select } from "d3-selection";
import { zoom, zoomIdentity, zoomTransform } from "d3-zoom";
import { Maximize, Minus, Plus } from "lucide-react";
import { isRequired, type Skill } from "@/lib/skill-mastery/catalogue";
import { NODE_HEIGHT, NODE_WIDTH, type SkillLayout } from "@/lib/skill-mastery/graph";
import { mapLabel, skillAppearance } from "@/lib/skill-mastery/presentation";
import { progressFor, type ProgressBySkill } from "@/lib/skill-mastery/progress";
import { MasteryLabel, MasteryRing } from "./skill-visual";

type Point = { x: number; y: number };
type Camera = {
	fit: () => void;
	zoomBy: (factor: number) => void;
	pan: (x: number, y: number) => void;
	reveal: (point: Point) => void;
};

export default function SkillMap({ layout, progress, active, related, path, onSelect }: {
	layout: SkillLayout;
	progress: ProgressBySkill;
	active: string;
	related: ReadonlySet<string>;
	path: boolean;
	onSelect: (skill: Skill) => void;
}) {
	const canvas = useRef<HTMLDivElement>(null);
	const world = useRef<HTMLDivElement>(null);
	const camera = useRef<Camera>(null);
	const [percent, setPercent] = useState(100);

	useLayoutEffect(() => {
		const el = canvas.current;
		const layer = world.current;
		if (!el || !layer) return;
		const target = select<HTMLDivElement, unknown>(el);
		const behaviour = zoom<HTMLDivElement, unknown>()
			.scaleExtent([0.18, 2.25])
			.filter((event: MouseEvent) => {
				if (event.type === "wheel") return event.ctrlKey || event.metaKey;
				return !event.button && !(event.target instanceof Element && event.target.closest("button"));
			})
			.on("zoom", ({ transform }) => {
				layer.style.transform = `translate(${transform.x}px, ${transform.y}px) scale(${transform.k})`;
				const next = Math.round(transform.k * 100);
				setPercent((previous) => previous === next ? previous : next);
			});
		target.call(behaviour).on("dblclick.zoom", null);

		const frame = (initial = false) => {
			const fit = Math.min((el.clientWidth - 16) / layout.width, (el.clientHeight - 45) / layout.height, 1);
			const k = Math.max(initial ? .74 : .18, fit);
			// Keep the first steps near the top when there is spare vertical space.
			const top = Math.max(0, el.clientHeight - layout.height * k) * .25;
			target.call(behaviour.transform, zoomIdentity
				.translate((el.clientWidth - layout.width * k) / 2, top)
				.scale(k));
		};

		camera.current = {
			fit: () => frame(),
			zoomBy: (factor) => target.call(behaviour.scaleBy, factor),
			pan: (dx, dy) => {
				const view = zoomTransform(el);
				target.call(behaviour.translateBy, dx / view.k, dy / view.k);
			},
			reveal: (point) => {
				const view = zoomTransform(el);
				const x = view.applyX(point.x);
				const y = view.applyY(point.y);
				const right = x + NODE_WIDTH * view.k;
				const bottom = y + NODE_HEIGHT * view.k;
				const dx = x < 8 ? 8 - x : Math.min(0, el.clientWidth - 8 - right);
				const dy = y < 8 ? 8 - y : Math.min(0, el.clientHeight - 38 - bottom);
				if (dx || dy) target.call(behaviour.translateBy, dx / view.k, dy / view.k);
			},
		};
		frame(true);
		let oldWidth = el.clientWidth;
		let oldHeight = el.clientHeight;
		const resize = new ResizeObserver(() => {
			const width = el.clientWidth;
			const height = el.clientHeight;
			camera.current?.pan((width - oldWidth) / 2, (height - oldHeight) / 2);
			oldWidth = width;
			oldHeight = height;
		});
		resize.observe(el);
		return () => {
			resize.disconnect();
			target.on(".zoom", null);
			camera.current = null;
		};
	}, [layout]);

	useLayoutEffect(() => {
		const point = layout.points.get(active);
		if (point) camera.current?.reveal(point);
	}, [layout, active]);

	function useKeys(event: KeyboardEvent<HTMLDivElement>) {
		if (event.target !== event.currentTarget) return;
		switch (event.key) {
			case "+": case "=": camera.current?.zoomBy(1.22); break;
			case "-": camera.current?.zoomBy(1 / 1.22); break;
			case "0": camera.current?.fit(); break;
			case "ArrowLeft": camera.current?.pan(56, 0); break;
			case "ArrowRight": camera.current?.pan(-56, 0); break;
			case "ArrowUp": camera.current?.pan(0, 56); break;
			case "ArrowDown": camera.current?.pan(0, -56); break;
			default: return;
		}
		event.preventDefault();
	}

	return (
		<div className="ms-map-frame">
			<div ref={canvas} className={`ms-canvas${path ? " is-path" : ""}`} tabIndex={0} role="region" aria-label="Interactive skill map. Use arrow keys to pan, plus or minus to zoom, or zero to fit." onKeyDown={useKeys}>
				<div ref={world} className="ms-world" style={{ width: layout.width, height: layout.height }}>

					<svg className="ms-edges" width={layout.width} height={layout.height} aria-hidden="true">
						{layout.paths.map(({ edge, d }) => {
							const lit = related.has(edge.fromId) && related.has(edge.toId);
							return (
								<path
									key={`${edge.fromId}:${edge.toId}`}
									d={d}
									className={`ms-edge${lit ? " is-related" : ""}${isRequired(edge) ? "" : " is-advisory"}`}
								/>
							);
						})}
					</svg>
					{layout.layers.flatMap((column) => column.map((skill) => {
						const point = layout.points.get(skill.id)!;
						const current = progressFor(progress, skill.id);
						const appearance = skillAppearance(current);
						const selected = skill.id === active;
						return (
							<button
								type="button"
								key={skill.id}
								className={`ms-node${selected ? " is-selected" : ""}${related.has(skill.id) ? " is-related" : ""}`}
								aria-pressed={selected}
								aria-label={`${skill.label}, ${appearance.label}${appearance.score !== undefined ? `, ${appearance.score}%` : ""}`}
								style={{ left: point.x, top: point.y, width: NODE_WIDTH, height: NODE_HEIGHT }}
								onClick={() => onSelect(skill)}
								onFocus={(event) => { if (event.currentTarget.matches(":focus-visible")) camera.current?.reveal(point); }}
								title={skill.label}
							>
								<MasteryRing skill={skill} progress={current} />
								<strong>{mapLabel(skill)}</strong>
								<MasteryLabel progress={current} />
							</button>
						);
					}))}
				</div>
			</div>
			<div className="ms-map-tools" aria-label="Map zoom controls" role="group">
				<button type="button" title="Zoom out" aria-label="Zoom out" disabled={percent <= 18} onClick={() => camera.current?.zoomBy(1 / 1.22)}><Minus size={16} aria-hidden /></button>
				<span>{percent}%</span>
				<button type="button" title="Zoom in" aria-label="Zoom in" disabled={percent >= 225} onClick={() => camera.current?.zoomBy(1.22)}><Plus size={16} aria-hidden /></button>
				<button type="button" title="Fit map" aria-label="Fit map" onClick={() => camera.current?.fit()}><Maximize size={15} aria-hidden /></button>
			</div>
		</div>
	);
}
