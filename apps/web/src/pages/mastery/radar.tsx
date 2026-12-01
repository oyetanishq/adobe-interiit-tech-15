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
/*
 * The Mastery page's skill web: one spoke per goal skill, the two compared days as two shapes (the earlier one
 * dashed). Ported from the template (pages/skill-mastery/charts.tsx, CapabilityRadar); only the radar is taken.
 * Hovering or pressing a legend entry brings one shape forward.
 */
import { useState, type CSSProperties } from "react";

type Point = { x: number; y: number };
export type RadarAxis = { id: string; label: string };
export type RadarSeries = { label: string; values: number[] };

const RADAR_RADIUS = 130;
const RADAR_LEVELS = [20, 40, 60, 80, 100];

function radarAngle(i: number, count: number): number {
	return i * ((Math.PI * 2) / count) - Math.PI / 2;
}

function radarPosition(i: number, value: number, axes: RadarAxis[]): Point {
	const angle = radarAngle(i, axes.length);
	const r = (value * RADAR_RADIUS) / 100;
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

/** A skill name in lines of about 16 characters, three at most (the last one shortened if it must be) */
function splitLabel(label: string, width = 16): string[] {
	const lines: string[] = [];
	for (const word of label.split(" ")) {
		const last = lines.at(-1);
		if (last !== undefined && (last + " " + word).length <= width) lines[lines.length - 1] = `${last} ${word}`;
		else lines.push(word);
	}
	return lines.length > 3
		? [
				...lines.slice(0, 2),
				`${lines
					.slice(2)
					.join(" ")
					.slice(0, width - 1)}…`,
			]
		: lines;
}

function positionsToPath(positions: Point[]) {
	if (positions.length === 0) return "";
	return `M ${positions.map(({ x, y }) => `${x},${y}`).join(" L ")} Z`;
}
export function SkillRadar({ axes, series, ariaLabel }: { axes: RadarAxis[]; series: RadarSeries[]; ariaLabel: string }) {
	const [highlighted, setHighlighted] = useState<number>();
	const [hovered, setHovered] = useState<number>();
	const active = hovered ?? highlighted;
	// with many spokes the labels are set smaller, so they don't run into each other
	const crowded = axes.length > 10;

	return (
		<figure className={`ms-radar${crowded ? " is-crowded" : ""}`}>
			<svg viewBox="0 0 640 430" role="img" aria-label={ariaLabel}>
				<g transform="translate(320 215)">
					{RADAR_LEVELS.map((value, i) => (
						<path key={value} className="ms-radar-grid" style={{ animationDelay: `${i * 42}ms` }} d={positionsToPath(axes.map((_, j) => radarPosition(j, value, axes)))} />
					))}
					{axes.map((axis, i) => {
						const { x, y } = radarPosition(i, 100, axes);
						return <line key={axis.id} x2={x} y2={y} className="ms-radar-spoke" />;
					})}
					{series.map(({ label, values }, i) => {
						const positions = axes.map((_, index) => radarPosition(index, values[index] ?? 0, axes));
						const path = positionsToPath(positions);
						const emphasized = active === i ? " is-active" : active !== undefined ? " is-dimmed" : "";
						return (
							<g key={i} className={`ms-radar-series is-series-${i}${emphasized}`} onPointerEnter={() => setHovered(i)} onPointerLeave={() => setHovered(undefined)}>
								<path className="ms-radar-shape" d={path} style={{ d: `path("${path}")` } as CSSProperties}>
									<title>{label}</title>
								</path>
								{positions.map(({ x, y }, index) => (
									<circle className="ms-radar-point" key={axes[index].id} r={i === 1 ? 4.5 : 2.2} style={{ transform: `translate(${x}px, ${y}px)` } as CSSProperties}>
										<title>{`${axes[index].label}: ${values[index] ?? 0}% (${label})`}</title>
									</circle>
								))}
							</g>
						);
					})}
					{axes.map((axis, i) => {
						const { x, y, anchor } = radarLabelPlacement(i, axes);
						const lines = splitLabel(axis.label);
						const startDy = -((lines.length - 1) * 13) / 2;
						return (
							<text key={axis.id} x={x} y={y + startDy} textAnchor={anchor} dominantBaseline="middle">
								<title>{axis.label}</title>
								{lines.map((line, li) => (
									<tspan key={li} x={x} dy={li === 0 ? 0 : 13}>
										{line}
									</tspan>
								))}
							</text>
						);
					})}
				</g>
			</svg>
			<figcaption>
				{series.map(({ label }, i) => (
					<button
						type="button"
						key={i}
						className={`is-series-${i}`}
						aria-label={`Highlight ${label}`}
						aria-pressed={highlighted === i}
						onPointerEnter={() => setHovered(i)}
						onPointerLeave={() => setHovered(undefined)}
						onFocus={() => setHovered(i)}
						onBlur={() => setHovered(undefined)}
						onClick={() => setHighlighted((previous) => (previous === i ? undefined : i))}
					>
						<i aria-hidden="true" /> {label}
					</button>
				))}
			</figcaption>
		</figure>
	);
}
