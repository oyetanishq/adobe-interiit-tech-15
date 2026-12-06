/**
 * Student dashboard: template/fork-react's `today` screen (dashboard.js), on our roadmap. A greeting with
 * the learning streak, the next best step (an evening check-in after 5 pm), today's plan, this week with
 * its learning check, the check-in and plan bands, and the dialogs behind them (./panels). The demo clock
 * sits at the bottom, where the template keeps "Continue setting up FORK".
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router";
import { CalmObject } from "@/components/calm";
import { Decision } from "@/components/buddy/chat";
import { knowsApi, type GoalChange } from "@/lib/knows";
import { learnApi, type Proposal, type UpdatePreview } from "@/lib/learn";
import { toast } from "@/lib/toast";
import { useAuthStore } from "@/store/auth";
import { dashboardApi, duration, formatDate, MILESTONES, STATUSES, type Activity, type DashboardView } from "@/lib/dashboard";
import { ApiError } from "@/lib/api";
import { guidanceApi, type GuidanceView } from "@/lib/guidance";
import { ComebackCard } from "./comeback";
import GuidedHome from "./guided";
import DashPanel, { NextButton, type Mode } from "./panels";
import { Bar, DashButton, DashLink, Icon, Marker, Mascot, WeekDays, WeeklyTopics } from "./parts";
import StreakRewards from "./streak-rewards";
import { REWARD_ART, useRewardsStore } from "@/lib/rewards";
import "@/styles/streak-rewards.css";

const message = (e: unknown) => (e instanceof Error ? e.message : "Something went wrong");

export default function Home() {
	const user = useAuthStore((s) => s.user);
	const [view, setView] = useState<DashboardView | null>(null);
	const [update, setUpdate] = useState<UpdatePreview | null>(null);
	const [error, setError] = useState<string | null>(null);
	// no roadmap and a guided goal (docs/guidance-goals/README.md): Home shows the goal instead of today's plan
	const [guided, setGuided] = useState<GuidanceView | null>(null);
	const [mode, setMode] = useState<Mode | null>(null);
	// "/?check=<module>", an older link to a module's short check: the module's check now has its own page
	const navigate = useNavigate();
	useEffect(() => {
		const id = new URLSearchParams(window.location.search).get("check");
		if (id) navigate(`/check/module/${encodeURIComponent(id)}`, { replace: true });
	}, [navigate]);
	const [busy, setBusy] = useState(false);
	// "/?rewards=1" (Mastery → Achievements) opens Streak Rewards
	const [showRewards, setShowRewards] = useState(() => new URLSearchParams(window.location.search).has("rewards"));
	const streakButton = useRef<HTMLButtonElement>(null);
	const streakPanel = useRef<HTMLElement>(null);

	const reload = useCallback(async () => {
		const [v, u] = await Promise.all([dashboardApi.get(), learnApi.updatePreview().catch(() => null)]);
		setView(v);
		setUpdate(u);
		setError(null);
		void useRewardsStore.getState().load(); // a learning day or a protected day changes the wallet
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
			(e) => {
				if (!live) return;
				if (e instanceof ApiError && e.status === 404)
					guidanceApi.mine().then(
						(g) => live && setGuided(g),
						() => live && setError(message(e)),
					);
				else setError(message(e));
			},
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

	const act = async (fn: () => Promise<unknown>, done?: string) => {
		setBusy(true);
		try {
			await fn();
			await reload();
			if (done) toast(done);
		} catch (e) {
			toast(message(e));
		} finally {
			setBusy(false);
		}
	};

	if (!view && guided) return <GuidedHome view={guided} name={user?.name.split(" ")[0] ?? ""} />;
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
					aria-label={count ? `${count}-day learning streak` : "Learning streak"}
				>
					<Icon name="flame" size={17} />
					<span>{count ? `${count}-day streak` : "Learning streak"}</span>
					<Icon name="chevron" size={13} />
				</button>
				<section ref={streakPanel} className="dash-streak-popover" id="dash-streak" popover="auto" aria-label="Learning streak details">
					<StreakBody view={view} onProtect={(kind) => void act(() => dashboardApi.streak(kind), kind === "grace" ? "Grace day applied." : "Learning streak repaired.")} onRewards={() => setShowRewards(true)} />
				</section>
			</header>

			<ComebackCard view={view} open={open} />

			<Hero view={view} phase={phase} open={open} />

			<div className="dash-grid">
				<TodayPlan view={view} open={open} reload={reload} />
				<ThisWeek view={view} open={open} />
			</div>

			{phase !== "evening" && phase !== "closed" && (
				<section className="dash-band dash-reflection" aria-labelledby="dash-reflection-title">
					<span className="dash-band-icon">
						<Icon name={view.record ? "check" : "moon"} size={21} />
					</span>
					<div>
						<h2 id="dash-reflection-title">{view.record ? "Today’s reflection is saved" : "Evening check-in"}</h2>
						<p>{view.record ? "Review your answers or make room in tomorrow’s plan." : "Review what you finished and tell Kibo how learning felt."}</p>
					</div>
					<DashButton kind="secondary" arrow="arrow" onClick={() => open({ mode: "checkin" })}>
						{view.record ? "Review reflection" : "Check in"}
					</DashButton>
				</section>
			)}

			<PlanBand view={view} open={open} />

			{view.skill_check.status !== "done" && !view.skill_check.hidden && (
				<section className="dash-band dash-plan-band dash-band-closable" aria-labelledby="dash-skill-check-title">
					<button type="button" className="dash-band-close" aria-label="Hide the skill check card" title="Hide" disabled={busy} onClick={() => void act(() => dashboardApi.hideSkillCheck(), "Hidden. You can open the skill check from Mastery.")}>
						<Icon name="close" size={13} />
					</button>
					<span className="dash-band-icon">
						<Icon name="chart" size={21} />
					</span>
					<div>
						<h2 id="dash-skill-check-title">{view.skill_check.status === "in_progress" ? "Your skill check is half done" : "Take your skill check"}</h2>
						<p>A few short questions on each skill, starting where you said you are. A pass skips a topic’s first module; nothing is skipped on a guess.</p>
					</div>
					<div className="dash-actions">
						<DashLink to="/skill-check" kind="secondary" arrow="arrow">
							{view.skill_check.status === "in_progress" ? "Continue" : "Start the check"}
						</DashLink>
					</div>
				</section>
			)}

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
						{/* opens a preview first: nothing changes until the student accepts it there */}
						<DashButton kind="secondary" arrow="chevron" onClick={() => open({ mode: "update" })}>
							Update my roadmap
						</DashButton>
					</div>
				</section>
			)}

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
			{showRewards && (
				<StreakRewards
					onChanged={() => void reload().catch(() => undefined)}
					onClose={() => {
						setShowRewards(false);
						if (window.location.search.includes("rewards")) window.history.replaceState(window.history.state, "", "/");
						streakButton.current?.focus();
					}}
				/>
			)}
		</div>
	);
}

function StreakBody({ view, onProtect, onRewards }: { view: DashboardView; onProtect: (kind: "grace" | "repair") => void; onRewards: () => void }) {
	const { learning, reflection, grace, repair } = view.streak;
	const wallet = useRewardsStore((s) => s.wallet);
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
						: item.eligible
							? `Available for ${formatDate(item.eligible, { weekday: "long", day: "numeric", month: "short" })}`
							: allowance}
				</small>
			</div>
			{!item.used && item.eligible && (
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
			{/* Streak Rewards (docs/achievements/README.md): collectibles, EXP and the shop; shields are used in there */}
			<button type="button" className="rw-popover-link" popoverTarget="dash-streak" popoverTargetAction="hide" aria-haspopup="dialog" onClick={onRewards}>
				<img src={`${REWARD_ART}/golden-lotus.webp`} alt="" width={38} height={38} />
				<span>
					<strong>Streak Rewards</strong>
					<small>
						{wallet ? `${wallet.balance.toLocaleString()} EXP available` : "Collectibles for your streak"}
						{wallet?.shields.available ? ` · ${wallet.shields.available} ${wallet.shields.available === 1 ? "shield" : "shields"}` : ""}
					</small>
				</span>
				<Icon name="chevron" size={14} />
			</button>
		</>
	);
}

function Hero({ view, phase, open }: { view: DashboardView; phase: string; open: (m: Mode) => void }) {
	// before, during and just after exams the hero doesn't push the next activity (Profile → Exams and breaks)
	const paused = view.pause && view.pause.kind !== "ramp" ? view.pause : null;
	const next = paused ? null : view.recommendation;
	const closed = phase === "closed";
	const evening = phase === "evening";
	const tomorrow = view.tomorrow_tasks;
	let title = next?.title || "You’re on track.";
	let tag = "Your next best step";
	let description = next ? next.why[0] || next.description : "You have room to revisit your learning or look at the week ahead.";
	if (paused) {
		title = paused.kind === "exam_rest" ? "Take a breather." : "Focus on your exams.";
		tag = paused.kind === "exam_rest" ? "Rest days" : "Exam time";
		description = pauseText(paused);
	}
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
				<Mascot pose={pose} className="dash-hero-buddy" dressed />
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
				{next && !closed && !evening && <Compare next={next} open={open} />}
			</div>
		</section>
	);
}

/** Strategy B9's bands: MEDIUM shows the runner-up to compare, LOW offers a short check instead of a guess */
function Compare({ next, open }: { next: NonNullable<DashboardView["recommendation"]>; open: (m: Mode) => void }) {
	if (next.band === "MEDIUM" && next.alternative) {
		const alt = next.alternative;
		return (
			<>
				<p className="dash-hero-description">
					A close call. You could also do <strong>{alt.title}</strong> ({duration(alt.minutes)}): {alt.why}
				</p>
				<div className="dash-actions">
					<NextButton next={{ ...alt, why: [alt.why], description: "" }} kind="text" label="Do this instead" open={open} />
				</div>
			</>
		);
	}
	if (next.band === "LOW" && next.diagnostic) {
		return (
			<>
				<p className="dash-hero-description">{next.diagnostic.text}</p>
				<div className="dash-actions">
					<DashLink to={next.diagnostic.route} kind="text" arrow="arrow">
						{next.diagnostic.title}
					</DashLink>
				</div>
			</>
		);
	}
	return null;
}

function TaskRow({ task, nextId, open }: { task: Activity; nextId?: string; open: (m: Mode) => void }) {
	const status = task.status === "upcoming" && task.id === nextId ? "next" : task.status;
	const text = status === "moved" ? "Moved to the coming days" : STATUSES[status];
	const sub = [task.category, duration(task.minutes)].join(" · ");
	return (
		<li className={`dash-task is-${status}`}>
			<Marker status={status} />
			<button type="button" className="dash-task-button" aria-label={`${task.title}, ${text}`} onClick={() => open({ mode: "task", id: task.id })}>
				<span>
					<strong>{task.title}</strong>
					<small>{sub}</small>
				</span>
				<span className="dash-task-state">{text}</span>
				<Icon name="chevron" size={14} />
			</button>
			{/* where to learn it: the two best for this student, the rest behind "See all" */}
		</li>
	);
}

/** "Lighter today" and "Day off": the same previews as the chat's, made here in one tap. Nothing changes until the
 * card is accepted; a lighter day that can't be made (nothing optional to move) says so and offers the day off. */
function DayActions({ today, reload }: { today: string; reload: () => Promise<unknown> }) {
	const [card, setCard] = useState<Proposal | null>(null);
	const [busy, setBusy] = useState(false);
	const [refused, setRefused] = useState<{ what: "lighter" | "off"; why: string } | null>(null);
	const ask = async (what: "lighter" | "off") => {
		const change: GoalChange = what === "lighter" ? { tool: "lighter_day", args: {} } : { tool: "add_break", args: { from: today, to: today, reason: "day off" } };
		setBusy(true);
		setRefused(null);
		setCard(null);
		try {
			setCard(await knowsApi.propose(change));
		} catch (e) {
			setRefused({ what, why: message(e) });
		} finally {
			setBusy(false);
		}
	};
	return (
		<div className="dash-day-actions">
			{!card && (
				<div className="dash-day-buttons">
					<DashButton kind="chip" disabled={busy} onClick={() => void ask("lighter")}>
						Lighter today
					</DashButton>
					<DashButton kind="chip" disabled={busy} onClick={() => void ask("off")}>
						Day off
					</DashButton>
				</div>
			)}
			{refused && (
				<p className="dash-helper" role="status">
					{refused.why}
					{refused.what === "lighter" && (
						<>
							{" "}
							<button type="button" className="dash-inline-link" disabled={busy} onClick={() => void ask("off")}>
								Take the day off instead
							</button>
						</>
					)}
				</p>
			)}
			{card && (
				<Decision
					key={card.id}
					proposal={card}
					onDecided={(accepted) => {
						setCard(null);
						if (accepted) void reload().catch(() => undefined);
					}}
				/>
			)}
		</div>
	);
}

function TodayPlan({ view, open, reload }: { view: DashboardView; open: (m: Mode) => void; reload: () => Promise<unknown> }) {
	const all = view.activities;
	const completed = all.filter((a) => a.status === "done" || a.status === "verified").length;
	const remaining = all.filter((a) => a.status === "upcoming" || a.status === "partial");
	const timeLeft = remaining.reduce((m, a) => m + a.minutes, 0);
	const nextId = view.recommendation?.task;
	const nextIndex = all.findIndex((a) => a.id === nextId);
	const visible = all.length <= 5 ? all : nextIndex > 3 ? [...all.slice(0, 3), all[nextIndex]] : all.slice(0, 4);
	const extra = all.filter((a) => !visible.includes(a));
	const timeline = (rows: Activity[]) => (
		<ol className="dash-timeline" aria-label="Today’s activities">
			{rows.map((t) => (
				<TaskRow key={t.id} task={t} nextId={nextId} open={open} />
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
			{all.length > 0 && view.pause?.kind === "ramp" && <p className="dash-pause-note">{pauseText(view.pause)}</p>}
			{remaining.length > 0 && !view.pause && !view.break_today && <DayActions today={view.today} reload={reload} />}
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
					<p>
						{view.break_today
							? breakText(view.break_today, view.today)
							: view.pause
								? pauseText(view.pause)
								: "Use a free moment for your next Journey activity, or look ahead on your roadmap."}
					</p>
				</div>
			)}
			{view.summary.semester_behind && (
				<p className="dash-helper">
					Not enough study time before the exams for{" "}
					{view.summary.semester_behind.map((c) => `${c.name} (${c.hours} h short)`).join(", ")}. More time on class days, or a lighter goal for now, would make room.
				</p>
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
				<p>{needsReview ? view.pattern!.text : adjustment?.summary || "Ask Kibo to adjust the timing, format, or first step of an activity."}</p>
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

/** Why today is empty: a break of the student's own (a day off from Home, Profile → Exams and breaks, or the buddy) */
function breakText(b: NonNullable<DashboardView["break_today"]>, today: string): string {
	if (b.to === today) return b.reason === "day off" ? "Day off today. Enjoy it: your roadmap picks up tomorrow." : "A break today. Your roadmap picks up tomorrow.";
	const until = new Date(`${b.to}T12:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short" });
	return `On a break until ${until}. Your roadmap picks up after that.`;
}

/** Why today is empty or light: the exam pause (Profile → Exams and breaks) */
function pauseText(p: NonNullable<DashboardView["pause"]>): string {
	const until = new Date(`${p.until}T12:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short" });
	if (p.kind === "exam_rest") return `Rest after your exams. No study today; tasks come back gently after ${until}.`;
	if (p.kind === "ramp") return `Easing back after exams: a lighter day, about ${Math.round(p.share * 100)}% of your usual time. Full days again after ${until}.`;
	return `Exam time. Roadmap tasks are paused so you can focus on your exams, until ${until}. Good luck!`;
}
