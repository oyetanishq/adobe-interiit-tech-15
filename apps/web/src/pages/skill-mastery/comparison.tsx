import { useId, useState } from "react";
import { ChevronDown, TrendingUp } from "lucide-react";
import type { CapabilityAxis, CapabilityStage } from "@/lib/skill-mastery/evolution";
import { CapabilityRadar } from "./charts";

function StageSelect({ label, value, options, onChange }: {
	label: string;
	value: string;
	options: CapabilityStage[];
	onChange: (value: string) => void;
}) {
	const id = useId();
	return (
		<div className="ms-compare-select">
			<label htmlFor={id}>{label}</label>
			<span className="ms-select">
				<select id={id} value={value} onChange={(event) => onChange(event.target.value)}>
					{options.map((stage) => (
						<option key={stage.id} value={stage.id}>{stage.label}</option>
					))}
				</select>
				<ChevronDown size={14} aria-hidden />
			</span>
		</div>
	);
}

export default function CompareSemesters({
	stages,
	axes,
	subtitle,
	defaultFrom,
	defaultTo,
}: {
	stages: CapabilityStage[];
	axes: CapabilityAxis[];
	subtitle: string;
	defaultFrom: string;
	defaultTo: string;
}) {
	const [selectedFrom, setFrom] = useState(defaultFrom);
	const [selectedTo, setTo] = useState(defaultTo);

	if (!stages.length || !axes.length) return null;

	const baseline = stages.find((stage) => stage.id === selectedFrom) ?? stages[0];
	const comparison = stages.find((stage) => stage.id === selectedTo) ?? stages.at(-1)!;
	const hasAnyScore = axes.some((_, i) => (baseline.coverage[i] ?? 0) > 0 || (comparison.coverage[i] ?? 0) > 0);

	return (
		<section className="ms-overview-card ms-evolution-card" aria-labelledby="ms-compare-title">
			<header className="ms-overview-heading ms-evolution-heading">
				<div>
					<h2 id="ms-compare-title">Look how far you’ve come.</h2>
					<p>{subtitle}</p>
				</div>
				<span className="ms-evolution-trend-icon" aria-hidden="true">
					<TrendingUp size={20} strokeWidth={2} />
				</span>
			</header>

			<div className="ms-compare-controls">
				<StageSelect label="From" options={stages} value={baseline.id} onChange={setFrom} />
				<StageSelect label="Compare with" options={stages} value={comparison.id} onChange={setTo} />
			</div>

			<div className="ms-evolution-body">
				<CapabilityRadar
					axes={axes}
					series={[
						{ label: baseline.shortLabel, values: baseline.coverage, planned: Boolean(baseline.planned) },
						{ label: comparison.shortLabel, values: comparison.coverage, planned: Boolean(comparison.planned) },
					]}
				/>

				<ul className="ms-compare-values" aria-live="polite">
					{axes.map((axis, i) => {
						const a = baseline.coverage[i] ?? 0;
						const b = comparison.coverage[i] ?? 0;
						const delta = b - a;
						const deltaText = delta === 0 ? "0 pts" : `${delta > 0 ? "+" : ""}${delta} pts`;
						return (
							<li key={axis.domain}>
								<div>
									<strong title={axis.domain}>{axis.label}</strong>
									<span>
										{a}% → {b}%{" "}
										<b className={delta < 0 ? "is-negative" : delta === 0 ? "is-neutral" : ""} aria-label={`${delta} percentage points`}>
											{deltaText}
										</b>
									</span>
								</div>
								<UnifiedGrowthBar from={a} to={b} plannedTo={comparison.planned} />
							</li>
						);
					})}
				</ul>

				{!hasAnyScore && (
					<p className="ms-evolution-empty">
						Complete a gap check, short check, or practice quiz in any domain to see your capability profile grow here.
					</p>
				)}
			</div>
		</section>
	);
}

function UnifiedGrowthBar({ from, to, plannedTo }: { from: number; to: number; plannedTo?: boolean }) {
	const a = Math.max(0, Math.min(100, from));
	const b = Math.max(0, Math.min(100, to));
	return (
		<div className="ms-compare-bar" aria-hidden="true">
			{b >= a ? (
				<>
					<span className={`ms-bar-now${plannedTo ? " is-planned" : ""}`} style={{ width: `${b}%` }} />
					<span className="ms-bar-then" style={{ width: `${a}%` }} />
				</>
			) : (
				<>
					<span className="ms-bar-then" style={{ width: `${a}%` }} />
					<span className={`ms-bar-now${plannedTo ? " is-planned" : ""}`} style={{ width: `${b}%` }} />
				</>
			)}
		</div>
	);
}
