import { useEffect, useId, useRef, type ReactNode } from "react";
import { Link } from "react-router";
import { ArrowUpRight, Bookmark, CalendarDays, Clock3, Target, X } from "lucide-react";
import Illustration from "@/components/fork/illustration";
import { Button } from "@/components/fork/ui";
import type { ForkIllustration } from "@/lib/fork-illustrations";
import { DOMAINS, SKILLS, type CycleDates, type Opportunity, type Skill } from "@/lib/opportunities/catalogue";
import {
	MODE_LABEL,
	dateLabel,
	dateRange,
	effortLabel,
	free,
	fullDate,
	hours,
	openCriteria,
	skillEvidence,
	sum,
	windowLabel,
	type Decision,
	type Match,
	type Mode,
	type Profile,
	type Week,
} from "@/lib/opportunities/radar";

export function ModeBadge({ mode }: { mode: Mode }) {
	return (
		<span className={`opp-mode ${mode}`}>
			<i aria-hidden />
			{MODE_LABEL[mode]}
		</span>
	);
}

export function SectionHeading({ title, detail, action }: { title: string; detail?: string; action?: ReactNode }) {
	return (
		<header className="opp-section-heading">
			<div>
				<h2>{title}</h2>
				{detail && <p>{detail}</p>}
			</div>
			{action}
		</header>
	);
}

export function Blank({ title, children }: { title: string; children?: ReactNode }) {
	return (
		<div className="opp-blank">
			<h3>{title}</h3>
			{children && <div>{children}</div>}
		</div>
	);
}

export function SourceLine({ item, stale }: { item: Opportunity; stale?: boolean }) {
	return (
		<p className="opp-source">
			{item.demo ? <span>Illustrative institute entry</span> : <span>Source checked {fullDate(item.source.checked)}</span>}
			{item.source.url && (
				<a href={item.source.url} target="_blank" rel="noreferrer">
					{item.source.name} <ArrowUpRight size={12} aria-hidden />
				</a>
			)}
			{stale && <span className="opp-stale">May be outdated</span>}
		</p>
	);
}

const CARD_ART: Record<Opportunity["type"], ForkIllustration> = {
	"Open-source programme": "branch",
	"Open-source project": "computation",
	"Coding competition": "practice",
	Hackathon: "prototype",
	"Institute project": "teammate",
	"Case competition": "inquiry",
	"Portfolio project": "prototype",
	"Design competition": "materials",
	"Virtual lab": "computation",
};

export function OpportunityArtwork({ type }: { type: Opportunity["type"] }) {
	return <Illustration name={CARD_ART[type]} className="opp-card-art" />;
}

export function Recommendation({ match, decision, to, actions }: { match: Match; decision?: Decision; to: string; actions: ReactNode }) {
	const { item, mode } = match;
	const criteria = openCriteria(match);
	const gaps = match.skills.filter((skill) => skill.prep > 0);
	return (
		<article className={`opp-recommendation ${mode}`}>
			<header className="opp-card-heading">
				<OpportunityArtwork type={item.type} />
				<div>
					<div className="opp-card-top">
						<ModeBadge mode={mode} />
						<span>{match.tier} fit</span>
					</div>
					<h3>
						<Link to={to}>
							{item.name} <ArrowUpRight size={14} aria-hidden />
						</Link>
					</h3>
					<p className="opp-meta">
						{item.type} · {item.location}
					</p>
				</div>
				{decision?.saved && <Bookmark size={14} className="opp-saved-icon" aria-label="Saved" />}
			</header>
			<ul className="opp-card-facts" aria-label="At a glance">
				{criteria.length > 0 && (
					<li className="opp-card-outcome">
						<Target size={15} aria-hidden />
						<span>{criteria.map((criterion) => criterion.contribution).join(" · ")}</span>
					</li>
				)}
				<li>
					<Clock3 size={15} aria-hidden />
					<span>{mode === "prepare" ? `${hours(match.prep)} prep` : effortLabel(item, match.prep)}</span>
				</li>
				<li>
					<CalendarDays size={15} aria-hidden />
					<span>
						{mode === "later" && match.reminder
							? `Revisit ${fullDate(match.reminder)}`
							: windowLabel(item, mode === "prepare" ? match.prepCycle : match.cycle)}
					</span>
				</li>
			</ul>
			<details className="opp-card-evidence">
				<summary>Why this fits{match.stale && <span className="opp-stale"> · May be outdated</span>}</summary>
				<p>{match.why}</p>
				{gaps.length > 0 && <p>Prep for {gaps.map((skill) => `${SKILLS[skill.id].short} (${hours(skill.prep)})`).join(", ")}.</p>}
				{mode === "prepare" && <p>Participation takes {effortLabel(item, 0)}.</p>}
				{mode === "later" && <p>{windowLabel(item, match.cycle)}</p>}
				<p>
					{item.evidence} · {item.id}
				</p>
				<SourceLine item={item} />
			</details>
			<div className="opp-actions">{actions}</div>
		</article>
	);
}

const PROJECT_SHORTCUTS = [
	["projects", "Projects", "prototype"],
	["institutional", "Institutional projects", "materials"],
	["professors", "Professors", "teammate"],
	["openings", "Internships & research", "branch"],
] as const;

export function ProjectShortcuts({ to }: { to: (collection: string) => string }) {
	return (
		<nav className="opp-surface opp-projects-jump" aria-labelledby="projects-jump-title">
			<h2 id="projects-jump-title">Projects &amp; faculty</h2>
			<ul>
				{PROJECT_SHORTCUTS.map(([collection, label, art]) => (
					<li key={collection}>
						<Link to={to(collection)}>
							<Illustration name={art} size={30} loading="lazy" />
							{label}
						</Link>
					</li>
				))}
			</ul>
		</nav>
	);
}

const LOAD_LABELS = {
	coursework: "Coursework",
	commitments: "Commitments",
	goal: "Goal work",
	opportunity: "Opportunities",
	added: "This opportunity",
	free: "Free",
};

export function WeekBar({ week, added = 0 }: { week: Week; added?: number }) {
	const pieces = {
		coursework: week.coursework,
		commitments: week.commitments,
		goal: sum(week.work.map((work) => work.minutes)),
		opportunity: Math.max(0, week.opportunity - added),
		added,
		free: free(week),
	};
	const values = Object.entries(pieces) as [keyof typeof LOAD_LABELS, number][];
	const denom = Math.max(1, week.budget, sum(values.map(([, value]) => value)));
	return (
		<div
			className={`opp-week-bar${week.exam ? " is-exam" : ""}`}
			role="img"
			aria-label={
				week.exam
					? week.exam.name
					: values
							.filter(([, value]) => value)
							.map(([key, value]) => `${LOAD_LABELS[key]} ${hours(value)}`)
							.join(", ") || "No hours planned"
			}
		>
			{!week.exam &&
				values
					.filter(([, value]) => value)
					.map(([key, value]) => (
						<i
							className={`opp-load-${key}`}
							key={key}
							style={{ width: `${(value / denom) * 100}%` }}
							title={`${LOAD_LABELS[key]} ${hours(value)}`}
						/>
					))}
		</div>
	);
}

export function LoadLegend({ withAdded = false }: { withAdded?: boolean }) {
	return (
		<ul className="opp-legend">
			{Object.entries(LOAD_LABELS)
				.filter(([key]) => withAdded || key !== "added")
				.map(([key, label]) => (
					<li key={key}>
						<i className={`opp-load-${key}`} />
						{label}
					</li>
				))}
		</ul>
	);
}

export function StudentContext({ profile, weeks, criteria }: { profile: Profile; weeks: Week[]; criteria: Match["criteria"] }) {
	const week = weeks[0];
	const goals = (Object.entries(profile.goals) as [Skill, { level: number; weight: number }][]).map(([id, goal]) => ({
		id,
		required: goal.level,
		evidence: skillEvidence(profile, id),
	}));
	const strengths = goals.filter((goal) => goal.evidence.effective >= goal.required).slice(0, 3);
	const gaps = goals
		.filter((goal) => goal.evidence.effective < goal.required)
		.sort((a, b) => b.required - b.evidence.effective - (a.required - a.evidence.effective))
		.slice(0, 3);
	return (
		<section className="opp-context opp-surface" aria-label="What FORK is using">
			<h2>Your context</h2>
			<div className="opp-person">
				<span aria-hidden>
					{profile.name
						.split(/\s+/)
						.map((name) => name[0])
						.slice(0, 2)
						.join("")}
				</span>
				<div>
					<strong>{profile.name}</strong>
					<p>{[profile.programme, profile.semester && `Semester ${profile.semester}`].filter(Boolean).join(" · ")}</p>
				</div>
			</div>
			<dl className="opp-context-facts">
				<div>
					<dt>Goal</dt>
					<dd>{profile.goal}</dd>
				</div>
			</dl>
			{week && (
				<div className="opp-context-budget">
					<div>
						<span>
							<Clock3 size={15} aria-hidden /> This week’s buffer
						</span>
						<strong>{hours(free(week))} free</strong>
					</div>
					<WeekBar week={week} />
					<p>
						{hours(profile.budget)} weekly study budget{week.exam ? ` · ${week.exam.name}` : ""}
					</p>
				</div>
			)}
			<details className="opp-context-details">
				<summary>Profile and skill evidence</summary>
				<div>
					<dl className="opp-context-facts">
						{profile.deadline && (
							<div>
								<dt>Target</dt>
								<dd>{fullDate(profile.deadline)}</dd>
							</div>
						)}
						<div>
							<dt>CPI</dt>
							<dd>{profile.cpi?.toFixed(2) ?? "No CPI recorded"}</dd>
						</div>
					</dl>
					{strengths.length > 0 && (
						<div className="opp-context-group">
							<h3>Strengths</h3>
							<ul className="opp-tags">
								{strengths.map(({ id }) => (
									<li key={id}>{SKILLS[id].short}</li>
								))}
							</ul>
						</div>
					)}
					{gaps.length > 0 && (
						<div className="opp-context-group">
							<h3>Skill gaps</h3>
							<ul className="opp-tags">
								{gaps.map(({ id }) => (
									<li key={id}>{SKILLS[id].short}</li>
								))}
							</ul>
						</div>
					)}
					{criteria.length > 0 && (
						<div className="opp-context-group">
							<h3>{profile.demo ? "Mastery criteria" : "Opportunity evidence"}</h3>
							<ul className="opp-context-criteria">
								{criteria.map((criterion) => (
									<li key={criterion.id}>
										<span>{criterion.label}</span>
										<b>
											{Math.min(criterion.done, criterion.target)}/{criterion.target}
										</b>
									</li>
								))}
							</ul>
						</div>
					)}
					{profile.exams.some((exam) => exam.end >= profile.today) && (
						<div className="opp-context-group">
							<h3>Upcoming exams</h3>
							<ul className="opp-context-criteria">
								{profile.exams
									.filter((exam) => exam.end >= profile.today)
									.slice(0, 2)
									.map((exam) => (
										<li key={exam.start}>
											<span>{exam.name}</span>
											<b>
												{dateLabel(exam.start)} – {dateLabel(exam.end)}
											</b>
										</li>
									))}
							</ul>
						</div>
					)}
					{!profile.demo && (
						<Link to="/mastery" className="opp-text-link">
							View My Growth <ArrowUpRight size={12} aria-hidden />
						</Link>
					)}
				</div>
			</details>
		</section>
	);
}

export function OpportunityModal({
	title,
	wide,
	onClose,
	children,
}: {
	title: string;
	wide?: boolean;
	onClose: () => void;
	children: ReactNode;
}) {
	const ref = useRef<HTMLDialogElement>(null);
	const heading = useRef<HTMLHeadingElement>(null);
	const id = useId();
	useEffect(() => {
		const dialog = ref.current;
		if (dialog && !dialog.open) dialog.showModal();
		heading.current?.focus();
	}, []);
	const close = () => {
		ref.current?.close();
		onClose();
	};
	return (
		<dialog
			ref={ref}
			aria-labelledby={id}
			className={`opp-modal${wide ? " is-wide" : ""}`}
			onCancel={(event) => {
				event.preventDefault();
				close();
			}}
			onClick={(event) => {
				if (event.target === ref.current) close();
			}}
		>
			<div className="opp-modal-inner">
				<header>
					<h2 ref={heading} tabIndex={-1} id={id}>
						{title}
					</h2>
					<Button variant="ghost" size="sm" className="opp-icon-button" onClick={close} aria-label="Close dialog">
						<X size={18} aria-hidden />
					</Button>
				</header>
				<div className="opp-modal-body">{children}</div>
			</div>
		</dialog>
	);
}

export function DateWindow({ item, cycle }: { item: Opportunity; cycle?: CycleDates & { confidence: "confirmed" | "estimated" | "ongoing" } }) {
	return (
		<>
			<strong>{windowLabel(item, cycle)}</strong>
			{cycle?.confidence === "confirmed" && (
				<small>
					{dateRange(cycle.starts, cycle.ends)} participation{item.demo ? " · demo dates" : ""}
				</small>
			)}
		</>
	);
}

export function DomainLabel({ item }: { item: Opportunity }) {
	return (
		<>
			{DOMAINS[item.domain]} · {item.type} · {item.location}
		</>
	);
}
