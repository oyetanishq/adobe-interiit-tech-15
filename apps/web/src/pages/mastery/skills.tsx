/**
 * Mastery's "My skills" tab: the goal's skills on two days as a web (radar), with a bar for each skill showing where
 * it was and where it is now. Both days can be changed: by default the first is when onboarding was done, the second
 * today. Levels come from GET /api/me/mastery/compare, worked out from the evidence up to the end of each day. A skill
 * with no evidence yet reads "no evidence", and sits at the centre of the web.
 */
import { useEffect, useId, useState } from "react";
import { TrendingUp } from "lucide-react";
import { fmtDate, learnApi, type MasteryCompare } from "@/lib/learn";
import { SkillRadar } from "./radar";

const pct = (share: number | null) => (share === null ? null : Math.round(share * 100));

function DateField({ label, value, min, max, onChange }: { label: string; value: string; min: string; max: string; onChange: (value: string) => void }) {
	const id = useId();
	return (
		<div className="ms-compare-select">
			<label htmlFor={id}>{label}</label>
			<input id={id} type="date" value={value} min={min} max={max} required onChange={(event) => event.target.value && onChange(event.target.value)} />
		</div>
	);
}

/** Where a skill was (grey) and where it is now (blue), on one track */
function GrowthBar({ from, to }: { from: number; to: number }) {
	const a = Math.max(0, Math.min(100, from));
	const b = Math.max(0, Math.min(100, to));
	return (
		<div className="ms-compare-bar" aria-hidden="true">
			{b >= a ? (
				<>
					<span className="ms-bar-now" style={{ width: `${b}%` }} />
					<span className="ms-bar-then" style={{ width: `${a}%` }} />
				</>
			) : (
				<>
					<span className="ms-bar-then" style={{ width: `${a}%` }} />
					<span className="ms-bar-now" style={{ width: `${b}%` }} />
				</>
			)}
		</div>
	);
}

export default function MySkills() {
	const [data, setData] = useState<MasteryCompare | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [range, setRange] = useState<{ start?: string; end?: string }>({});

	useEffect(() => {
		let active = true;
		learnApi.masteryCompare(range.start, range.end).then(
			(next) => active && (setData(next), setError(null)),
			(err: unknown) => active && setError(err instanceof Error ? err.message : "Couldn’t load your skills"),
		);
		return () => {
			active = false;
		};
	}, [range.start, range.end]);

	if (error && !data)
		return (
			<p className="mst-note" role="alert">
				{error}
			</p>
		);
	if (!data) return <p className="mst-note">Loading your skills…</p>;

	const rows = data.skills.map((skill) => ({ ...skill, a: pct(skill.from), b: pct(skill.to) }));
	const known = rows.filter((row) => row.b !== null || row.a !== null);
	const average = (key: "a" | "b") => (known.length ? Math.round(known.reduce((sum, row) => sum + (row[key] ?? 0), 0) / known.length) : 0);
	const fromLabel = fmtDate(data.from);
	const toLabel = data.to === data.today ? "Today" : fmtDate(data.to);

	return (
		<section className="mst-card ms-evolution-card" aria-labelledby="ms-compare-title">
			<header className="mst-card-heading">
				<div>
					<h2 id="ms-compare-title">Look how far you’ve come.</h2>
					<p>
						Your {data.goal.name} skills on two days. Started on {fmtDate(data.earliest)}.
					</p>
				</div>
				<span className="ms-evolution-trend-icon" aria-hidden="true">
					<TrendingUp size={20} strokeWidth={2} />
				</span>
			</header>

			<div className="ms-compare-controls">
				<DateField label="From" value={data.from} min={data.earliest} max={data.today} onChange={(start) => setRange((r) => ({ ...r, start }))} />
				<DateField label="Compare with" value={data.to} min={data.earliest} max={data.today} onChange={(end) => setRange((r) => ({ ...r, end }))} />
			</div>
			{error && (
				<p className="mst-note" role="alert">
					{error}
				</p>
			)}

			<div className="ms-evolution-body">
				<SkillRadar
					axes={rows.map((row) => ({ id: row.skill_id, label: row.name }))}
					series={[
						{ label: fromLabel, values: rows.map((row) => row.a ?? 0) },
						{ label: toLabel, values: rows.map((row) => row.b ?? 0) },
					]}
					ariaLabel={`Your ${data.goal.name} skills on ${fromLabel} and ${toLabel}. Each skill's percentage is listed below the chart.`}
				/>

				<div className="ms-compare-side">
					<div className="ms-compare-summary">
						<span>Across your skills</span>
						<strong>
							{average("a")}% → {average("b")}%
						</strong>
						<GrowthBar from={average("a")} to={average("b")} />
					</div>

					<ul className="ms-compare-values" aria-live="polite">
						{rows.map((row) => {
							const delta = (row.b ?? 0) - (row.a ?? 0);
							const none = row.a === null && row.b === null;
							return (
								<li key={row.skill_id}>
									<div>
										<strong title={row.name}>
											{row.name} <em className={`ms-importance is-${row.importance.toLowerCase()}`}>{row.importance}</em>
										</strong>
										<span>
											{none ? (
												"No evidence yet"
											) : (
												<>
													{row.a ?? 0}% → {row.b ?? 0}%{" "}
													<b className={delta < 0 ? "is-negative" : delta === 0 ? "is-neutral" : ""} aria-label={`${delta} percentage points`}>
														{delta === 0 ? "0 pts" : `${delta > 0 ? "+" : ""}${delta} pts`}
													</b>
												</>
											)}
										</span>
									</div>
									<GrowthBar from={row.a ?? 0} to={row.b ?? 0} />
								</li>
							);
						})}
					</ul>
				</div>

				{!known.length && <p className="ms-evolution-empty">Take a topic’s quiz or the skill check to see your skills grow here.</p>}
			</div>
		</section>
	);
}
