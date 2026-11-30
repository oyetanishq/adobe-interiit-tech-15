import { Link } from "react-router";
import { ArrowUpRight, Bell, Bookmark, CalendarCheck, CircleOff } from "lucide-react";
import { Button, ButtonLink } from "@/components/fork/ui";
import type { Opportunity } from "@/lib/opportunities/catalogue";
import type { OpportunityState } from "@/lib/opportunities/decisions";
import { readinessAfter } from "@/lib/opportunities/preview";
import {
	dateLabel,
	dateRange,
	free,
	fullDate,
	hours,
	OUTCOMES,
	type Decision,
	type Milestone,
	type Profile,
	type Week,
} from "@/lib/opportunities/radar";
import { LoadLegend, SectionHeading, WeekBar } from "./parts";

type Entry = { item: Opportunity; decision: Decision };
const GROUPS = [
	["saved", "Saved", "Save an opportunity to track it on the timeline.", "Unsave", Bookmark],
	["reminder", "Reminders", "Opportunities you defer resurface on their reminder date.", "Remove reminder", Bell],
	["dismissed", "Dismissed", "Dismiss a card to make room for a different recommendation.", "Restore", CircleOff],
] as const;

export default function OpportunityPlan({
	items,
	model,
	profile,
	weeks,
	to,
	restore,
	complete,
	outcome,
}: {
	items: Opportunity[];
	model: OpportunityState;
	profile?: Profile;
	weeks: Week[];
	to: (id: string) => string;
	restore: (id: string, kind: (typeof GROUPS)[number][0]) => void;
	complete: (id: string) => void;
	outcome: (id: string) => void;
}) {
	const entries: Entry[] = items.flatMap((item) => (model.decisions[item.id] ? [{ item, decision: model.decisions[item.id] }] : []));
	const milestones = entries
		.flatMap((entry) =>
			(["prep", "participation"] as const).flatMap((kind) =>
				entry.decision[kind] ? [{ ...entry, kind, plan: entry.decision[kind] }] : [],
			),
		)
		.sort((a, b) => a.plan!.start.localeCompare(b.plan!.start));
	const finish =
		profile &&
		readinessAfter(
			profile,
			milestones.flatMap(({ plan }) => plan?.shifts ?? []),
		);
	return (
		<section className="opp-stack">
			<SectionHeading
				title="Your opportunity plan"
				detail={
					profile?.demo
						? "Milestones and decisions for this demo student."
						: "Opportunity milestones and decisions are saved on this device."
				}
				action={
					!profile?.demo && (
						<ButtonLink to="/journey" size="sm" variant="secondary">
							My Journey <ArrowUpRight size={13} aria-hidden />
						</ButtonLink>
					)
				}
			/>
			<div className="opp-grid">
				<div className="opp-stack">
					<section className="opp-surface opp-planned">
						<h3>
							<CalendarCheck size={18} aria-hidden /> In your roadmap
						</h3>
						{milestones.length ? (
							<ul>
								{milestones.map(({ item, decision, kind, plan }) => (
									<MilestoneRow
										key={`${item.id}-${kind}`}
										item={item}
										plan={plan!}
										kind={kind}
										decision={decision}
										to={to(item.id)}
										complete={profile ? () => complete(item.id) : undefined}
										outcome={profile ? () => outcome(item.id) : undefined}
									/>
								))}
							</ul>
						) : (
							<p>Plan an opportunity or add prep to see its dates and tasks here.</p>
						)}
					</section>
					{weeks.length > 0 && (
						<section className="opp-surface opp-plan-weeks">
							<div className="opp-plan-title">
								<h3>Next 8 weeks</h3>
								{finish && <small>Goal readiness {fullDate(finish)}</small>}
							</div>
							{weeks.slice(0, 8).map((week) => (
								<div className="opp-plan-week" key={week.date}>
									<span>{dateLabel(week.date)}</span>
									<WeekBar week={week} />
									<b>{week.exam ? "Exams" : `${hours(free(week))} free`}</b>
								</div>
							))}
							<LoadLegend />
						</section>
					)}
					<section className="opp-surface opp-change-log">
						<h3>Roadmap changes log</h3>
						{model.log.length ? (
							<ol>
								{model.log.map((change) => (
									<li key={change.id}>
										<div>
											<strong>{change.title}</strong>
											<time dateTime={change.date}>{fullDate(change.date)}</time>
										</div>
										<p>{change.reason}</p>
									</li>
								))}
							</ol>
						) : (
							<p>Planned work, deferrals and outcomes will appear here.</p>
						)}
					</section>
				</div>
				<aside className="opp-stack" aria-label="Your decisions">
					{GROUPS.map(([kind, title, empty, action, Icon]) => {
						const group = entries.filter(({ decision }) => decision[kind]);
						return (
							<section className="opp-surface opp-decisions" key={kind}>
								<h3>
									<Icon size={17} aria-hidden /> {title}
								</h3>
								{group.length ? (
									<ul>
										{group.map(({ item, decision }) => (
											<li key={item.id}>
												<div>
													<Link to={to(item.id)}>{item.name}</Link>
													{kind === "reminder" && decision.reminder && (
														<small>
															{fullDate(decision.reminder)}
															{profile && decision.reminder <= profile.today ? " · Due" : ""}
														</small>
													)}
													{kind === "dismissed" && decision.dismissed && (
														<small>{fullDate(decision.dismissed.at)}</small>
													)}
												</div>
												<Button
													size="sm"
													variant="ghost"
													onClick={() => restore(item.id, kind)}
													aria-label={`${action} ${item.name}`}
												>
													{action}
												</Button>
											</li>
										))}
									</ul>
								) : (
									<p>{empty}</p>
								)}
							</section>
						);
					})}
				</aside>
			</div>
		</section>
	);
}

function MilestoneRow({
	item,
	plan,
	kind,
	decision,
	to,
	complete,
	outcome,
}: {
	item: Opportunity;
	plan: Milestone;
	kind: "prep" | "participation";
	decision: Decision;
	to: string;
	complete?: () => void;
	outcome?: () => void;
}) {
	return (
		<li className="opp-milestone">
			<div className="opp-milestone-main">
				<div>
					<p className="opp-meta">{kind === "prep" ? (plan.completed ? "Prep complete" : "Preparation") : "Milestone"}</p>
					<h4>
						<Link to={to}>{plan.name}</Link>
					</h4>
					<p>
						{dateRange(plan.start, plan.end)}
						{decision.outcome && kind === "participation" ? ` · ${OUTCOMES[decision.outcome.status]}` : ""}
					</p>
				</div>
				{kind === "prep" && !plan.completed && complete && (
					<Button size="sm" variant="secondary" onClick={complete}>
						Mark prep complete
					</Button>
				)}
				{kind === "participation" && outcome && (
					<Button size="sm" variant="secondary" onClick={outcome}>
						{decision.outcome ? "Edit outcome" : "Log outcome"}
					</Button>
				)}
			</div>
			{decision.outcome?.link && kind === "participation" && (
				<a className="opp-text-link" href={decision.outcome.link} target="_blank" rel="noreferrer">
					Evidence link <ArrowUpRight size={12} aria-hidden />
				</a>
			)}
			<details>
				<summary>Prep and weekly schedule</summary>
				{plan.tasks?.length ? (
					<ul className="opp-bullets">
						{plan.tasks.map((task) => (
							<li key={task.title}>
								{task.title} · {hours(task.minutes)}
							</li>
						))}
					</ul>
				) : null}
				<ul className="opp-milestone-allocations">
					{plan.weeks.map((week) => (
						<li key={week.date}>
							<time dateTime={week.date}>{dateLabel(week.date)}</time> {week.prep ? `${hours(week.prep)} prep` : ""}
							{week.prep && week.participation ? " · " : ""}
							{week.participation ? `${hours(week.participation)} participation` : ""}
						</li>
					))}
				</ul>
				{plan.lighter && <p className="opp-meta">Lighter option for {item.name}.</p>}
			</details>
		</li>
	);
}

export function JourneyMilestones({ decisions }: { decisions: Decision[] }) {
	const plans = decisions
		.flatMap((decision) => [decision.prep, decision.participation].filter((plan) => !!plan))
		.sort((a, b) => a.start.localeCompare(b.start));
	if (!plans.length) return null;
	return (
		<details className="opp-journey-milestones">
			<summary>Opportunity milestones</summary>
			<ul>
				{plans.map((plan) => (
					<li key={`${plan.name}-${plan.start}`}>
						<strong>{plan.name}</strong>
						<span>{dateRange(plan.start, plan.end)}</span>
					</li>
				))}
			</ul>
			<Link to="/opportunities?tab=plan" className="opp-text-link">
				View your opportunity plan <ArrowUpRight size={13} aria-hidden />
			</Link>
		</details>
	);
}
