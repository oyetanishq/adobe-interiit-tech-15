/**
 * The dashboard's small pieces, ported from template/fork-react/dashboard.js: its stroke icons, buttons,
 * progress bar, timeline markers, the week's day strip and the weekly topic list. Styled by
 * styles/dashboard.css.
 */
import type { ButtonHTMLAttributes, ReactNode } from "react";
import { Link } from "react-router";
import RewardedBuddy from "@/components/fork/rewarded-buddy";
import { buddySrc, type Pose } from "@/lib/buddy";
import { useMyBuddy } from "@/lib/use-my-buddy";
import { weekdayName, type ActivityStatus, type Assessment, type Streak } from "@/lib/dashboard";

const ICONS = {
	arrow: <path d="M4 12h15m-6-6 6 6-6 6" />,
	up: <path d="M6 18 18 6M7 6h11v11" />,
	chevron: <path d="m9 6 6 6-6 6" />,
	check: <path d="m5 12 4 4 10-10" />,
	close: <path d="m6 6 12 12M18 6 6 18" />,
	minus: <path d="M6 12h12" />,
	clock: (
		<>
			<circle cx="12" cy="12" r="8.5" />
			<path d="M12 7v5l3 2" />
		</>
	),
	calendar: (
		<>
			<rect x="4" y="6" width="16" height="14" rx="3" />
			<path d="M8 4v4m8-4v4M4 11h16" />
		</>
	),
	flame: (
		<>
			<path d="M12 3c1 4 7 6 7 12a7 7 0 0 1-14 0c0-3 1.6-4.8 3.6-6.5-.1 2 .9 3.2 2 3.5C12.4 9.7 12.6 6 12 3Z" />
			<path d="M12 21a3 3 0 0 1-3-3c0-1.5 1-2.8 3-4 2 1.2 3 2.5 3 4a3 3 0 0 1-3 3Z" />
		</>
	),
	sprout: <path d="M12 21v-7m0 0C6 14 3 10 3 6c5 0 9 2 9 8Zm0 1c0-5 4-8 9-8 0 4-3 8-9 8Z" />,
	shield: (
		<>
			<path d="M12 3 4.5 6v5c0 4.5 2.9 7.7 7.5 10 4.6-2.3 7.5-5.5 7.5-10V6L12 3Z" />
			<path d="m9 11.5 2.2 2.2 3.8-4" />
		</>
	),
	spark: <path d="M12 3c0 5-4 9-9 9 5 0 9 4 9 9 0-5 4-9 9-9-5 0-9-4-9-9Z" />,
	moon: (
		<>
			<path d="M19.5 15A8 8 0 0 1 9 4.5 8 8 0 1 0 19.5 15Z" />
			<path d="M17 4v6m-3-3h6" />
		</>
	),
	time: <path d="M5 8h13m-5-5 5 5-5 5M19 16H6m5 5-5-5 5-5" />,
	book: <path d="M12 6c-3-2-6-2-9-1v14c3-1 6-1 9 1 3-2 6-2 9-1V5c-3-1-6-1-9 1Zm0 0v14" />,
	chart: <path d="M4 5v14h16M8 15v-3m4 3V9m4 6V6" />,
	info: (
		<>
			<circle cx="12" cy="12" r="8.5" />
			<path d="M12 11v5m0-8h.01" />
		</>
	),
};
export type IconName = keyof typeof ICONS;

export function Icon({ name, size = 17 }: { name: IconName; size?: number }) {
	return (
		<svg className="dash-icon" aria-hidden width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round">
			{ICONS[name]}
		</svg>
	);
}

export type Kind = "primary" | "secondary" | "text" | "quiet" | "chip" | "icon-button";

/** dashboard.js action(): a pill button with an optional trailing icon */
export function DashButton({ kind = "text", arrow, children, ...rest }: { kind?: Kind; arrow?: IconName; children: ReactNode } & ButtonHTMLAttributes<HTMLButtonElement>) {
	return (
		<button type="button" className={`dash-button dash-${kind}`} {...rest}>
			{children}
			{arrow && <Icon name={arrow} />}
		</button>
	);
}

/** dashboard.js link(): the same pill, going to another page */
export function DashLink({ to, kind = "text", arrow = "up", children, onClick }: { to: string; kind?: Kind; arrow?: IconName | null; children: ReactNode; onClick?: () => void }) {
	return (
		<Link to={to} className={`dash-button dash-${kind}`} onClick={onClick}>
			{children}
			{arrow && <Icon name={arrow} />}
		</Link>
	);
}

export function Bar({ value, max, label }: { value: number; max: number; label: string }) {
	return (
		<div className="dash-progress" role="progressbar" aria-label={label} aria-valuemin={0} aria-valuemax={max || 1} aria-valuenow={value}>
			<i style={{ "--dash-progress": `${max ? (value / max) * 100 : 0}%` } as React.CSSProperties} />
		</div>
	);
}

export type MarkerState = ActivityStatus | "review";
export function Marker({ status }: { status: MarkerState }) {
	const inner: Partial<Record<MarkerState, ReactNode>> = {
		done: <Icon name="check" size={13} />,
		verified: <Icon name="shield" size={14} />,
		partial: <i />,
		moved: <Icon name="time" size={13} />,
		skipped: <Icon name="minus" size={13} />,
		review: <Icon name="info" size={14} />,
		next: <i />,
	};
	return (
		<span className={`dash-marker is-${status}`} aria-hidden>
			{inner[status]}
		</span>
	);
}

/** The student's buddy as `img.fork-mascot` (companion.js mascot.render) */
/** `dressed`: wearing the student's Streak Rewards (components/fork/rewarded-buddy.tsx) */
export function Mascot({ pose, className = "", dressed = false }: { pose: Pose; className?: string; dressed?: boolean }) {
	const animal = useMyBuddy();
	if (dressed) return <RewardedBuddy pose={pose} animal={animal} className={className} />;
	return <img src={buddySrc(pose, animal)} className={`fork-mascot ${className}`} alt="" width={144} height={144} decoding="async" />;
}

const DAY_LABELS: Record<string, string> = { learned: "Learning recorded", grace: "Grace day", repair: "Streak repaired", shield: "Covered by a Streak Shield", today: "Today", future: "Upcoming", empty: "No learning recorded" };

/** dashboard.js weekDays(): Monday to Sunday, each marked learned, protected, today, upcoming or empty */
export function WeekDays({ streak, today }: { streak: Streak; today: string }) {
	const mark: Record<string, ReactNode> = {
		learned: <Icon name="check" size={13} />,
		grace: <Icon name="sprout" size={13} />,
		repair: <Icon name="shield" size={13} />,
		shield: <Icon name="shield" size={13} />,
		today: <i />,
		future: <i />,
		empty: <Icon name="minus" size={12} />,
	};
	return (
		<ul className="dash-week-days" aria-label="Learning activity this week">
			{streak.days.map(({ key, state, reflected }) => {
				const label = `${weekdayName(key)}, ${DAY_LABELS[state]}${reflected ? ", checked in" : ""}`;
				return (
					<li key={key} className={`is-${state}`} title={label}>
						<span className="dash-day-name" aria-hidden>
							{weekdayName(key).slice(0, 1)}
						</span>
						<span className="dash-day-state" role="img" aria-label={label} aria-current={key === today ? "date" : undefined}>
							{mark[state]}
						</span>
					</li>
				);
			})}
		</ul>
	);
}

/** dashboard.js weeklyTopics(): each topic checked, needing review, next up or not checked */
export function WeeklyTopics({ assessment, onResult }: { assessment: Assessment; onResult?: (id: string) => void }) {
	return (
		<ol className="dash-timeline dash-topics" aria-label="Weekly check topics">
			{assessment.topics.map((topic) => {
				const r = topic.result;
				const kind = r ? (r.correct === r.total ? "done" : "review") : topic.id === assessment.open ? "next" : "upcoming";
				const state = { done: "Checked", review: "Needs review", next: "Next up", upcoming: "Not checked" }[kind];
				return (
					<li key={topic.id} className={`dash-task is-${kind}`}>
						<Marker status={kind} />
						<div className="dash-topic-row">
							<strong>
								{topic.name}
								{topic.recheck && <small className="dash-task-state"> · Re-check, one question</small>}
							</strong>
							{onResult && r ? (
								<DashButton kind="quiet" arrow="chevron" aria-label={`Review ${topic.name}`} onClick={() => onResult(topic.id)}>
									{state}
								</DashButton>
							) : (
								<span className="dash-task-state">{state}</span>
							)}
						</div>
					</li>
				);
			})}
		</ol>
	);
}
