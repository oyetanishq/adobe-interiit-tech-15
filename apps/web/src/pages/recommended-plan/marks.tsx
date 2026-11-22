import { UNIT, type Pt } from "./coast";
import { wrap } from "./format";

/**
 * Marks drawn the same way wherever the map appears: on the plan map, and on the login page's tour
 * of islands. They are in map units and take their colours and lettering from map.css, so they
 * belong inside an svg with the plan-map class.
 */

const at = ([x, y]: Pt) => `translate(${x} ${y})`;

/** Two fine lines following the coast, as on a chart: a wide stroke with a narrower sea-coloured one over it. */
export function CoastLines({ path, decor }: { path: string; decor: number }) {
	const contours = [0.74, 0.46];
	return contours.map((width) => (
		<g key={width}>
			<path d={path} fill="none" stroke="var(--color-map-water)" strokeOpacity={0.6} strokeWidth={UNIT * width * decor} strokeLinejoin="round" />
			<path d={path} fill="none" stroke="var(--color-map-sea)" strokeWidth={UNIT * (width - 0.045) * decor} strokeLinejoin="round" />
		</g>
	));
}

export function Wave({ at: point, scale }: { at: Pt; scale: number }) {
	return <path className="wave" d="M-11,0q5.5,-6 11,0t11,0" transform={`${at(point)} scale(${scale})`} />;
}

export function Boat({ at: point, scale }: { at: Pt; scale: number }) {
	return (
		<g transform={`${at(point)} scale(${scale})`} opacity={0.85}>
			<path d="M-15,0h30l-6,8h-18z" fill="var(--color-map-water)" />
			<path d="M-1,-3v-22l15,19z" fill="var(--color-map-route)" />
			<path d="M-4,-3v-15l-9,12z" fill="var(--color-map-paper)" stroke="var(--color-map-water)" strokeWidth={1} />
		</g>
	);
}

export function Compass({ at: point, size: r }: { at: Pt; size: number }) {
	return (
		<g transform={at(point)} opacity={0.75}>
			<circle r={r * 0.62} fill="none" stroke="var(--color-map-water)" strokeWidth={2} />
			<path d={`M0,${-r}L${r * 0.16},0L0,${r}L${-r * 0.16},0Z`} fill="var(--color-map-route)" />
			<path d={`M${-r},0L0,${r * 0.16}L${r},0L0,${-r * 0.16}Z`} fill="var(--color-map-water)" />
			<text className="display" y={-r * 1.18} fontSize={r * 0.6} textAnchor="middle" fill="var(--color-map-route)">
				N
			</text>
		</g>
	);
}

/** Poster lettering across the land. It is in map units, so it grows and shrinks with the land. */
export function LandName(props: { className?: string; text: string; at: Pt; width: number; height: number; widthShare: number; lineLength: number; maxLines?: number }) {
	const lines = wrap(props.text.toUpperCase(), props.lineLength, props.maxLines ?? 2);
	const longest = Math.max(...lines.map((text) => text.length));
	const size = Math.min(props.height / lines.length, (props.width * props.widthShare) / (longest * 0.5));
	const top = -((lines.length - 1) * size * 1.02) / 2 + size * 0.36;
	const text = (dx: number, dy: number, fill: string) => (
		<text className="land-name" fontSize={size} fontWeight={900} fill={fill} transform={`translate(${dx} ${dy})`}>
			{lines.map((content, i) => (
				<tspan key={i} x={0} y={top + i * size * 1.02}>
					{content}
				</tspan>
			))}
		</text>
	);
	return (
		<g className={props.className} transform={at(props.at)}>
			{text(size * 0.035, size * 0.045, "var(--color-map-shade)")}
			{text(0, 0, "var(--color-map-paper)")}
		</g>
	);
}
