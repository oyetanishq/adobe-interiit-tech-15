/**
 * The For you tab, after the template's recommendations: up to three catalogue items picked from the student's own
 * fit scores (api/opportunity_fit.py), an "act now" one first and then other kinds. Each card shows the goal-fit
 * percentage, what to do now, the effort and window, and a "Why this fits you" with the sentences behind the
 * score. A title opens the shared drawer, which has the full breakdown.
 */
import { ArrowUpRight, Bookmark, CalendarDays, Clock3, Gauge } from "lucide-react";
import Illustration from "@/components/fork/illustration";
import { Button } from "@/components/fork/ui";
import { CARD_ART, effortLabel, percent, recommend, windowLabel, type OpportunitiesState } from "@/lib/opportunity-view";
import { ModeBadge, SourceLine } from "./shared";

export default function ForYou({
	state,
	onOpen,
	onCatalogue,
}: {
	state: OpportunitiesState;
	onOpen: (id: string) => void;
	onCatalogue: () => void;
}) {
	const { data, error, busy, toggleSaved } = state;
	const items = data?.items ?? [];
	const picks = recommend(items);
	const scored = items.some((item) => item.match);
	const goalLabel = data?.goal_domain ? data.domains[data.goal_domain] : null;

	return (
		<section className="opp-stack" aria-labelledby="opp-for-you-title">
			<header className="opp-section-heading">
				<div>
					<h2 id="opp-for-you-title">For you now</h2>
					<p>{goalLabel ? `Picked for your ${goalLabel.toLowerCase()} goal from your skills, record and plan.` : "Picked from your goal, skills and plan."}</p>
				</div>
			</header>

			{error && <p className="opp-meta" role="alert">{error}</p>}
			{!data && !error && <p className="opp-meta">Working out what fits you…</p>}

			{data &&
				(picks.length ? (
					<>
						<ul className="opp-recommendations">
							{picks.map((item) => {
								const match = item.match!;
								return (
									<li key={item.id} className={`opp-recommendation ${match.mode}`}>
										<header className="opp-card-heading">
											<Illustration name={CARD_ART[item.type] ?? "computation"} className="opp-card-art" />
											<div>
												<div className="opp-card-top">
													<ModeBadge mode={match.mode} />
													<span className="opp-fit-chip">
														<Gauge size={13} aria-hidden /> {percent(match.fit)} goal fit
													</span>
												</div>
												<h3>
													<button type="button" className="opp-catalogue-open" onClick={() => onOpen(item.id)} aria-haspopup="dialog">
														{item.name} <ArrowUpRight size={14} aria-hidden />
													</button>
												</h3>
												<p className="opp-meta">
													{item.type} · {item.location}
												</p>
											</div>
											<Button
												size="sm"
												variant={item.saved ? "secondary" : "ghost"}
												aria-pressed={item.saved}
												aria-label={`${item.saved ? "Unsave" : "Save"} ${item.name}`}
												className="opp-bookmark"
												disabled={busy === item.id}
												onClick={() => toggleSaved(item)}
											>
												<Bookmark size={18} fill={item.saved ? "currentColor" : "none"} aria-hidden />
											</Button>
										</header>
										<ul className="opp-card-facts" aria-label="At a glance">
											<li>
												<Clock3 size={15} aria-hidden />
												<span>{effortLabel(item.effort)}</span>
											</li>
											<li>
												<CalendarDays size={15} aria-hidden />
												<span>{windowLabel(item.window)}</span>
											</li>
											{match.readiness !== null && (
												<li>
													<Gauge size={15} aria-hidden />
													<span>{percent(match.readiness)} ready</span>
												</li>
											)}
										</ul>
										<details className="opp-card-evidence">
											<summary>
												Why this fits you{match.stale && <span className="opp-stale"> · May be outdated</span>}
											</summary>
											<p>{match.why}</p>
											{match.reasons.length > 0 && (
												<ul className="opp-bullets">
													{match.reasons.map((reason) => (
														<li key={reason}>{reason}</li>
													))}
												</ul>
											)}
											<SourceLine item={item} />
										</details>
									</li>
								);
							})}
						</ul>
						<details className="opp-ranking">
							<summary>How these were chosen</summary>
							<p>
								Each of the {items.length} catalogue entries is scored against your goal: how much of what's left it works on, how
								much of the skill it asks for you have shown, whether your plan has the time, and whether your record meets its
								rules. Only entries you're eligible for that build something still left are shown. One you can act on now comes
								first, then the best fits of other kinds.
							</p>
						</details>
					</>
				) : (
					<div className="opp-blank">
						<h3>{!scored ? "Set your goal first" : goalLabel ? "Nothing to suggest right now" : "No entries for your goal yet"}</h3>
						<div>
							<p>
								{!scored
									? "Suggestions use your roadmap goal and academic record. Once both are in, the best fits appear here."
									: goalLabel
										? "New suggestions appear as your skills, the windows and your free time change."
										: "The catalogue has no entries for your goal yet. Browse everything on offer instead."}
							</p>
							<Button size="sm" variant="secondary" onClick={onCatalogue}>
								Browse the catalogue
							</Button>
						</div>
					</div>
				))}
		</section>
	);
}
