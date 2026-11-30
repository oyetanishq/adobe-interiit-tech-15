/*!
 * Radar positioning and paths adapted from https://bklit.com/r/radar-chart.json
 * Sparkline layout and pointer index adapted from https://bklit.com/r/sparkline.json
 *
 * MIT License
 * Copyright (c) 2026 uixmat
 *
 * Permission is hereby granted, free of charge, to any person obtaining a copy
 * of this software and associated documentation files (the "Software"), to deal
 * in the Software without restriction, including without limitation the rights
 * to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
 * copies of the Software, and to permit persons to whom the Software is
 * furnished to do so, subject to the following conditions:
 *
 * The above copyright notice and this permission notice shall be included in all
 * copies or substantial portions of the Software.
 *
 * THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
 * IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
 * FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
 * AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
 * LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
 * OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
 * SOFTWARE.
 */
import { useId, useState, type CSSProperties, type PointerEvent } from "react";

type Point = { x: number; y: number };
type TrendPoint = { value: number; label: string; planned?: boolean };
type RadarAxis = { domain: string; label: string; color: string };
type RadarSeries = { label: string; values: number[]; planned: boolean };

const CHART_WIDTH = 320;
const CHART_HEIGHT = 84;
const CHART_INSET = 16;
const CHART_TOP = 8;
const CHART_BASELINE = CHART_HEIGHT - 9;
const CHART_INNER_WIDTH = CHART_WIDTH - CHART_INSET * 2;

// The point layout and nearest-point hit test use the same domain and spacing.
function sparklineLayout(points: TrendPoint[], max: number): Point[] {
	const step = points.length > 1 ? CHART_INNER_WIDTH / (points.length - 1) : 0;
	return points.map(({ value }, i) => ({
		x: CHART_INSET + (points.length > 1 ? step * i : CHART_INNER_WIDTH / 2),
		y: CHART_TOP + (1 - value / max) * (CHART_BASELINE - CHART_TOP),
	}));
}

function sparklineIndexAtX(event: PointerEvent<SVGSVGElement>, count: number) {
	const rect = event.currentTarget.getBoundingClientRect();
	const x = (event.clientX - rect.left) * CHART_WIDTH / rect.width;
	const raw = Math.round((x - CHART_INSET) * (count - 1) / CHART_INNER_WIDTH);
	return Math.min(count - 1, Math.max(0, raw));
}

function sparklinePath(points: Point[], area = false) {
	const [first] = points;
	if (!first) return "";
	const line = points.slice(1).map((point, i) => {
		const previous = points[i];
		const middle = (previous.x + point.x) / 2;
		return `C ${middle} ${previous.y} ${middle} ${point.y} ${point.x} ${point.y}`;
	}).join(" ");
	return `M ${first.x} ${first.y} ${line}${area ? ` V ${CHART_BASELINE} H ${first.x} Z` : ""}`;
}

export function TrendChart({ points, max, current, selected, onSelect, formatValue, label }: {
	points: TrendPoint[];
	max: number;
	current: number;
	selected?: number;
	onSelect?: (index: number) => void;
	formatValue: (point: TrendPoint) => string;
	label: string;
}) {
	const gradient = useId();
	const [localSelection, setLocalSelection] = useState<number>();
	const [hovered, setHovered] = useState<number>();
	const [focused, setFocused] = useState<number>();
	if (!points.length) return null;

	const coords = sparklineLayout(points, max);
	const firstPlanned = points.findIndex((point) => point.planned);
	const measured = firstPlanned === -1 ? coords : coords.slice(0, firstPlanned);
	const planned = firstPlanned === -1 ? [] : coords.slice(Math.max(0, firstPlanned - 1));
	const selection = selected ?? localSelection ?? current;
	const active = hovered ?? focused ?? selection;
	const point = points[active] ?? points[current];
	const guide = coords[active] ?? coords[current];
	const select = onSelect ?? setLocalSelection;

	return (
		<figure className="ms-trend">
			<figcaption className="ms-trend-readout" aria-hidden="true">
				<span>{point.label}{point.planned ? " · Planned" : ""}</span>
				<strong>{formatValue(point)}</strong>
			</figcaption>
			<svg viewBox={`0 0 ${CHART_WIDTH} ${CHART_HEIGHT}`} role="img"
				aria-label={`${label}. ${points.map((item) => `${item.label}, ${formatValue(item)}`).join(". ")}`}
				onPointerMove={(event) => setHovered(sparklineIndexAtX(event, points.length))}
				onPointerLeave={() => setHovered(undefined)}
				onPointerCancel={() => setHovered(undefined)}
				onPointerUp={(event) => { if (event.button === 0) select(sparklineIndexAtX(event, points.length)); }}>
				<defs>
					<linearGradient id={gradient} x1="0" y1="0" x2="0" y2="1">
						<stop offset="0%" stopColor="#6295d7" stopOpacity=".27" />
						<stop offset="100%" stopColor="#6295d7" stopOpacity=".01" />
					</linearGradient>
				</defs>
				{[0, .5, 1].map((mark) => {
					const y = CHART_TOP + mark * (CHART_BASELINE - CHART_TOP);
					return <line key={mark} x1={CHART_INSET} x2={CHART_WIDTH - CHART_INSET} y1={y} y2={y} className="ms-chart-gridline" />;
				})}
				{measured.length > 1 && <path className="ms-chart-fill" d={sparklinePath(measured, true)} fill={`url(#${gradient})`} />}
				<path className="ms-chart-line" pathLength={1} d={sparklinePath(measured)} />
				{planned.length > 1 && <path className="ms-chart-line is-planned" d={sparklinePath(planned)} />}
				{coords.map(({ x, y }, i) => (
					<circle key={points[i].label} cx={x} cy={y} r={i === current ? 3.5 : 2.5} className={`ms-chart-dot${points[i].planned ? " is-planned" : ""}`} />
				))}
				<g className={`ms-chart-crosshair${point.planned ? " is-planned" : ""}`} style={{ transform: `translateX(${guide.x}px)` }} aria-hidden="true">
					<line y1={CHART_TOP} y2={CHART_BASELINE} />
					<g className="ms-chart-crosshair-dot" style={{ transform: `translateY(${guide.y}px)` }}>
						<circle r={8} />
						<circle r={4} />
					</g>
				</g>
			</svg>
			<div className="ms-trend-axis" role="group" aria-label="Inspect chart points">
				{points.map((item, i) => (
					<button type="button" key={item.label} className={item.planned ? "is-planned" : undefined} aria-pressed={selection === i}
						aria-label={`${item.label}${item.planned ? ", planned" : ""}, ${formatValue(item)}`}
						onFocus={() => setFocused(i)} onBlur={() => setFocused(undefined)} onClick={() => select(i)}>
						{item.label}
					</button>
				))}
			</div>
		</figure>
	);
}

const RADAR_RADIUS = 96;
const RADAR_LEVELS = [20, 40, 60, 80, 100];

function radarAngle(i: number, count: number): number {
	return i * (Math.PI * 2 / count) - Math.PI / 2;
}

function radarPosition(i: number, value: number, axes: RadarAxis[]): Point {
	const angle = radarAngle(i, axes.length);
	const r = value * RADAR_RADIUS / 100;
	return { x: r * Math.cos(angle), y: r * Math.sin(angle) };
}

function radarLabelPlacement(i: number, axes: RadarAxis[]) {
	const angle = radarAngle(i, axes.length);
	const cos = Math.cos(angle);
	const sin = Math.sin(angle);
	const isVertical = Math.abs(cos) < 0.2;
	const r = isVertical ? RADAR_RADIUS + 24 : RADAR_RADIUS + 18;
	const x = r * cos;
	const y = r * sin;
	const anchor: "start" | "middle" | "end" = isVertical ? "middle" : cos > 0 ? "start" : "end";
	return { x, y, anchor, isSide: !isVertical };
}

function splitLabel(label: string, isSide: boolean): string[] {
	if (!isSide || label.length <= 13 || !label.includes(" ")) return [label];
	const words = label.split(" ");
	const mid = Math.ceil(words.length / 2);
	return [words.slice(0, mid).join(" "), words.slice(mid).join(" ")];
}

function positionsToPath(positions: Point[]) {
	if (positions.length === 0) return "";
	return `M ${positions.map(({ x, y }) => `${x},${y}`).join(" L ")} Z`;
}

export function CapabilityRadar({ axes, series, ariaLabel = "Capability comparison across semesters. The domain percentages are listed below the chart." }: {
	axes: RadarAxis[];
	series: RadarSeries[];
	ariaLabel?: string;
}) {
	const [highlighted, setHighlighted] = useState<number>();
	const [hovered, setHovered] = useState<number>();
	const active = hovered ?? highlighted;

	return (
		<figure className="ms-radar">
			<svg viewBox="0 0 436 284" role="img" aria-label={ariaLabel}>
				<g transform="translate(218 142)">
					{RADAR_LEVELS.map((value, i) => (
						<path key={value} className="ms-radar-grid" style={{ animationDelay: `${i * 42}ms` }}
							d={positionsToPath(axes.map((_, j) => radarPosition(j, value, axes)))} />
					))}
					{axes.map((axis, i) => {
						const { x, y } = radarPosition(i, 100, axes);
						return <line key={axis.domain} x2={x} y2={y} className="ms-radar-spoke" />;
					})}
					{series.map(({ label, values, planned }, i) => {
						const positions = axes.map((_, index) => radarPosition(index, values[index] ?? 0, axes));
						const path = positionsToPath(positions);
						const emphasized = active === i ? " is-active" : active !== undefined ? " is-dimmed" : "";
						return (
							<g key={i} className={`ms-radar-series is-series-${i}${planned ? " is-planned" : ""}${emphasized}`}
								onPointerEnter={() => setHovered(i)} onPointerLeave={() => setHovered(undefined)}>
								<path className="ms-radar-shape" d={path} style={{ d: `path("${path}")` } as CSSProperties}><title>{label}</title></path>
								{positions.map(({ x, y }, index) => (
									<circle className="ms-radar-point" key={axes[index].domain} r={i === 1 ? 5 : 2.2}
										style={{ transform: `translate(${x}px, ${y}px)` } as CSSProperties}>
										<title>{`${axes[index].label}: ${values[index] ?? 0}% (${label})`}</title>
									</circle>
								))}
							</g>
						);
					})}
					{axes.map((axis, i) => {
						const { x, y, anchor, isSide } = radarLabelPlacement(i, axes);
						const lines = splitLabel(axis.label, isSide);
						const startDy = lines.length > 1 ? -7 : 0;
						return (
							<text key={axis.domain} x={x} y={y + startDy} textAnchor={anchor} dominantBaseline="middle">
								{lines.map((line, li) => (
									<tspan key={li} x={x} dy={li === 0 ? 0 : 15}>{line}</tspan>
								))}
							</text>
						);
					})}
				</g>
			</svg>
			<figcaption>
				{series.map(({ label, planned }, i) => (
					<button type="button" key={i} className={`is-series-${i}${planned ? " is-planned" : ""}`}
						aria-label={`Highlight ${label.toLowerCase()}`} aria-pressed={highlighted === i}
						onPointerEnter={() => setHovered(i)} onPointerLeave={() => setHovered(undefined)}
						onFocus={() => setHovered(i)} onBlur={() => setHovered(undefined)}
						onClick={() => setHighlighted((previous) => previous === i ? undefined : i)}>
						<i aria-hidden="true" /> {label}
					</button>
				))}
			</figcaption>
		</figure>
	);
}
