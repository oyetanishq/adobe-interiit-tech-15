/** A graded practical's result, in the parxis results page's order: the score, then each criterion with what was
 * measured, then (for DWSIM, FreeCAD and OpenFOAM) what the grader saw in the file: the flowsheet and its streams,
 * the 3D model, or the run and its profiles against the reference. Styled by styles/practice.css (sim-*). */
import { lazy, Suspense, useMemo } from "react";
import { Box } from "@/components/work-ui";
import { learnApi, type CfdVisual, type ChartSeries, type FlowsheetVisual, type GraderResult, type SimVisual } from "@/lib/learn";

const StlViewer = lazy(() => import("@/components/stl-viewer"));

type Report = NonNullable<GraderResult["report"]>;
type Criterion = Report["criteria"][number];

const fmt = (v: number | null | undefined, digits = 3) => (v == null || !Number.isFinite(v) ? "—" : new Intl.NumberFormat("en", { maximumFractionDigits: digits }).format(v));

// ── Score and criteria (the side column) ─────────────────────────────────────

const tone = (pct: number) => (pct >= 70 ? "is-good" : pct >= 40 ? "is-mid" : "is-bad");

/** The marks, a bar, and how many criteria passed, partly passed, failed or weren't checked */
export function ScoreSummary({ report }: { report: Report }) {
	const pct = Math.max(0, Math.min(100, report.percentage));
	const count = (s: string) => report.criteria.filter((c) => c.status === s).length;
	const counts: [string, number][] = [
		["Passed", count("passed")],
		["Partial", count("partial")],
		["Failed", count("failed")],
		["Not checked", count("not_evaluated")],
	];
	return (
		<div className="sim-score">
			<p className="sim-score-marks">
				<b>{fmt(report.obtained_marks, 1)}</b>
				<span> / {fmt(report.total_marks, 1)}</span>
			</p>
			<div className="sim-bar" role="progressbar" aria-label="Score" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(pct)}>
				<div className={tone(pct)} style={{ width: `${pct}%` }} />
			</div>
			<dl className="sim-counts">
				{counts
					.filter(([label, n]) => n > 0 || label === "Passed" || label === "Failed")
					.map(([label, n]) => (
						<div key={label}>
							<dt>{label}</dt>
							<dd>{n}</dd>
						</div>
					))}
			</dl>
			{(report.warnings?.length ?? 0) > 0 && (
				<ul className="sim-warnings">
					{report.warnings!.map((w, i) => (
						<li key={i}>{w}</li>
					))}
				</ul>
			)}
		</div>
	);
}

const STATUS: Record<string, [string, string]> = {
	passed: ["is-good", "Passed"],
	partial: ["is-mid", "Partly"],
	failed: ["is-bad", "Failed"],
	not_evaluated: ["is-off", "Not checked"],
};

/** Each criterion: its marks and the grader's own account of what it measured against what was expected */
export function CriteriaList({ criteria }: { criteria: Criterion[] }) {
	return (
		<ul className="sim-crit">
			{criteria.map((c) => {
				const [cls, word] = STATUS[c.status] ?? STATUS.failed;
				return (
					<li key={c.id} className={cls}>
						<div className="sim-crit-head">
							<span className="sim-dot" aria-label={word} title={word} />
							<span className="sim-crit-label">{c.label}</span>
							<b>
								{fmt(c.awarded_marks, 1)}/{fmt(c.max_marks, 1)}
							</b>
						</div>
						{c.explanation && <p>{c.explanation}</p>}
					</li>
				);
			})}
		</ul>
	);
}

// ── What the grader saw (under the task, full width) ─────────────────────────

const TITLE: Record<SimVisual["kind"], string> = { flowsheet: "Your flowsheet", cad: "Your model", cfd: "Your simulation" };

export default function SimVisualView({ visual, attemptId }: { visual: SimVisual; attemptId: number }) {
	return (
		<Box title={TITLE[visual.kind]} className="sim-wide">
			{visual.kind === "flowsheet" ? (
				<FlowsheetView visual={visual} />
			) : visual.kind === "cfd" ? (
				<CfdView visual={visual} />
			) : visual.preview_url ? (
				<Suspense fallback={<p className="muted">Loading the 3D view…</p>}>
					<StlViewer url={learnApi.previewUrl(attemptId)} />
				</Suspense>
			) : (
				<p className="muted">The grader couldn’t make a 3D view of this file.</p>
			)}
		</Box>
	);
}

// ── DWSIM: the flowsheet as drawn in the file, its streams and unit operations ─

const NODE_H = { unit_op: 44, material_stream: 26, energy_stream: 26 } as const;
const nodeW = (label: string, unit: boolean) => Math.max(unit ? 96 : 70, label.length * 7 + (unit ? 28 : 30));

function FlowsheetView({ visual }: { visual: FlowsheetVisual }) {
	const layout = useMemo(() => {
		// DWSIM's canvas coordinates are tight; spread them so the labels don't overlap
		const xs = visual.nodes.map((n) => n.x);
		const ys = visual.nodes.map((n) => n.y);
		const x0 = Math.min(...xs, 0);
		const y0 = Math.min(...ys, 0);
		const boxes = visual.nodes.map((n) => {
			const unit = n.type === "unit_op";
			const w = nodeW(n.label ?? "", unit);
			const h = NODE_H[n.type] ?? 26;
			return { ...n, unit, w, h, cx: (n.x - x0) * 2.4, cy: (n.y - y0) * 2.4 };
		});
		const left = Math.min(...boxes.map((b) => b.cx - b.w / 2)) - 24;
		const top = Math.min(...boxes.map((b) => b.cy - b.h / 2)) - 24;
		const right = Math.max(...boxes.map((b) => b.cx + b.w / 2)) + 24;
		const bottom = Math.max(...boxes.map((b) => b.cy + b.h / 2)) + 24;
		const byId = new Map(boxes.map((b) => [b.id, b]));
		const edges = visual.edges
			.map((e) => {
				const s = byId.get(e.source);
				const t = byId.get(e.target);
				if (!s || !t) return null;
				const x1 = s.cx + s.w / 2;
				const x2 = t.cx - t.w / 2 - 6; // room for the arrowhead
				const mid = (x1 + x2) / 2;
				return { id: e.id, d: `M ${x1} ${s.cy} H ${mid} V ${t.cy} H ${x2}` };
			})
			.filter((e): e is { id: string; d: string } => e !== null);
		return { boxes, edges, view: `${left} ${top} ${right - left} ${bottom - top}`, width: right - left };
	}, [visual]);

	const compounds = Array.from(new Set(visual.streams.flatMap((s) => Object.keys(s.composition))));
	return (
		<div className="sim-stack">
			{layout.boxes.length > 0 ? (
				<div className="sim-flow">
					<svg viewBox={layout.view} role="img" aria-label="Flowsheet diagram" style={{ maxWidth: Math.max(layout.width, 320) }}>
						<defs>
							<marker id="sim-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
								<path d="M 0 0 L 10 5 L 0 10 z" className="sim-arrowhead" />
							</marker>
						</defs>
						{layout.edges.map((e) => (
							<path key={e.id} d={e.d} className="sim-edge" markerEnd="url(#sim-arrow)" />
						))}
						{layout.boxes.map((b) => (
							<g key={b.id} transform={`translate(${b.cx - b.w / 2} ${b.cy - b.h / 2})`} className={b.unit ? "sim-unit" : b.type === "energy_stream" ? "sim-energy" : "sim-stream"}>
								<rect width={b.w} height={b.h} rx={b.unit ? 10 : b.h / 2} />
								<text x={b.w / 2} y={b.unit && b.subtype ? b.h / 2 - 3 : b.h / 2 + 4} textAnchor="middle">
									{b.type === "energy_stream" ? "⚡ " : ""}
									{b.label}
								</text>
								{b.unit && b.subtype && (
									<text x={b.w / 2} y={b.h / 2 + 12} textAnchor="middle" className="sim-sub">
										{b.subtype}
									</text>
								)}
							</g>
						))}
					</svg>
				</div>
			) : (
				<p className="muted">No flowsheet objects were found in the file.</p>
			)}
			{visual.streams.length > 0 && (
				<div className="sim-table-wrap">
					<table className="sim-table">
						<caption>Streams</caption>
						<thead>
							<tr>
								<th scope="col">Stream</th>
								<th scope="col">T (°C)</th>
								<th scope="col">P (kPa)</th>
								<th scope="col">Mass flow (kg/h)</th>
								<th scope="col">Molar flow (kmol/h)</th>
								<th scope="col">Vapour fraction</th>
								{compounds.map((c) => (
									<th key={c} scope="col">
										x {c}
									</th>
								))}
							</tr>
						</thead>
						<tbody>
							{visual.streams.map((s) => (
								<tr key={s.tag}>
									<th scope="row">{s.tag}</th>
									<td>{fmt(s.temperature_c, 2)}</td>
									<td>{fmt(s.pressure_kpa, 2)}</td>
									<td>{fmt(s.mass_flow_kg_h, 2)}</td>
									<td>{fmt(s.molar_flow_kmol_h, 3)}</td>
									<td>{fmt(s.vapor_fraction, 3)}</td>
									{compounds.map((c) => (
										<td key={c}>{fmt(s.composition[c], 3)}</td>
									))}
								</tr>
							))}
						</tbody>
					</table>
				</div>
			)}
			{visual.unit_ops.length > 0 && (
				<ul className="sim-units">
					{visual.unit_ops.map((u) => (
						<li key={u.tag}>
							<p>
								<b>{u.tag}</b> <span className="muted">· {u.type}</span>
							</p>
							{Object.keys(u.details).length > 0 && (
								<dl>
									{Object.entries(u.details).map(([k, v]) => (
										<div key={k}>
											<dt>{k}</dt>
											<dd>{typeof v === "number" ? fmt(v, 3) : typeof v === "boolean" ? (v ? "yes" : "no") : String(v ?? "—")}</dd>
										</div>
									))}
								</dl>
							)}
						</li>
					))}
				</ul>
			)}
		</div>
	);
}

// ── OpenFOAM: the run, the residuals, and the profiles against the reference ─

function CfdView({ visual }: { visual: CfdVisual }) {
	const { mesh, run } = visual;
	const stats: [string, string][] = [
		["Solver", `${visual.solver ?? "—"}${visual.version ? ` (${visual.version})` : ""}`],
		["Run", run.completed ? (run.converged ? "Completed, converged" : "Completed") : "Did not complete"],
		["Iterations / steps", fmt(run.steps, 0)],
		["Solver time", run.wall_s == null ? "—" : `${fmt(run.wall_s, 2)} s`],
		["Cells", fmt(mesh.cells, 0)],
		["checkMesh", mesh.ok == null ? "—" : mesh.ok ? "Mesh OK" : "Failed"],
		["Max non-orthogonality", mesh.max_non_orthogonality == null ? "—" : `${fmt(mesh.max_non_orthogonality, 2)}°`],
		["Max Courant number", fmt(run.courant_max, 3)],
	];
	const residuals: ChartSeries[] = Object.entries(visual.residuals)
		.slice(0, 4)
		.map(([field, points]) => ({ label: field, points: points.filter(([, y]) => y > 0), style: "line" }));
	const finals = Object.entries(run.final_residuals);
	return (
		<div className="sim-stack">
			<dl className="sim-stats">
				{stats.map(([k, v]) => (
					<div key={k}>
						<dt>{k}</dt>
						<dd>{v}</dd>
					</div>
				))}
			</dl>
			{run.message && <p className="sim-message">{run.message}</p>}
			{visual.profiles.length > 0 && (
				<div className="sim-charts">
					{visual.profiles.map((p) => (
						<LineChart key={p.name} title={p.name} xLabel={p.x_label} yLabel={p.y_label} series={p.series} />
					))}
				</div>
			)}
			{residuals.some((s) => s.points.length > 1) && (
				<div className="sim-charts">
					<LineChart title="Residuals" xLabel="Iteration / time step" yLabel="Initial residual" series={residuals} logY />
					{finals.length > 0 && <p className="muted tiny">Final initial residuals: {finals.map(([k, v]) => `${k} ${v.toExponential(1)}`).join(" · ")}</p>}
				</div>
			)}
		</div>
	);
}

/** Round tick steps (1, 2, 5 × 10ⁿ) covering [lo, hi] */
function ticks(lo: number, hi: number, n = 5): number[] {
	if (!(hi > lo)) return [lo];
	const raw = (hi - lo) / n;
	const mag = 10 ** Math.floor(Math.log10(raw));
	const step = [1, 2, 5, 10].map((m) => m * mag).find((s) => s >= raw) ?? raw;
	const out: number[] = [];
	for (let t = Math.ceil(lo / step) * step; t <= hi + step * 1e-9; t += step) out.push(Math.abs(t) < step * 1e-9 ? 0 : t);
	return out;
}

const W = 420;
const H = 270;
const PAD = { l: 56, r: 14, t: 12, b: 40 };

function LineChart({ title, xLabel, yLabel, series, logY = false }: { title: string; xLabel: string; yLabel: string; series: ChartSeries[]; logY?: boolean }) {
	const ty = (y: number) => (logY ? Math.log10(y) : y);
	const all = series.flatMap((s) => s.points).filter(([x, y]) => Number.isFinite(x) && Number.isFinite(ty(y)));
	if (all.length === 0) return null;
	let [x0, x1] = [Math.min(...all.map((p) => p[0])), Math.max(...all.map((p) => p[0]))];
	let [y0, y1] = [Math.min(...all.map((p) => ty(p[1]))), Math.max(...all.map((p) => ty(p[1])))];
	if (x0 === x1) [x0, x1] = [x0 - 1, x1 + 1];
	if (y0 === y1) [y0, y1] = [y0 - 1, y1 + 1];
	if (logY) [y0, y1] = [Math.floor(y0), Math.ceil(y1)];
	else {
		const m = (y1 - y0) * 0.05;
		[y0, y1] = [y0 - m, y1 + m];
	}
	const sx = (x: number) => PAD.l + ((x - x0) / (x1 - x0)) * (W - PAD.l - PAD.r);
	const sy = (y: number) => H - PAD.b - ((ty(y) - y0) / (y1 - y0)) * (H - PAD.t - PAD.b);
	const xt = ticks(x0, x1);
	const yt = logY ? Array.from({ length: y1 - y0 + 1 }, (_, i) => y0 + i) : ticks(y0, y1);
	const yLabelOf = (t: number) => (logY ? `1e${t}` : fmt(t, 4));
	return (
		<figure className="sim-chart">
			<figcaption>{title}</figcaption>
			<svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={title}>
				{yt.map((t) => {
					const y = logY ? H - PAD.b - ((t - y0) / (y1 - y0)) * (H - PAD.t - PAD.b) : sy(t);
					return (
						<g key={`y${t}`}>
							<line x1={PAD.l} x2={W - PAD.r} y1={y} y2={y} className="sim-grid" />
							<text x={PAD.l - 6} y={y + 3} textAnchor="end" className="sim-tick">
								{yLabelOf(t)}
							</text>
						</g>
					);
				})}
				{xt.map((t) => (
					<g key={`x${t}`}>
						<line x1={sx(t)} x2={sx(t)} y1={PAD.t} y2={H - PAD.b} className="sim-grid" />
						<text x={sx(t)} y={H - PAD.b + 14} textAnchor="middle" className="sim-tick">
							{fmt(t, 4)}
						</text>
					</g>
				))}
				<rect x={PAD.l} y={PAD.t} width={W - PAD.l - PAD.r} height={H - PAD.t - PAD.b} className="sim-frame" />
				{series.map((s, i) => {
					const pts = s.points.filter(([x, y]) => Number.isFinite(x) && Number.isFinite(ty(y)));
					return (s.style ?? "points") === "points" ? (
						<g key={s.label} className={`sim-series s${i}`}>
							{pts.map(([x, y], j) => (
								<circle key={j} cx={sx(x)} cy={sy(y)} r={3.2} />
							))}
						</g>
					) : (
						<polyline key={s.label} className={`sim-series s${i}`} points={pts.map(([x, y]) => `${sx(x)},${sy(y)}`).join(" ")} />
					);
				})}
				<text x={(PAD.l + W - PAD.r) / 2} y={H - 6} textAnchor="middle" className="sim-axis">
					{xLabel}
				</text>
				<text transform={`translate(13 ${(PAD.t + H - PAD.b) / 2}) rotate(-90)`} textAnchor="middle" className="sim-axis">
					{yLabel}
				</text>
			</svg>
			<ul className="sim-legend">
				{series.map((s, i) => (
					<li key={s.label} className={`s${i} ${(s.style ?? "points") === "points" ? "is-points" : ""}`}>
						<span aria-hidden="true" />
						{s.label}
					</li>
				))}
			</ul>
		</figure>
	);
}
