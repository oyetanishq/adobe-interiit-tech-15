/**
 * Student dashboard: template/fork-react's `today` screen (dashboard.js), on our roadmap. A greeting with
 * the learning streak, the next best step (an evening check-in after 5 pm), today's plan, this week with
 * its learning check, the check-in and plan bands, and the dialogs behind them (./panels). The demo clock
 * sits at the bottom, where the template keeps "Continue setting up FORK".
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router";
import { CalmObject } from "@/components/calm";
import RewardedBuddy from "@/components/fork/rewarded-buddy";
import type { User } from "@/lib/api";
import { learnApi, type UpdatePreview } from "@/lib/learn";
import { toast } from "@/lib/toast";
import { useAuthStore } from "@/store/auth";
import { dashboardApi, duration, formatDate, MILESTONES, STATUSES, type Activity, type DashboardView } from "@/lib/dashboard";
import { buildSkillTintMap, CLASS_TINT, dashboardVars, skillKeyForRoadmap, type SubtleTint } from "@/lib/task-colors";
import { protectedStreak, recordStreakRewards, REWARD_ART, rewardBalance, type RewardState } from "@/lib/streak-rewards";
import { useMyBuddy } from "@/lib/use-my-buddy";
import { useStreakRewards } from "@/lib/use-streak-rewards";
import DashPanel, { NextButton, type Mode } from "./panels";
import { Bar, DashButton, DashLink, Icon, Marker, WeekDays, WeeklyTopics } from "./parts";
import StreakRewards from "./streak-rewards";
import "@/styles/streak-rewards.css";

const message = (e: unknown) => (e instanceof Error ? e.message : "Something went wrong");

export default function Home() {
	const user = useAuthStore((s) => s.user);
	return <Dashboard key={user?.id} user={user} />;
}

function Dashboard({ user }: { user: User | null }) {
	const navigate = useNavigate();
	const [view, setView] = useState<DashboardView | null>(null);
	const [update, setUpdate] = useState<UpdatePreview | null>(null);
	const [error, setError] = useState<string | null>(null);
	// "/?check=<module>" (from the Roadmap page or onboarding's first step) opens that module's short check
	const [mode, setMode] = useState<Mode | null>(() => {
		const id = new URLSearchParams(window.location.search).get("check");
		return id ? { mode: "check", id } : null;
	});
	const [busy, setBusy] = useState(false);
	const [showRewards, setShowRewards] = useState(false);
	const streakButton = useRef<HTMLButtonElement>(null);
	const streakPanel = useRef<HTMLElement>(null);
	const { state: rewards, write: writeRewards } = useStreakRewards(user?.id);

	const reload = useCallback(async () => {
		const [v, u] = await Promise.all([dashboardApi.get(), learnApi.updatePreview().catch(() => null)]);
		setView(v);
		setUpdate(u);
		setError(null);
		return v;
	}, []);

	useEffect(() => {
		let live = true;
		Promise.all([dashboardApi.get(), learnApi.updatePreview().catch(() => null)]).then(
			([v, u]) => {
				if (!live) return;
				setView(v);
				setUpdate(u);
			},
			(e) => live && setError(message(e)),
		);
		const onChange = () => void reload().catch(() => undefined);
		window.addEventListener("plan-changed", onChange);
		return () => {
			live = false;
			window.removeEventListener("plan-changed", onChange);
		};
	}, [reload]);

	// dashboard.js celebrate(): a toast and a pulse on the streak button at 3, 7, 14, 30, 60 and 100 days
	const count = view?.streak.learning ?? 0;
	const milestone = Boolean(view?.streak.learned_today && MILESTONES.includes(count) && !view.celebrated.includes(count));
	useEffect(() => {
		if (!milestone) return;
		toast(`${count} learning days in a row. Well done!`);
		void dashboardApi.celebrated(count);
	}, [milestone, count]);

	useEffect(() => {
		if (view) void writeRewards((previous) => recordStreakRewards(previous, view));
	}, [view, writeRewards]);

	const act = async (fn: () => Promise<unknown>, done?: string) => {
		setBusy(true);
		try {
			await fn();
			await reload();
			window.dispatchEvent(new Event("calendar-changed"));
			if (done) toast(done);
		} catch (e) {
			toast(message(e));
		} finally {
			setBusy(false);
		}
	};

	const quickComplete = (task: Activity) => {
		if (task.status === "done" && task.kind === "semester") {
			void act(() => dashboardApi.outcome(task.id, "upcoming"), "Activity reopened.");
			return;
		}
		if (task.status === "done" || task.status === "verified" || task.status === "moved" || task.status === "skipped") return;
		if (task.kind === "extra") {
			if (task.route) navigate(task.route);
			else open({ mode: "task", id: task.id });
			return;
		}
		if (task.check) {
			open({ mode: "check", id: task.id });
			return;
		}
		void act(() => dashboardApi.outcome(task.id, "done"), "Activity completed.");
	};

	if (!view)
		return (
			<div id="fork-dashboard" className="dash-ui">
				{error ? <p className="dash-message">{error}</p> : <p className="dash-helper">Loading your day…</p>}
			</div>
		);

	const hour = Number(view.now.slice(11, 13));
	const phase = view.record ? "closed" : hour >= 17 ? "evening" : hour >= 12 ? "afternoon" : "morning";
	const open = (m: Mode) => setMode(m);
	const name = user?.name.split(" ")[0] ?? "";
	const hello = hour >= 17 ? "Good evening" : hour >= 12 ? "Good afternoon" : "Good morning";
	const wallet = recordStreakRewards(rewards, view);
	const displayedStreak = protectedStreak(wallet, view.streak, view.today);
	const streakView = { ...view, streak: displayedStreak };
	const displayedCount = displayedStreak.learning;

	const placeStreak = () => {
		const r = streakButton.current?.getBoundingClientRect();
		if (!r || !streakPanel.current) return;
		streakPanel.current.style.setProperty("--dash-streak-top", `${Math.max(8, r.bottom + 8)}px`);
		streakPanel.current.style.setProperty("--dash-streak-right", `${Math.max(10, document.documentElement.clientWidth - r.right)}px`);
	};

	return (
		<div id="fork-dashboard" className="dash-ui" data-phase={phase} data-day={view.today}>
			<header className="dash-header">
				<div>
					<p className="dash-kicker dash-date">
						<time dateTime={view.today}>{formatDate(view.today, { weekday: "long", day: "numeric", month: "long" })}</time>
					</p>
					<h1 id="dash-heading" tabIndex={-1}>
						{hello}, {name}.
					</h1>
				</div>
				<button
					ref={streakButton}
					type="button"
					className={`dash-streak-button${milestone ? " is-milestone" : ""}`}
					id="dash-streak-button"
					popoverTarget="dash-streak"
					onClick={placeStreak}
					aria-label={displayedCount ? `${displayedCount}-day learning streak` : "Learning streak"}
				>
					<Icon name="flame" size={17} />
					<span>{displayedCount ? `${displayedCount}-day streak` : "Learning streak"}</span>
					<Icon name="chevron" size={13} />
				</button>
				<section ref={streakPanel} className="dash-streak-popover" id="dash-streak" popover="auto" aria-label="Learning streak details">
					<StreakBody view={streakView} rewards={wallet} onRewards={() => setShowRewards(true)}
						onProtect={(kind) => void act(() => dashboardApi.streak(kind), kind === "grace" ? "Grace day applied." : "Learning streak repaired.")} />
				</section>
			</header>

			<Hero view={view} phase={phase} open={open} />

			<div className="dash-grid">
				<TodayPlan view={view} open={open} busy={busy} onQuickComplete={quickComplete} />
				<ThisWeek view={streakView} open={open} />
			</div>

			{phase !== "evening" && phase !== "closed" && (
				<section className="dash-band dash-reflection" aria-labelledby="dash-reflection-title">
					<span className="dash-band-icon">
						<Icon name={view.record ? "check" : "moon"} size={21} />
					</span>
					<div>
						<h2 id="dash-reflection-title">{view.record ? "Today’s reflection is saved" : "Evening check-in"}</h2>
						<p>{view.record ? "Review your answers or make room in tomorrow’s plan." : "Review what you finished and tell FORK how learning felt."}</p>
					</div>
					<DashButton kind="secondary" arrow="arrow" onClick={() => open({ mode: "checkin" })}>
						{view.record ? "Review reflection" : "Check in"}
					</DashButton>
				</section>
			)}

			<PlanBand view={view} open={open} />

			{update?.changed && (
				<section className="dash-band dash-plan-band" aria-labelledby="dash-update-title">
					<span className="dash-band-icon">
						<Icon name="chart" size={21} />
					</span>
					<div>
						<h2 id="dash-update-title">Your recent results change your roadmap</h2>
						<p>
							{update.new_scores ? `${update.new_scores} new result${update.new_scores > 1 ? "s" : ""} since this version. ` : "Your progress changed since this version. "}
							With them you’d finish on {formatDate(update.proposed.finish_date ?? view.today, { day: "numeric", month: "short" })}, with {update.proposed.goal_hours}h of goal work ({update.current.goal_hours}h now).
						</p>
					</div>
					<div className="dash-actions">
						<DashButton kind="secondary" arrow="chevron" disabled={busy} onClick={() => void act(() => learnApi.applyUpdate(), "Roadmap updated.")}>
							Update my roadmap
						</DashButton>
					</div>
				</section>
			)}

			<details className="dash-setup">
				<summary>Demo clock · {formatDate(view.today, { weekday: "short", day: "numeric", month: "short", year: "numeric" })}</summary>
				<p className="dash-helper">Move your day forward to see missed work, streaks and weekly checks change.</p>
				<div className="dash-actions" style={{ marginTop: 8 }}>
					<DashButton kind="secondary" disabled={busy} onClick={() => void act(() => learnApi.advanceClock(1))}>
						Next day
					</DashButton>
					<DashButton kind="secondary" disabled={busy} onClick={() => void act(() => learnApi.advanceClock(7))}>
						+7 days
					</DashButton>
					<DashButton disabled={busy} onClick={() => void act(() => learnApi.resetClock())}>
						Back to the start
					</DashButton>
				</div>
			</details>

			<DashPanel
				view={view}
				mode={mode}
				open={open}
				close={() => {
					setMode(null);
					if (window.location.search.includes("check=")) window.history.replaceState(window.history.state, "", "/");
				}}
				reload={reload}
			/>
			{showRewards && user && <StreakRewards view={view} userId={user.id} onClose={() => { setShowRewards(false); streakButton.current?.focus(); }} />}
		</div>
	);
}

function StreakBody({ view, rewards, onProtect, onRewards }: {
	view: DashboardView; rewards: RewardState; onProtect: (kind: "grace" | "repair") => void; onRewards: () => void;
}) {
	const { learning, reflection, grace, repair } = view.streak;
	const shielded = (day: string | null) => day !== null && rewards.shielded.includes(day);
	const line = (kind: "grace" | "repair", item: typeof grace, heading: string, icon: "sprout" | "shield", allowance: string) => (
		<li>
			<span className="dash-streak-icon">
				<Icon name={icon} />
			</span>
			<div>
				<strong>{heading}</strong>
				<small>
					{item.used
						? `Used for ${formatDate(item.used, { weekday: "long", day: "numeric", month: "short" })}`
						: shielded(item.eligible)
							? "Covered by your Streak Shield"
							: item.eligible
							? `Available for ${formatDate(item.eligible, { weekday: "long", day: "numeric", month: "short" })}`
							: allowance}
				</small>
			</div>
			{!item.used && item.eligible && !shielded(item.eligible) && (
				<DashButton kind="quiet" onClick={() => onProtect(kind)}>
					{kind === "grace" ? "Use grace day" : "Repair streak"}
				</DashButton>
			)}
		</li>
	);
	return (
		<>
			<div className="dash-panel-top">
				<div>
					<h2>{learning ? `${learning}-day learning streak` : "Build your learning rhythm"}</h2>
				</div>
				<button type="button" className="dash-button dash-icon-button" popoverTarget="dash-streak" popoverTargetAction="hide" aria-label="Close streak details">
					<Icon name="close" />
				</button>
			</div>
			<WeekDays streak={view.streak} today={view.today} />
			<p className="dash-pop-note">
				{reflection ? `${reflection} ${reflection === 1 ? "day" : "days"} in a row checking in.` : "Your reflection streak starts with your first check-in."} A learning day comes from completed work or a check you attempted.
			</p>
			<ul className="dash-streak-options">
				{line("grace", grace, "Grace day", "sprout", "1 per calendar week")}
				{line("repair", repair, "Streak repair", "shield", "1 per month · last 7 days")}
			</ul>
			<button type="button" className="rw-popover-link" popoverTarget="dash-streak" popoverTargetAction="hide" aria-haspopup="dialog" onClick={onRewards}>
				<img src={`${REWARD_ART}/golden-lotus.webp`} alt="" width={38} height={38} />
				<span><strong>Streak Rewards</strong><small>{rewardBalance(rewards).toLocaleString()} EXP available</small></span>
				<Icon name="arrow" size={16} />
			</button>
		</>
	);
}

function Hero({ view, phase, open }: { view: DashboardView; phase: string; open: (m: Mode) => void }) {
	const buddy = useMyBuddy();
	const next = view.recommendation;
	const closed = phase === "closed";
	const evening = phase === "evening";
	const tomorrow = view.tomorrow_tasks;
	let title = next?.title || "You’re on track.";
	let tag = "Your next best step";
	let description = next ? next.why[0] || next.description : "You have room to revisit your learning or look at the week ahead.";
	if (closed || evening) {
		title = closed ? "Tomorrow is ready." : "How did today go?";
		tag = closed ? "Check-in complete" : "Evening check-in";
		description = closed
			? tomorrow.length
				? `${tomorrow.length} ${tomorrow.length === 1 ? "activity" : "activities"} planned. First up: ${tomorrow[0].title}.`
				: "There are no activities scheduled for tomorrow. Take the time you need."
			: "Reflect on what worked and make space for anything you want to carry forward.";
	}
	const pose = closed ? "calm-pleased" : evening ? "calm-reflective" : "calm-planning";
	return (
		<section className={`dash-hero${closed || evening ? " is-evening" : ""}`} aria-labelledby="dash-hero-title">
			<div className="dash-hero-art" aria-hidden>
				<RewardedBuddy animal={buddy} pose={pose} className="dash-hero-buddy" />
			</div>
			<div className="dash-hero-copy">
				<p className="dash-kicker">
					<Icon name={closed ? "check" : evening ? "moon" : "spark"} size={15} /> {tag}
				</p>
				<h2 id="dash-hero-title">{title}</h2>
				<p className="dash-hero-description">{description}</p>
				{next && !closed && !evening && (
					<div className="dash-hero-meta">
						<span>
							<Icon name="clock" size={15} />
							{duration(next.minutes)}
						</span>
						<span>
							<Icon name="calendar" size={15} />
							{next.timing}
						</span>
					</div>
				)}
				<div className="dash-actions">
					{closed ? (
						<>
							<DashLink to="/journey" kind="primary" arrow="arrow">
								See what’s next
							</DashLink>
							<DashButton onClick={() => open({ mode: "checkin" })}>Review check-in</DashButton>
						</>
					) : evening ? (
						<>
							<DashButton kind="primary" arrow="arrow" onClick={() => open({ mode: "checkin" })}>
								Start check-in
							</DashButton>
							{next && <NextButton next={next} kind="text" label="See next activity" open={open} />}
						</>
					) : next ? (
						<>
							<NextButton next={next} open={open} label={view.activities.find((a) => a.id === next.task)?.status === "partial" ? "Resume activity" : undefined} />
							<DashButton arrow="info" onClick={() => open({ mode: "why" })}>
								Why this?
							</DashButton>
						</>
					) : (
						<DashLink to="/journey" kind="primary" arrow="arrow">
							Open My Journey
						</DashLink>
					)}
				</div>
			</div>
		</section>
	);
}

function TaskRow({
	task,
	tint,
	nextId,
	open,
	busy,
	onQuickComplete,
}: {
	task: Activity;
	tint: SubtleTint;
	nextId?: string;
	open: (m: Mode) => void;
	busy: boolean;
	onQuickComplete: (task: Activity) => void;
}) {
	const status = task.status === "upcoming" && task.id === nextId ? "next" : task.status;
	const text = status === "moved" ? "Moved to the coming days" : STATUSES[status];
	const sub = [task.category, duration(task.minutes)].join(" · ");
	const tintStyle = dashboardVars(tint);
	const isDone = task.status === "done" || task.status === "verified";
	const reopenable = task.status === "done" && task.kind === "semester";
	const canComplete = task.status === "upcoming" || task.status === "partial";
	const showShortcut = canComplete || isDone;
	const shortcutLabel = isDone
		? reopenable
			? `Reopen ${task.title}`
			: `${task.title} completed`
		: task.kind === "extra"
			? `Start test to complete ${task.title}`
			: task.check
				? `Take short check to complete ${task.title}`
				: `Mark ${task.title} complete`;
	const shortcutTitle = isDone
		? reopenable
			? "Reopen activity"
			: "Completed"
		: task.kind === "extra"
			? "Start test to complete"
			: task.check
				? "Take short check to complete"
				: "Mark complete";

	return (
		<li className={`dash-task is-${status}`}>
			<Marker status={status} />
			<div className="dash-task-card" style={tintStyle}>
				<button type="button" className="dash-task-button" aria-label={`${task.title}, ${text}`} onClick={() => open({ mode: "task", id: task.id })}>
					<span>
						<strong>{task.title}</strong>
						<small>{sub}</small>
					</span>
					<span className="dash-task-state">{text}</span>
					<Icon name="chevron" size={14} />
				</button>
				{showShortcut && (
					<button
						type="button"
						className={`dash-task-quick${isDone ? " is-done" : ""}`}
						disabled={busy || (isDone && !reopenable)}
						aria-pressed={isDone}
						aria-label={shortcutLabel}
						title={shortcutTitle}
						onClick={() => onQuickComplete(task)}
					>
						<Icon name="check" size={13} />
					</button>
				)}
			</div>
		</li>
	);
}

function TodayPlan({ view, open, busy, onQuickComplete }: { view: DashboardView; open: (m: Mode) => void; busy: boolean; onQuickComplete: (task: Activity) => void }) {
	const all = view.activities;
	const completed = all.filter((a) => a.status === "done" || a.status === "verified").length;
	const remaining = all.filter((a) => a.status === "upcoming" || a.status === "partial");
	const timeLeft = remaining.reduce((m, a) => m + a.minutes, 0);
	const nextId = view.recommendation?.task;
	const nextIndex = all.findIndex((a) => a.id === nextId);
	const visible = all.length <= 5 ? all : nextIndex > 3 ? [...all.slice(0, 3), all[nextIndex]] : all.slice(0, 4);
	const extra = all.filter((a) => !visible.includes(a));
	const tintBySkill = buildSkillTintMap(all.map(skillKeyForRoadmap));
	const timeline = (rows: Activity[]) => (
		<ol className="dash-timeline" aria-label="Today’s activities">
			{rows.map((t) => (
				<TaskRow key={t.id} task={t} tint={tintBySkill.get(skillKeyForRoadmap(t)) ?? CLASS_TINT} nextId={nextId} open={open} busy={busy} onQuickComplete={onQuickComplete} />
			))}
		</ol>
	);
	return (
		<section className="dash-card dash-plan" aria-labelledby="dash-plan-title">
			<header className="dash-card-heading">
				<div>
					<h2 id="dash-plan-title">Today’s plan</h2>
					<p>{all.length ? `${completed} of ${all.length} complete${timeLeft ? ` · ${duration(timeLeft)} planned time left` : ""}` : "Nothing scheduled today."}</p>
				</div>
				<DashLink to="/journey" kind="quiet">
					My Journey
				</DashLink>
			</header>
			{all.length ? (
				<>
					<Bar value={completed} max={all.length} label="Today’s progress" />
					{timeline(visible)}
					{extra.length > 0 && (
						<details className="dash-more">
							<summary>{extra.length} more activities</summary>
							{timeline(extra)}
						</details>
					)}
				</>
			) : (
				<div className="dash-empty">
					<CalmObject name="notebook" />
					<p>Use a free moment for your next Journey activity, or look ahead on your roadmap.</p>
				</div>
			)}
			{(remaining.length > 0 || view.missed_count > 0) && (
				<div className="dash-card-foot">
					<DashButton arrow="time" onClick={() => open({ mode: "schedule" })}>
						Reschedule unfinished
					</DashButton>
				</div>
			)}
		</section>
	);
}

function ThisWeek({ view, open }: { view: DashboardView; open: (m: Mode) => void }) {
	const a = view.assessment;
	const days = view.streak.days.filter((d) => d.state === "learned").length;
	const due = a.unlocked && Boolean(a.open);
	const last = view.streak.days.at(-1)?.key ?? view.today;
	return (
		<section className={`dash-card dash-week${due ? " is-due" : ""}`} aria-labelledby="dash-week-title">
			<header className="dash-card-heading">
				<div>
					<h2 id="dash-week-title">This week</h2>
					<p>{days === 0 ? "Your first learning day is still ahead." : `You learned on ${days} ${days === 1 ? "day" : "days"} this week.`}</p>
				</div>
				<span className="dash-chip">
					{formatDate(a.monday, { day: "numeric", month: "short" })} – {formatDate(last, { day: "numeric", month: "short" })}
				</span>
			</header>
			<div className="dash-week-summary">
				<WeekDays streak={view.streak} today={view.today} />
			</div>
			<div className="dash-subheading">
				<h3>Weekly learning check</h3>
				<span>
					{a.done} of {a.topics.length} checked
				</span>
			</div>
			{a.topics.length ? <WeeklyTopics assessment={a} /> : <p className="dash-helper">Your weekly check appears once your roadmap has topics this week.</p>}
			<div className="dash-card-foot dash-week-actions">
				{a.unlocked || !a.open ? (
					<DashButton kind={due ? "primary" : "secondary"} arrow="arrow" disabled={!a.topics.length} onClick={() => open({ mode: "weekly" })}>
						{!a.open ? "Review check" : a.done ? "Continue check" : "Start check"}
					</DashButton>
				) : (
					<DashButton kind="secondary" disabled title="The week’s check is a test of the week: it opens on Saturday">
						Opens {formatDate(a.opens, { weekday: "long" })}
					</DashButton>
				)}
				<DashButton arrow="chevron" onClick={() => open({ mode: "recap" })}>
					Weekly recap
				</DashButton>
			</div>
		</section>
	);
}

function PlanBand({ view, open }: { view: DashboardView; open: (m: Mode) => void }) {
	const needsReview = Boolean(view.pattern && view.dismissal !== view.pattern.signature);
	const adjustment = view.adjustment;
	return (
		<section className="dash-band dash-plan-band" aria-labelledby="dash-adjust-title">
			<span className="dash-band-icon">
				<Icon name="time" size={21} />
			</span>
			<div>
				<h2 id="dash-adjust-title">{needsReview ? "What got in the way?" : adjustment ? "Your latest plan change" : "Adjust your plan"}</h2>
				<p>{needsReview ? view.pattern!.text : adjustment?.summary || "Ask FORK to adjust the timing, format, or first step of an activity."}</p>
			</div>
			<div className="dash-actions">
				{adjustment && <DashButton onClick={() => open({ mode: "adjustment", id: adjustment.id })}>Review change</DashButton>}
				<DashButton kind="secondary" arrow="chevron" onClick={() => open({ mode: "fit", id: needsReview ? view.pattern!.task : undefined })}>
					{needsReview ? "Review pattern" : "Adjust my plan"}
				</DashButton>
			</div>
		</section>
	);
}
