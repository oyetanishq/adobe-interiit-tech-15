import type { ReactNode } from "react";
import { Link } from "react-router";
import { ArrowLeft, Check, Minus } from "lucide-react";
import { Button } from "@/components/fork/ui";
import { CRITERIA, SKILLS, type Opportunity } from "@/lib/opportunities/catalogue";
import { EVIDENCE_SOURCE, cyclesFor, effortLabel, fullDate, hours, openCriteria, type Match, type Profile } from "@/lib/opportunities/radar";
import { DateWindow, DomainLabel, ModeBadge, OpportunityArtwork, SourceLine } from "./parts";

const SCORE_GUIDE = [
	["fit", "Goal fit", "The share of weighted skill gaps this opportunity covers, with a bonus for each open mastery criterion."],
	["readiness", "Readiness", "How much of each required skill you can demonstrate, weighted by the source of the evidence."],
	[
		"feasibility",
		"Feasibility",
		"Free time across the planning window divided by preparation and participation hours. The plan preview checks each week separately.",
	],
	["value", "Evidence value", "The strength of the expected evidence, adjusted for whether it arrives by your goal’s target date."],
] as const;

export default function OpportunityDetail({
	item,
	match,
	profile,
	back,
	actions,
	ask,
}: {
	item: Opportunity;
	match?: Match;
	profile?: Profile;
	back: string;
	actions: ReactNode;
	ask: () => void;
}) {
	const fits = match?.eligibility.every((row) => row.pass);
	const cycles = profile
		? cyclesFor(item, profile.today)
				.filter((cycle) => cycle.closes >= profile.today)
				.slice(0, 3)
		: [];
	const required = Object.entries(item.required) as [keyof typeof SKILLS, number][];
	const criteria = CRITERIA[item.domain].filter((criterion) => item.criteria.includes(criterion.id));
	return (
		<>
			<Link to={back} className="opp-back opp-text-link">
				<ArrowLeft size={15} aria-hidden /> Opportunities
			</Link>
			<header className="opp-detail-header">
				<div className="opp-detail-title">
					<OpportunityArtwork type={item.type} />
					<div>
						{match && fits && (
							<div className="opp-card-top">
								<ModeBadge mode={match.mode} />
								<span>{match.tier} fit</span>
							</div>
						)}
						<h1 className="h1">{item.name}</h1>
						<p className="opp-meta">
							<DomainLabel item={item} /> · {item.id}
						</p>
					</div>
				</div>
				<div className="opp-actions">
					{actions}
					<Button variant="secondary" size="sm" onClick={ask}>
						Ask My Buddy
					</Button>
				</div>
			</header>
			<div className="opp-grid">
				<div className="opp-stack">
					<section className="opp-surface opp-details">
						<h2>What you’ll do</h2>
						<p>{item.about}</p>
						<dl className="opp-detail-facts">
							<div>
								<dt>Evidence you can produce</dt>
								<dd>
									{item.evidence} · {item.strength} evidence
								</dd>
							</div>
							<div>
								<dt>Counts toward</dt>
								<dd>{criteria.map((criterion) => criterion.contribution).join(" · ")}</dd>
							</div>
							<div>
								<dt>Estimated effort</dt>
								<dd>{effortLabel(item, match?.prep)}</dd>
							</div>
							<div>
								<dt>Participation</dt>
								<dd>
									{item.location} · {item.selectivity === "open" ? "Open participation" : "Selective"}
								</dd>
							</div>
							{item.lighter && (
								<div>
									<dt>Lighter option</dt>
									<dd>
										{item.lighter.title} · {hours(item.lighter.effort.weekly)}/week
									</dd>
								</div>
							)}
						</dl>
						{match && fits && (
							<p className="opp-meta">
								{openCriteria(match).length
									? "The full submission is needed to count toward these criteria."
									: "Your current criteria for this opportunity are already covered by logged evidence."}
							</p>
						)}
					</section>
					<section className="opp-surface opp-details">
						<h2>Eligibility</h2>
						{match ? (
							<ul className="opp-checks">
								{match.eligibility.map((row) => (
									<li key={row.label}>
										<span className={row.pass ? "pass" : "check"}>
											{row.pass ? (
												<Check size={15} aria-label="Meets requirement" />
											) : (
												<Minus size={15} aria-label="Needs verification" />
											)}
										</span>
										<strong>{row.label}</strong>
										<small>{row.detail}</small>
									</li>
								))}
							</ul>
						) : (
							<p>Review eligibility on the organizer’s page. FORK uses your goal and academic profile to assess personal fit.</p>
						)}
						{item.eligibility?.note && <p className="opp-meta">{item.eligibility.note}</p>}
					</section>
					<section className="opp-surface opp-details">
						<h2>Skills and evidence</h2>
						<div className="opp-table-wrap">
							<table className="opp-table">
								<thead>
									<tr>
										<th scope="col">Skill</th>
										<th scope="col">Required</th>
										{match && (
											<>
												<th scope="col">Your evidence</th>
												<th scope="col">Prep</th>
											</>
										)}
									</tr>
								</thead>
								<tbody>
									{required.map(([id, level]) => {
										const skill = match?.skills.find((candidate) => candidate.id === id);
										const evidence = skill?.entry;
										return (
											<tr key={id}>
												<th scope="row">{SKILLS[id].name}</th>
												<td>Level {level}</td>
												{skill && (
													<>
														<td>
															{evidence ? (
																<>
																	<strong>{skill.effective.toFixed(2)} weighted level</strong>
																	<small>
																		{EVIDENCE_SOURCE[evidence.source]}
																		{evidence.at ? ` · ${fullDate(evidence.at)}` : ""}
																	</small>
																	<small>
																		{evidence.level} × {skill.weight.toFixed(2)}
																	</small>
																</>
															) : (
																"No evidence yet"
															)}
														</td>
														<td>{skill.prep ? hours(skill.prep) : "Ready"}</td>
													</>
												)}
											</tr>
										);
									})}
								</tbody>
							</table>
						</div>
						<p className="opp-meta">Practise {item.exercises.map((id) => SKILLS[id].short).join(", ")}.</p>
					</section>
					<section className="opp-surface opp-details">
						<h2>Windows and source</h2>
						<ul className="opp-window-list">
							{cycles.length ? (
								cycles.map((cycle) => (
									<li key={cycle.opens}>
										<DateWindow item={item} cycle={cycle} />
									</li>
								))
							) : (
								<li>
									<DateWindow item={item} />
								</li>
							)}
						</ul>
						<SourceLine item={item} stale={match?.stale} />
						<p className="opp-meta">{item.demo ? item.source.name : "Confirm current dates and requirements with the organizer."}</p>
					</section>
				</div>
				{match && fits && (
					<aside className="opp-surface opp-details opp-breakdown">
						<h2>Why this fits</h2>
						<p>{match.why}</p>
						<div className="opp-score-grid">
							{SCORE_GUIDE.map(([key, label]) => (
								<div key={key}>
									<strong>{match[key].toFixed(2)}</strong>
									<span>{label}</span>
								</div>
							))}
						</div>
						{SCORE_GUIDE.map(([key, label, text]) => (
							<details key={key}>
								<summary>{label}</summary>
								<p>{text}</p>
							</details>
						))}
						<p className="opp-meta">Ranking score {match.rank.toFixed(2)} from goal fit × evidence value.</p>
						{match.mode !== "act" && match.reasons.length > 0 && (
							<ul className="opp-bullets">
								{match.reasons.map((reason) => (
									<li key={reason}>{reason}</li>
								))}
							</ul>
						)}
					</aside>
				)}
			</div>
		</>
	);
}
