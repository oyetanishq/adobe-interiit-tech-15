/**
 * The dashboard's dialogs, ported from template/fork-react/dashboard-panels.js: one <dialog id="dash-dialog">
 * that is a side drawer (an activity, why this, check-in, reschedule, recap, a plan change) or a centred
 * modal (the weekly check, plan fit, feedback, check history). Styled by styles/dashboard.css.
 */
import { OptionText } from "@/components/option-text";
import { ResourceList } from "@/components/resource-list";
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Link } from "react-router";
import { Markdown } from "@/components/markdown";
import { COMPANIONS } from "@/lib/buddy";
import { useMyBuddy } from "@/lib/use-my-buddy";
import { toast } from "@/lib/toast";
import { useActiveClock } from "@/lib/active-time";
import { isStale, learnApi, type StoredPreview, type UpdatePreview } from "@/lib/learn";
import {
	dashboardApi,
	dayLabel,
	duration,
	formatDate,
	FRICTIONS,
	MOODS,
	REASONS,
	STATUSES,
	type Activity,
	type CheckedAnswer,
	type CheckResult,
	type DashboardView,
	type FitTask,
	type Friction,
	type TopicScore,
	type ModuleCheck,
	type Reason,
	type Recommendation,
	type ReschedulePreview,
	type WeeklyQuestions,
	type WorkedExample,
} from "@/lib/dashboard";
import { Bar, DashButton, DashLink, Icon, Mascot, WeeklyTopics } from "./parts";

export type Mode =
	| { mode: "why" }
	| { mode: "task"; id: string }
	| { mode: "checkin" }
	| { mode: "schedule"; lighter?: boolean }
	| { mode: "weekly" }
	| { mode: "question"; id: string }
	| { mode: "result"; id: string }
	| { mode: "recap" }
	| { mode: "example"; id: string }
	| { mode: "fit"; id?: string; choice?: Friction; draft?: { kind: Friction; approach: string; task: FitTask; summary: string } }
	| { mode: "adjustment"; id: string }
	| { mode: "rate"; id: string; title: string }
	| { mode: "check"; id: string }
	| { mode: "update" };

const DRAWERS = new Set(["why", "checkin", "schedule", "recap", "adjustment", "check", "update"]);
const message = (e: unknown) => (e instanceof Error ? e.message : "That didn’t work. Try again.");
const plain = (md: string) => md.replace(/[*_`#>]/g, "").replace(/\s+/g, " ").trim();

export interface PanelProps {
	view: DashboardView;
	mode: Mode | null;
	open: (mode: Mode) => void;
	close: () => void;
	/** Reload the dashboard; resolves with the fresh view */
	reload: () => Promise<DashboardView>;
}

function Footer({ children }: { children: ReactNode }) {
	return <div className="dash-panel-actions">{children}</div>;
}

function Submit({ children, disabled }: { children: ReactNode; disabled?: boolean }) {
	return (
		<button type="submit" className="dash-button dash-primary" disabled={disabled}>
			{children}
			<Icon name="arrow" />
		</button>
	);
}

/** dashboard.js openNext(): start the recommended activity, its review, or the next roadmap step */
export function NextButton({ next, kind = "primary", label, open, onGo }: { next: Recommendation; kind?: "primary" | "text" | "quiet"; label?: string; open: (m: Mode) => void; onGo?: () => void }) {
	if (next.review_topic) {
		const topic = next.review_topic;
		return (
			<DashButton kind={kind} arrow="arrow" onClick={() => open({ mode: "example", id: topic })}>
				{label || "Start review"}
			</DashButton>
		);
	}
	if (next.task) {
		const task = next.task;
		return (
			<DashButton kind={kind} arrow="arrow" onClick={() => open({ mode: "task", id: task })}>
				{label || "Start learning"}
			</DashButton>
		);
	}
	return (
		<DashLink to={next.route || "/journey"} kind={kind} arrow="arrow" onClick={onGo}>
			{label || "Start learning"}
		</DashLink>
	);
}

/** One worked example from the question bank, for "Try a worked example first" */
function WorkedStep({ topic }: { topic: string | null }) {
	const [example, setExample] = useState<WorkedExample | null>(null);
	useEffect(() => {
		if (!topic) return;
		let live = true;
		dashboardApi.example(topic).then((e) => live && setExample(e), () => undefined);
		return () => {
			live = false;
		};
	}, [topic]);
	if (!topic) return <>Pick the smallest example in your material. Write down its starting point, one action, and the expected result. Use that same structure for your first attempt.</>;
	if (!example) return <>Finding an example…</>;
	return (
		<>
			{plain(example.prompt)} Answer: {example.answer}. {example.why}
		</>
	);
}

function Support({ view, activity }: { view: DashboardView; activity: Activity }) {
	const adjusted = view.adjustments.find((a) => a.entry_id === activity.id && a.approach);
	const adaptation = adjusted?.approach || (view.record?.reasons[activity.id] === "difficulty" ? "difficulty" : "");
	const messages: Record<string, [string, ReactNode]> = {
		difficulty: ["Try a worked example first", <WorkedStep key="w" topic={activity.topic_id} />],
		resource: [
			"Start with a written walkthrough",
			<>
				1. Write the outcome in one sentence. 2. Work through this example. <WorkedStep topic={activity.topic_id} /> 3. Apply the same approach to your own task.
			</>,
		],
		initiation: ["Start with five minutes", "Open your material, choose one small example, and write down the first step. Then decide whether you want to keep going."],
		"short-start": ["Start with five minutes", "Use the first five minutes to work through one small example. You can pause and record partial progress."],
		goal: ["Check how it fits your goal", `Your current goal is ${view.goal}. Write down one skill this activity would build for that direction. If you’re unsure, compare paths in Mastery.`],
		estimate: ["Check the time estimate", "Look over the material and break the work into two or three steps. If it needs longer than planned, change your hours in Profile."],
	};
	const m = messages[adaptation];
	if (!m) return null;
	return (
		<div className="dash-notice">
			<h3>{m[0]}</h3>
			<p>{m[1]}</p>
			{adaptation === "goal" && (
				<DashLink to="/mastery" kind="quiet">
					Compare paths
				</DashLink>
			)}
		</div>
	);
}

/** The dialog: paints the open mode, moves focus to its title, and closes on Escape or a backdrop click */
export default function DashPanel({ view, mode, open, close, reload }: PanelProps) {
	const ref = useRef<HTMLDialogElement>(null);
	const [note, setNote] = useState("");
	const key = mode ? JSON.stringify({ ...mode, draft: undefined }) : "";
	// active minutes on an open activity or its check, sent with the finish (observed capacity, strategy B7)
	useActiveClock(mode && (mode.mode === "task" || mode.mode === "check") ? mode.id : null);

	useEffect(() => {
		const dialog = ref.current;
		if (!dialog) return;
		if (mode && !dialog.open) dialog.showModal();
		if (!mode && dialog.open) dialog.close();
		if (mode) dialog.querySelector<HTMLElement>("h2")?.focus({ preventScroll: true });
		setNote("");
	}, [key, mode]);

	// View is a plain function (no hooks of its own): it returns the header and content to paint
	const body = mode ? View({ view, mode, open, close, reload, say: setNote }) : null;
	return (
		<dialog
			ref={ref}
			id="dash-dialog"
			aria-labelledby="dash-panel-title"
			className={`dash-ui dash-dialog ${mode && DRAWERS.has(mode.mode) ? "dash-drawer" : "dash-modal"} dash-mode-${mode?.mode ?? ""}`}
			onClose={() => mode && close()}
			onClick={(e) => e.target === e.currentTarget && close()}
		>
			{body && (
				<div className="dash-panel-shell">
					{body.header}
					<div className="dash-panel-content">
						{note && (
							<p className="dash-message" role="status">
								{note}
							</p>
						)}
						{body.content}
					</div>
				</div>
			)}
		</dialog>
	);
}

function Header({ tag, title, intro, close }: { tag: ReactNode; title: ReactNode; intro?: ReactNode; close: () => void }) {
	return (
		<header className="dash-panel-header">
			<div>
				<p className="dash-kicker">{tag}</p>
				<h2 id="dash-panel-title" tabIndex={-1}>
					{title}
				</h2>
				{intro && <p>{intro}</p>}
			</div>
			<DashButton kind="icon-button" aria-label="Close dialog" onClick={close}>
				<Icon name="close" />
			</DashButton>
		</header>
	);
}

type ViewProps = Omit<PanelProps, "mode"> & { mode: Mode; say: (text: string) => void };

function View(props: ViewProps): { header: ReactNode; content: ReactNode } {
	const { mode, close } = props;
	const out = (tag: ReactNode, title: ReactNode, content: ReactNode, intro?: ReactNode) => ({ header: <Header tag={tag} title={title} intro={intro} close={close} />, content });
	switch (mode.mode) {
		case "why": {
			const next = props.view.recommendation;
			return out(
				"Next best step",
				"Why this activity?",
				next ? (
					<>
						<ul className="dash-insight-list">
							{next.why.map((item, i) => (
								<li key={i}>
									<Icon name={i ? "calendar" : "spark"} size={19} />
									<p>{item}</p>
								</li>
							))}
						</ul>
						{next.factors && next.factors.length > 0 && (
							<section className="dash-evidence" aria-labelledby="dash-factors-title">
								<h4 id="dash-factors-title">What weighed most{next.band ? ` · ${{ HIGH: "a clear choice", MEDIUM: "a close call", LOW: "a weak match" }[next.band] ?? ""}` : ""}</h4>
								<ul>
									{next.factors.map((f) => (
										<li key={f.factor}>
											<p>{f.text}</p>
										</li>
									))}
								</ul>
							</section>
						)}
						{next.evidence && next.evidence.length > 0 && (
							<section className="dash-evidence" aria-labelledby="dash-evidence-title">
								<h4 id="dash-evidence-title">The evidence behind it</h4>
								<ul>
									{next.evidence.map((e) => (
										<li key={e.text}>
											<p>{e.text}</p>
											<span>
												{e.source} ·{" "}
												<Link to={e.href} onClick={close}>
													See or correct
												</Link>
											</span>
										</li>
									))}
								</ul>
							</section>
						)}
						<Footer>
							<NextButton next={next} open={props.open} onGo={close} />
						</Footer>
					</>
				) : (
					<p>There’s no next activity to explain today.</p>
				),
				next?.title,
			);
		}
		case "task":
			return TaskView({ ...props, id: mode.id, out });
		case "checkin":
			return out("Evening check-in", "That’s a wrap for today.", <CheckIn {...props} />, props.view.record ? "Your reflection is saved." : "Take a minute to make tomorrow work better for you.");
		case "schedule":
			return ScheduleView({ ...props, out });
		case "weekly":
			return WeeklyView({ ...props, out });
		case "question":
			return out(`Weekly learning check · ${props.view.assessment.topics.findIndex((t) => t.id === mode.id) + 1} of ${props.view.assessment.topics.length}`, props.view.assessment.topics.find((t) => t.id === mode.id)?.name ?? "Topic", <Question key={mode.id} {...props} id={mode.id} />);
		case "result":
			return ResultView({ ...props, id: mode.id, out });
		case "recap":
			return RecapView({ ...props, out });
		case "example":
			return out("Weekly learning check · Worked example", props.view.assessment.topics.find((t) => t.id === mode.id)?.name ?? "Worked example", <Example {...props} id={mode.id} />);
		case "fit":
			return out("Plan fit", "Can we make your plan fit better?", <Fit {...props} fit={mode} />);
		case "adjustment":
			return AdjustmentView({ ...props, id: mode.id, out });
		case "rate":
			return out("Activity feedback", "How was this activity?", <Rate {...props} id={mode.id} title={mode.title} />, mode.title);
		case "check": {
			const a = props.view.activities.find((x) => x.id === mode.id);
			return out("Check your understanding", a?.title ?? "Short check", <Check key={mode.id} {...props} id={mode.id} />, "Answer a few questions to complete this module.");
		}
		case "update":
			return out("Roadmap update", "Here’s what would change.", <UpdateRoadmap {...props} />, "Nothing changes until you accept.");
	}
}

type Out = (tag: ReactNode, title: ReactNode, content: ReactNode, intro?: ReactNode) => { header: ReactNode; content: ReactNode };

// ---------------------------------------------------------------- roadmap update: preview, then accept

const CHANGE_LABEL: Record<string, string> = { skipped: "Skipped", added: "Added", dropped: "Dropped", shortened: "Shortened", restored: "Restored", retimed: "New length", moved: "Moved" };

/** What "Update my roadmap" would do: the plan now beside the plan after, and each module that changes with its
 * reason. The preview is stored on the server, and accepting applies exactly it (not a fresh rebuild); if the
 * roadmap changed in the meantime the server refuses, and the student refreshes the preview. */
function UpdateRoadmap({ close, reload, say }: ViewProps) {
	const [preview, setPreview] = useState<(UpdatePreview & StoredPreview) | null>(null);
	const [busy, setBusy] = useState(false);
	const [stale, setStale] = useState(false);
	const [round, setRound] = useState(0);
	useEffect(() => {
		let live = true;
		learnApi.previewUpdate().then(
			(p) => {
				if (!live) return;
				setPreview(p);
				setStale(false);
			},
			(e) => live && say(message(e)),
		);
		return () => {
			live = false;
		};
	}, [say, round]);
	if (!preview) return <p className="dash-helper">Working out the changes…</p>;
	const accept = async () => {
		if (preview.proposal_id == null) return;
		setBusy(true);
		try {
			await learnApi.applyUpdate(preview.proposal_id);
			await reload();
			toast("Roadmap updated.");
			close();
		} catch (e) {
			if (isStale(e)) setStale(true);
			else say(message(e));
		} finally {
			setBusy(false);
		}
	};
	const refresh = () => {
		setPreview(null);
		setRound((r) => r + 1);
	};
	const date = (iso: string | null) => (iso ? formatDate(iso, { day: "numeric", month: "short", year: "numeric" }) : "no finish date");
	const real = preview.changes.filter((c) => c.change !== "moved");
	const moved = preview.changes_total - real.length;
	const side = (label: string, s: UpdatePreview["current"], after = false) => (
		<div className={after ? "dash-compare-after" : undefined}>
			<span>{label}</span>
			<strong>Finish on {date(s.finish_date)}</strong>
			<p>
				{s.goal_hours}h of goal work · {s.modules} modules{s.status === "fits" ? "" : ` · does not fit, short by ${s.shortfall_hours}h`}
			</p>
		</div>
	);
	return (
		<>
			{!preview.changed && <p className="dash-helper">Your roadmap is already up to date. Accepting would change nothing.</p>}
			{preview.status === "impossible" && <p className="dash-helper">This update can’t be applied: {preview.note}</p>}
			{stale && <p className="dash-helper">Your roadmap changed since this preview. Refresh it to see the update as it is now.</p>}
			<div className="dash-compare">
				{side("Your roadmap now", preview.current)}
				{side("After the update", preview.proposed, true)}
			</div>
			<section className="dash-panel-rule">
				<h3>What changes, and why</h3>
				{real.length ? (
					<ul className="dash-simple-list">
						{real.map((c) => (
							<li key={c.module_id}>
								<strong>
									{CHANGE_LABEL[c.change] ?? c.change} · {c.title}
								</strong>
								<span>{c.reason}</span>
							</li>
						))}
					</ul>
				) : (
					<p className="dash-helper">No module is added or removed.</p>
				)}
				{moved > 0 && <p className="dash-helper">{moved} other {moved === 1 ? "module moves" : "modules move"} to a new day, because the plan is laid out again from today.</p>}
			</section>
			<p className="dash-helper">Your goal, target date and study hours stay the same. The roadmap you have now is kept in your version history.</p>
			<Footer>
				{stale ? (
					<DashButton kind="primary" arrow="arrow" onClick={refresh}>
						Refresh preview
					</DashButton>
				) : (
					<DashButton kind="primary" arrow="check" disabled={busy || !preview.changed || preview.status !== "pending"} onClick={() => void accept()}>
						Accept and update
					</DashButton>
				)}
				<DashButton onClick={close}>Not now</DashButton>
			</Footer>
		</>
	);
}

// ---------------------------------------------------------------- an activity

function TaskView({ view, open, close, reload, say, id, out }: ViewProps & { id: string; out: Out }) {
	const a = view.activities.find((x) => x.id === id) ?? view.tomorrow_tasks.find((x) => x.id === id);
	if (!a) return out("Today’s plan", "Activity unavailable", <p>This activity is no longer on your plan.</p>);
	const finished = a.status === "done" || a.status === "verified" || a.status === "skipped";
	const reopenable = a.status === "skipped" || (a.status === "done" && a.kind === "semester");
	const suggestion = view.recommendation?.task === a.id && view.recommendation.title !== a.title ? view.recommendation : null;
	const outcome = async (o: "done" | "partial" | "skipped" | "upcoming") => {
		try {
			await dashboardApi.outcome(a.id, o);
			await reload();
			toast({ done: "Activity completed.", upcoming: "Activity reopened.", skipped: "Activity skipped.", partial: "Partial progress saved." }[o]);
		} catch (e) {
			say(message(e));
		}
	};
	const rated = view.ratings[a.id];
	const test = a.kind === "extra"; // a practice test: done when its questions are answered, never ticked
	return out(
		`${a.category} · ${STATUSES[a.status]}`,
		a.title,
		<>
			{suggestion && (
				<div className="dash-notice">
					<h3>{suggestion.title}</h3>
					<p>{suggestion.description}</p>
				</div>
			)}
			{a.class === "MUST" && (
				<p className="dash-task-notes">
					<Icon name="spark" /> A must-have for your {view.goal} goal.
				</p>
			)}
			{a.check && !finished && (
				<div className="dash-notice">
					<h3>Complete it with a short check</h3>
					<p>When you’ve worked through the material, answer a few questions on {a.title}. Pass to complete it and record it as verified mastery.</p>
				</div>
			)}
			{test && !finished && (
				<div className="dash-notice">
					<h3>Answer the questions to complete it</h3>
					<p>This activity is marked complete when you finish the test. Your score counts as evidence for your roadmap.</p>
				</div>
			)}
			{a.resources && a.resources.length > 0 && (
				<section className="dash-task-resources" aria-label="Where to learn it">
					<h3>Where to learn it</h3>
					<ResourceList resources={a.resources} />
				</section>
			)}
			<Support view={view} activity={a} />
			{!finished && test && a.route && (
				<Footer>
					<DashLink to={a.route} kind="primary" arrow="arrow" onClick={close}>
						Start test
					</DashLink>
				</Footer>
			)}
			{finished ? (
				<Footer>
					{reopenable && (
						<DashButton kind="secondary" onClick={() => void outcome("upcoming")}>
							Reopen activity
						</DashButton>
					)}
					{a.status === "done" && <DashButton onClick={() => open({ mode: "rate", id: a.id, title: a.title })}>{rated ? "Review activity feedback" : "How was this activity?"}</DashButton>}
				</Footer>
			) : a.status === "moved" ? (
				<p className="dash-helper">This activity moved to the coming days. Find it on your roadmap.</p>
			) : (
				<>
					<section className="dash-task-controls" aria-label="Update activity">
						<h3>Record your progress</h3>
						<Footer>
							{!test &&
								(a.check ? (
									<DashButton kind={a.route ? "secondary" : "primary"} arrow="check" onClick={() => open({ mode: "check", id: a.id })}>
										Take the short check
									</DashButton>
								) : (
									<DashButton kind={a.route ? "secondary" : "primary"} arrow="check" onClick={() => void outcome("done")}>
										Mark complete
									</DashButton>
								))}
							<DashButton onClick={() => void outcome("skipped")}>Skip this activity</DashButton>
						</Footer>
					</section>
				</>
			)}
			{a.topic_id && <TopicHistory key={a.topic_id} topic={a.topic_id} />}
		</>,
		`${dayLabel(view.activities.includes(a) ? view.today : view.tomorrow, view.today)} · ${duration(a.minutes)}`,
	);
}

// ---------------------------------------------------------------- evening check-in

function MoodSlider({ value, onChange }: { value: number | null; onChange: (v: number) => void }) {
	const has = value !== null;
	const [label, pose] = has ? MOODS[value] : ["Choose a feeling", "calm-attentive" as const];
	return (
		<fieldset className="dash-mood-group">
			<legend id="dash-feeling-label">How did learning feel today?</legend>
			<div className="dash-mood-heading">
				<output htmlFor="dash-feeling">{label}</output>
				<Mascot pose={pose} className="dash-mood-buddy" />
			</div>
			<div className="dash-mood-track">
				<div className="dash-mood-stops" aria-hidden>
					{MOODS.map((_, i) => (
						<i key={i} className={i === value ? "is-selected" : ""} />
					))}
				</div>
				<input
					id="dash-feeling"
					type="range"
					min={0}
					max={4}
					step={1}
					value={has ? value : 2}
					aria-labelledby="dash-feeling-label"
					aria-valuetext={has ? label : "No feeling selected"}
					onChange={(e) => onChange(Number(e.target.value))}
					onClick={(e) => onChange(Number(e.currentTarget.value))}
					onKeyDown={(e) => {
						if (e.key === " " || e.key === "Enter") {
							e.preventDefault();
							onChange(Number(e.currentTarget.value));
						}
					}}
				/>
			</div>
			<div className="dash-mood-labels">
				{MOODS.map(([name], i) => (
					<button key={name} type="button" aria-pressed={i === value} onClick={() => onChange(i)}>
						{name}
					</button>
				))}
			</div>
		</fieldset>
	);
}

function CheckIn({ view, open, reload, say }: ViewProps) {
	const [reasons, setReasons] = useState<Record<string, Reason>>({});
	const [mood, setMood] = useState<number | null>(null);
	const [text, setText] = useState("");
	const [busy, setBusy] = useState(false);
	const record = view.record;
	const total = view.activities.length;
	const done = view.activities.filter((a) => a.status === "done" || a.status === "verified").length;
	const remaining = view.activities.filter((a) => a.status === "upcoming" || a.status === "partial");

	if (record) {
		const m = record.mood !== null ? MOODS[record.mood] : null;
		const titles = new Map(view.activities.map((a) => [a.id, a.title]));
		const reasonsList = Object.entries(record.reasons);
		return (
			<>
				{m && (
					<div className="dash-notice dash-with-buddy">
						<Mascot pose={m[1]} />
						<div>
							<h3>{m[0]}</h3>
							<p>How learning felt today</p>
						</div>
					</div>
				)}
				{record.note && <p className="dash-reflection-note">{record.note}</p>}
				{reasonsList.length > 0 && (
					<ul className="dash-simple-list">
						{reasonsList.map(([id, value]) => (
							<li key={id}>
								<strong>{titles.get(id) || "An activity"}</strong>
								<span>{REASONS.find(([k]) => k === value)?.[1] || value}</span>
							</li>
						))}
					</ul>
				)}
				<div className="dash-notice">
					<h3>Tomorrow’s plan</h3>
					{view.tomorrow_tasks.length ? (
						<ul className="dash-simple-list">
							{view.tomorrow_tasks.map((t) => (
								<li key={t.id}>
									<strong>{t.title}</strong>
									<span>{duration(t.minutes)}</span>
								</li>
							))}
						</ul>
					) : (
						<p>There’s nothing scheduled for tomorrow.</p>
					)}
				</div>
				{view.pattern && view.pattern.signature !== view.dismissal && (
					<div className="dash-notice">
						<h3>Would a change help?</h3>
						<p>{view.pattern.text}</p>
						<DashButton arrow="arrow" onClick={() => open({ mode: "fit" })}>
							Review my plan
						</DashButton>
					</div>
				)}
				<Footer>
					{remaining.length > 0 && (
						<DashButton kind="primary" arrow="arrow" onClick={() => open({ mode: "schedule" })}>
							Reschedule unfinished
						</DashButton>
					)}
					<DashLink to="/journey">See what’s next on My Journey</DashLink>
				</Footer>
			</>
		);
	}

	const submit = async (e: FormEvent) => {
		e.preventDefault();
		setBusy(true);
		try {
			await dashboardApi.checkIn({ mood, note: text.trim(), reasons });
			await reload();
			toast("Reflection saved.");
		} catch (err) {
			say(message(err));
		} finally {
			setBusy(false);
		}
	};
	const open_ = view.activities.filter((a) => a.status === "upcoming" || a.status === "partial" || a.status === "skipped");
	const distinct = (a: Activity) => (open_.filter((x) => x.title === a.title).length > 1 ? `${a.title} · ${a.category}` : a.title);
	return (
		<form onSubmit={(e) => void submit(e)}>
			<div className="dash-reflection-progress">
				<strong>
					{done}
					<small> / {total}</small>
				</strong>
				<div>
					<h3>Tasks completed</h3>
					<Bar value={done} max={total} label="Tasks complete" />
				</div>
			</div>
			{open_.length ? (
				<section className="dash-reflection-tasks">
					<h3>What happened with the remaining activities?</h3>
					{open_.map((a) => (
						<fieldset key={a.id} className="dash-reason">
							<legend>{distinct(a)}</legend>
							<div className="dash-chips">
								{REASONS.filter(([value]) => value !== "external" || (a.kind !== "extra" && !a.check)).map(([value, label]) => (
									<DashButton
										key={value}
										kind="chip"
										aria-pressed={reasons[a.id] === value}
										onClick={() =>
											setReasons((r) => {
												const next = { ...r };
												if (next[a.id] === value) delete next[a.id];
												else next[a.id] = value;
												return next;
											})
										}
									>
										{label}
									</DashButton>
								))}
							</div>
						</fieldset>
					))}
					<p className="dash-helper">“Did it elsewhere” counts the activity as complete.</p>
				</section>
			) : (
				<p className="dash-helper">There are no unfinished activities to review.</p>
			)}
			<MoodSlider value={mood} onChange={setMood} />
			<label className="dash-field">
				Anything else you’d like Kibo to know? <span>Optional</span>
				<textarea name="note" rows={3} maxLength={600} placeholder="A thought to carry into tomorrow…" value={text} onChange={(e) => setText(e.target.value)} />
			</label>
			<Footer>
				<Submit disabled={busy}>Finish check-in</Submit>
			</Footer>
			<p className="dash-helper">Your answers are optional.</p>
		</form>
	);
}

// ---------------------------------------------------------------- reschedule

function ScheduleView({ view, open, close, reload, say, out }: ViewProps & { out: Out }) {
	const remaining = view.activities.filter((a) => a.status === "upcoming" || a.status === "partial");
	const intro =
		remaining.length || view.missed_count
			? `${remaining.length ? `${remaining.length} ${remaining.length === 1 ? "activity" : "activities"} today · ${duration(remaining.reduce((s, a) => s + a.minutes, 0))}` : ""}${remaining.length && view.missed_count ? " · " : ""}${view.missed_count ? `${view.missed_count} from earlier days` : ""}`
			: "";
	return out("Reschedule unfinished", "Let’s fit this back in.", <Schedule view={view} open={open} close={close} reload={reload} say={say} empty={!remaining.length && !view.missed_count} />, intro);
}

function Schedule({ view, open, close, reload, say, empty }: Pick<ViewProps, "view" | "open" | "close" | "reload" | "say"> & { empty: boolean }) {
	const [preview, setPreview] = useState<ReschedulePreview | null>(null);
	const [option, setOption] = useState<"shift" | "compress" | null>(null);
	const [busy, setBusy] = useState(false);
	const [stale, setStale] = useState(false);
	const [round, setRound] = useState(0);
	useEffect(() => {
		if (empty) return;
		let live = true;
		dashboardApi.reschedulePreview().then(
			(p) => {
				if (!live) return;
				setPreview(p);
				setOption(p.recommended);
				setStale(false);
			},
			(e) => live && say(message(e)),
		);
		return () => {
			live = false;
		};
	}, [empty, say, round]);
	if (empty) return <p>There are no remaining activities to move.</p>;
	if (!preview) return <p className="dash-helper">Looking at your coming days…</p>;
	const labels = { shift: "Keep everything, finish a little later", compress: "Keep my finish date" };
	const describe = (o: ReschedulePreview["options"][number]) => {
		if (!o.offered) return `Not possible: ${o.why_not ?? "even the must-have work doesn’t fit"}.`;
		const finish = o.finish_date ? `Finish on ${formatDate(o.finish_date, { day: "numeric", month: "short" })}` : "";
		if (o.id === "shift") return `${finish}${preview.previous_finish && o.finish_date && o.finish_date > preview.previous_finish ? " · later than planned" : ""}`;
		return `${finish} · ${o.shortened} optional modules shortened, ${o.dropped} dropped`;
	};
	const draft = preview.options.find((o) => o.id === option);
	const apply = async () => {
		if (draft?.proposal_id == null) return;
		setBusy(true);
		try {
			const record = await dashboardApi.reschedule(draft.proposal_id);
			await reload();
			toast("Unfinished work rescheduled.");
			open({ mode: "adjustment", id: record.id });
		} catch (e) {
			if (isStale(e)) setStale(true);
			else say(message(e));
		} finally {
			setBusy(false);
		}
	};
	const refresh = () => {
		setPreview(null);
		setRound((r) => r + 1);
	};
	return (
		<>
			<fieldset className="dash-choice-list">
				<legend className="dash-visually-hidden">Rescheduling options</legend>
				{preview.options.map((o) => (
					<label key={o.id} className="dash-choice">
						<input type="radio" name="schedule" value={o.id} checked={o.id === option} disabled={!o.offered} onChange={() => setOption(o.id)} />
						<span>
							<strong>
								{labels[o.id]}
								{o.id === preview.recommended && <span className="dash-recommended">Recommended</span>}
							</strong>
							<small>{describe(o)}</small>
						</span>
					</label>
				))}
			</fieldset>
			{draft && <Chart draft={draft} today={view.today} />}
			{draft && draft.changes.length > 0 && (
				<div className="dash-notice">
					<h3>What changes</h3>
					<ul className="dash-simple-list">
						{draft.changes.slice(0, 6).map((c, i) => (
							<li key={i}>
								<strong>{c.title}</strong>
								<span>{c.change}</span>
							</li>
						))}
					</ul>
					<p>We checked your course self-study, the hours you set for each day, and your target date.</p>
				</div>
			)}
			{stale && <p className="dash-helper">Your roadmap changed since these options were worked out. Refresh them to see your coming days as they are now.</p>}
			<Footer>
				{stale ? (
					<DashButton kind="primary" arrow="arrow" onClick={refresh}>
						Refresh options
					</DashButton>
				) : (
					<DashButton kind="primary" arrow="arrow" disabled={!draft?.offered || draft.status !== "pending" || busy} onClick={() => void apply()}>
						Confirm reschedule
					</DashButton>
				)}
				<DashButton onClick={close}>Cancel</DashButton>
			</Footer>
		</>
	);
}

function Chart({ draft, today }: { draft: ReschedulePreview["options"][number]; today: string }) {
	const bars = draft.load.map((d) => {
		const extra = Math.max(0, d.after - d.before);
		return { key: d.date, base: d.after - extra, extra, prior: d.before };
	});
	const max = Math.max(60, ...bars.map((b) => Math.max(b.base + b.extra, b.prior)));
	return (
		<figure className="dash-schedule-chart">
			<figcaption>How your week would look</figcaption>
			<div className="dash-chart-bars">
				{bars.map((b) => (
					<div key={b.key} className="dash-chart-column" title={`${dayLabel(b.key, today)} · ${b.base} min existing, ${b.extra} min moved`}>
						<div className="dash-chart-track" role="img" aria-label={`${dayLabel(b.key, today)}, ${b.base} minutes existing, ${b.extra} minutes moved`}>
							<i style={{ "--base": `${(100 * b.base) / max}%`, "--extra": `${(100 * b.extra) / max}%` } as React.CSSProperties} />
						</div>
						<time dateTime={b.key}>{formatDate(b.key, { weekday: "short" })}</time>
					</div>
				))}
			</div>
			<p>
				<span>Existing plan</span>
				<span>Rescheduled work</span>
			</p>
		</figure>
	);
}

// ---------------------------------------------------------------- weekly learning check

function WeeklyView({ view, open, out }: ViewProps & { out: Out }) {
	const a = view.assessment;
	return out(
		"Weekly learning check",
		a.open ? "Let’s see what’s sticking." : "You checked every topic.",
		<>
			<div className="dash-weekly-overview">
				<div className="dash-weekly-meta">
					<span>
						<Icon name="clock" /> About 6 minutes
					</span>
					<span>
						{a.done} of {a.topics.length} topics checked
					</span>
				</div>
				<Bar value={a.done} max={a.topics.length} label="Weekly topics checked" />
				<WeeklyTopics assessment={a} onResult={(id) => open({ mode: "result", id })} />
			</div>
			<p className="dash-helper">
				{a.unlocked || !a.open ? "Your answers show which concepts to reinforce. You can stop and pick up where you left off." : `It’s a test of the week: it opens on ${formatDate(a.opens, { weekday: "long", day: "numeric", month: "short" })}.`}
			</p>
			<Footer>
				{a.open && !a.unlocked ? null : a.open ? (
					<DashButton kind="primary" arrow="arrow" onClick={() => open({ mode: "question", id: a.open! })}>
						{a.done ? "Continue weekly check" : "Start weekly check"}
					</DashButton>
				) : (
					<DashButton kind="primary" arrow="arrow" onClick={() => open({ mode: "recap" })}>
						View weekly recap
					</DashButton>
				)}
			</Footer>
		</>,
		a.track,
	);
}

function Question({ view, open, reload, say, id }: ViewProps & { id: string }) {
	const [qs, setQs] = useState<WeeklyQuestions | null>(null);
	const [answers, setAnswers] = useState<Record<string, string>>({});
	const [busy, setBusy] = useState(false);
	useEffect(() => {
		let live = true;
		dashboardApi.weeklyQuestions(id).then(
			(q) => live && setQs(q),
			(e) => live && say(message(e)),
		);
		return () => {
			live = false;
		};
	}, [id, say]);
	const submit = async (e: FormEvent) => {
		e.preventDefault();
		if (!qs) return;
		setBusy(true);
		try {
			await dashboardApi.weeklyAnswer(id, qs.questions.map((q) => ({ question_id: q.id, option_id: answers[q.id] })));
			await reload();
			open({ mode: "result", id });
		} catch (err) {
			say(message(err));
		} finally {
			setBusy(false);
		}
	};
	return (
		<>
			<Bar value={view.assessment.done} max={view.assessment.topics.length} label="Weekly topics checked" />
			{!qs ? (
				<p className="dash-helper">Choosing questions…</p>
			) : (
				<form className="dash-questions" onSubmit={(e) => void submit(e)}>
					{qs.questions.map((q, i) => (
						<fieldset key={q.id} className="dash-choice-list">
							<legend>
								<Markdown className="dash-md">{q.statement_md || q.title}</Markdown>
							</legend>
							{q.options.map((o) => (
								<label key={o.id} className="dash-choice">
									<input type="radio" name={`answer-${i}`} value={o.id} required checked={answers[q.id] === o.id} onChange={() => setAnswers((a) => ({ ...a, [q.id]: o.id }))} />
									<span>{o.text}</span>
								</label>
							))}
						</fieldset>
					))}
					<Footer>
						<Submit disabled={busy}>Check answer</Submit>
						<DashButton onClick={() => open({ mode: "weekly" })}>Back to topics</DashButton>
					</Footer>
				</form>
			)}
		</>
	);
}

function optionText(a: CheckedAnswer, id: string) {
	return a.options.find((o) => o.id === id)?.text ?? id;
}

function ResultView(props: ViewProps & { id: string; out: Out }) {
	const { view, open, out, close, id } = props;
	const a = view.assessment;
	const topic = a.topics.find((t) => t.id === id);
	if (!topic?.result) return WeeklyView(props);
	const r = topic.result;
	const correct = r.correct === r.total;
	return out(
		"Weekly learning check · Answer review",
		topic.name,
		<>
			<div className={`dash-answer-summary ${correct ? "is-correct" : "is-review"}`}>
				<Icon name={correct ? "check" : "info"} size={20} />
				<strong>
					{r.correct} of {r.total} correct
				</strong>
			</div>
			{r.answers.map((ans) => (
				<div key={ans.question_id} className="dash-answer-detail">
					<h3>
						<Markdown className="dash-md">{ans.prompt}</Markdown>
					</h3>
					<p>Your answer · {optionText(ans, ans.chosen)}</p>
					{!ans.correct && (
						<p>
							<strong>Correct answer · {optionText(ans, ans.answer)}</strong>
						</p>
					)}
					{ans.why && <p>{ans.why}</p>}
				</div>
			))}
			<Footer>
				{a.open ? (
					<DashButton kind="primary" arrow="arrow" onClick={() => open({ mode: "question", id: a.open! })}>
						Next topic
					</DashButton>
				) : (
					<DashButton kind="primary" arrow="arrow" onClick={() => open({ mode: "recap" })}>
						View weekly recap
					</DashButton>
				)}
				<DashButton onClick={() => open({ mode: "weekly" })}>Back to topics</DashButton>
				{!correct && (
					<DashLink to={topic.route} onClick={close}>
						Practise this topic
					</DashLink>
				)}
			</Footer>
		</>,
		correct ? "Checked successfully" : "Revisit this idea",
	);
}

function RecapView({ view, out }: ViewProps & { out: Out }) {
	const a = view.assessment;
	const assessed = a.topics.filter((t) => t.result);
	const correct = assessed.reduce((n, t) => n + t.result!.correct, 0);
	const asked = assessed.reduce((n, t) => n + t.result!.total, 0);
	const accuracy = asked ? Math.round((100 * correct) / asked) : null;
	const learned = view.streak.days.filter((d) => d.state === "learned").length;
	return out(
		"Weekly recap",
		"A look at your week.",
		<>
			<dl className="dash-recap-metrics">
				<div>
					<dt>Check accuracy</dt>
					<dd>{accuracy === null ? "—" : `${accuracy}%`}</dd>
				</div>
				<div>
					<dt>Topics assessed</dt>
					<dd>{assessed.length}</dd>
				</div>
				<div>
					<dt>Days with learning</dt>
					<dd>{learned}</dd>
				</div>
			</dl>
			<div className="dash-notice">
				<h3>Topics you learned this week</h3>
				{view.learned_topics.length ? (
					<ul className="dash-simple-list">
						{view.learned_topics.map((t) => (
							<li key={t.id}>
								<strong>{t.name}</strong>
								<span>
									{t.modules.length} {t.modules.length === 1 ? "module" : "modules"}
									{t.minutes ? ` · ${duration(t.minutes)}` : ""}
									{t.check ? ` · check ${t.check.correct} of ${t.check.total}` : ""}
								</span>
							</li>
						))}
					</ul>
				) : (
					<p>Modules you complete this week will appear here.</p>
				)}
			</div>
		</>,
		`Week of ${formatDate(a.monday, { day: "numeric", month: "long" })}`,
	);
}

function Example({ close, say, id, view }: ViewProps & { id: string }) {
	const [example, setExample] = useState<WorkedExample | null>(null);
	useEffect(() => {
		let live = true;
		dashboardApi.example(id).then(
			(e) => live && setExample(e),
			(e) => live && say(message(e)),
		);
		return () => {
			live = false;
		};
	}, [id, say]);
	const route = view.assessment.topics.find((t) => t.id === id)?.route ?? `/practice/quiz/${encodeURIComponent(id)}?count=5`;
	return (
		<>
			<div className="dash-notice">
				<p>One worked question from the question bank, with its answer and why.</p>
			</div>
			{example ? (
				<div className="dash-answer-detail">
					<h3>
						<Markdown className="dash-md">{example.prompt}</Markdown>
					</h3>
					<p>
						<strong>{example.answer}</strong>
					</p>
					{example.why && <p>{example.why}</p>}
				</div>
			) : (
				<p className="dash-helper">Finding an example…</p>
			)}
			<Footer>
				<DashLink to={route} kind="secondary" arrow="arrow" onClick={close}>
					Practise this topic
				</DashLink>
				<DashButton kind="primary" arrow="check" onClick={close}>
					Done
				</DashButton>
			</Footer>
		</>
	);
}

// ---------------------------------------------------------------- plan fit and adjustments

const EXPLANATION: Record<string, string> = {
	difficulty: "Worked example first",
	resource: "Written walkthrough",
	initiation: "Five-minute start",
	"short-start": "Five-minute start",
	estimate: "Estimate the steps first",
	goal: "Review the learning goal",
};

function Fit({ view, open, reload, say, fit }: ViewProps & { fit: Extract<Mode, { mode: "fit" }> }) {
	const animal = useMyBuddy();
	const [choice, setChoice] = useState<Friction | undefined>(fit.choice);
	const [busy, setBusy] = useState(false);
	const pattern = view.pattern && view.pattern.signature !== view.dismissal ? view.pattern : null;
	const description = pattern?.text || "Tell your buddy what’s making your learning plan hard to follow.";
	const target = fit.id || pattern?.task;
	const preview = async (e: FormEvent) => {
		e.preventDefault();
		if (!choice) return;
		try {
			const draft = await dashboardApi.fitPreview(choice, target);
			open({ mode: "fit", id: fit.id, choice, draft });
		} catch (err) {
			say(message(err));
		}
	};
	const apply = async () => {
		if (!fit.draft) return;
		setBusy(true);
		try {
			const record = await dashboardApi.fit(fit.draft.kind, fit.draft.task.id, pattern?.signature ?? "");
			await reload();
			toast("Plan adjustment saved.");
			open({ mode: "adjustment", id: record.id });
		} catch (err) {
			say(message(err));
		} finally {
			setBusy(false);
		}
	};
	if (fit.draft) {
		const d = fit.draft;
		return (
			<>
				<p className="dash-reply">{FRICTIONS[d.kind][0]}</p>
				<h3 className="dash-fit-task">{d.task.title}</h3>
				<div className="dash-compare">
					<div>
						<span>Current plan</span>
						<strong>Start the activity</strong>
						<p>
							{dayLabel(d.task.date, view.today)} · {duration(d.task.minutes)}
						</p>
					</div>
					<div className="dash-compare-after">
						<span>Proposed plan</span>
						<strong>{EXPLANATION[d.approach] || "New first step"}</strong>
						<p>{d.approach === "short-start" ? "Begin with one small example in the first five minutes." : d.approach === "estimate" ? "Break the activity into steps and estimate each one." : FRICTIONS[d.kind][1]}</p>
					</div>
				</div>
				<Footer>
					<DashButton kind="primary" arrow="arrow" disabled={busy} onClick={() => void apply()}>
						Try the adjusted plan
					</DashButton>
				</Footer>
			</>
		);
	}
	return (
		<>
			<div className="dash-dialogue">
				<span>
					<Mascot pose="calm-attentive" />
				</span>
				<div>
					<strong>{COMPANIONS[animal].name}</strong>
					<p>{description}</p>
				</div>
			</div>
			<form onSubmit={(e) => void preview(e)}>
				<fieldset className="dash-choice-list">
					<legend>What got in the way?</legend>
					{(Object.entries(FRICTIONS) as [Friction, [string, string]][]).map(([value, [label]]) => (
						<label key={value} className="dash-choice">
							<input type="radio" name="cause" value={value} required checked={choice === value} onChange={() => setChoice(value)} />
							<span>{label}</span>
						</label>
					))}
				</fieldset>
				<Footer>
					<Submit>Preview adjustment</Submit>
					{pattern?.weekly && <DashButton onClick={() => open({ mode: "weekly" })}>Open weekly check</DashButton>}
				</Footer>
			</form>
		</>
	);
}

function AdjustmentView({ view, close, reload, say, out, id }: ViewProps & { id: string; out: Out }) {
	const record = view.adjustments.find((a) => a.id === id);
	if (!record)
		return out(
			"Plan adjustments",
			"Change undone.",
			<Footer>
				<DashButton kind="primary" onClick={close}>
					Close
				</DashButton>
			</Footer>,
			"The previous plan is restored.",
		);
	const undo = async () => {
		try {
			await dashboardApi.undo(record.id);
			await reload();
			toast("Plan change undone.");
		} catch (e) {
			say(message(e));
		}
	};
	const activity: Activity | undefined = record.task && (view.activities.find((a) => a.id === record.task!.id) ?? { id: record.task.id, title: record.task.title, minutes: record.task.minutes, kind: "goal", category: record.task.category, class: null, topic_id: null, route: "", check: false, status: "upcoming" });
	return out(
		"Plan adjustments",
		"Here’s what changed.",
		<>
			<div className="dash-change-list">
				{record.kind === "move" ? (
					<section>
						<h3>Your roadmap</h3>
						{record.changes?.length ? (
							<ul className="dash-simple-list">
								{record.changes.map((c, i) => (
									<li key={i}>
										<strong>{c.title}</strong>
										<span>{c.change}</span>
									</li>
								))}
							</ul>
						) : (
							<p>Unfinished work moved to the coming days.</p>
						)}
					</section>
				) : (
					activity && (
						<section>
							<h3>{activity.title}</h3>
							<p>
								Before · {dayLabel(record.task!.date, view.today)} · {duration(record.task!.minutes)}
							</p>
							<Support view={view} activity={activity} />
						</section>
					)
				)}
			</div>
			<Footer>
				<DashButton kind="secondary" onClick={() => void undo()}>
					Undo this change
				</DashButton>
				<DashButton kind="primary" arrow="check" onClick={close}>
					Done
				</DashButton>
			</Footer>
		</>,
		record.summary,
	);
}

function Rate({ view, close, reload, say, id, title }: ViewProps & { id: string; title: string }) {
	const prior = view.ratings[id];
	const [rating, setRating] = useState<"helpful" | "improve" | undefined>(prior?.rating);
	const [reason, setReason] = useState(prior?.reason ?? "");
	const [note, setNote] = useState(prior?.note ?? "");
	const submit = async (e: FormEvent) => {
		e.preventDefault();
		if (!rating) return;
		try {
			await dashboardApi.rate({ entry_id: id, title, rating, reason: rating === "improve" ? reason : "", note: note.trim() });
			await reload();
			close();
			toast("Activity feedback saved.");
		} catch (err) {
			say(message(err));
		}
	};
	return (
		<form onSubmit={(e) => void submit(e)}>
			<fieldset className="dash-choice-list">
				<legend className="dash-visually-hidden">Your experience</legend>
				{(["helpful", "improve"] as const).map((v) => (
					<label key={v} className="dash-choice">
						<input type="radio" name="rating" value={v} required checked={rating === v} onChange={() => setRating(v)} />
						<span>{v === "helpful" ? "Helpful" : "Could be better"}</span>
					</label>
				))}
			</fieldset>
			<label className="dash-field" hidden={rating !== "improve"}>
				What would make it better? <span>Optional</span>
				<select name="reason" value={reason} onChange={(e) => setReason(e.target.value)}>
					<option value="">Choose a reason</option>
					{(Object.entries(FRICTIONS) as [Friction, [string, string]][]).map(([k, [label]]) => (
						<option key={k} value={k}>
							{label}
						</option>
					))}
				</select>
			</label>
			<label className="dash-field">
				Anything to add? <span>Optional</span>
				<textarea name="note" rows={3} maxLength={600} value={note} onChange={(e) => setNote(e.target.value)} />
			</label>
			<Footer>
				<Submit>Save feedback</Submit>
				<DashButton onClick={close}>Close</DashButton>
			</Footer>
		</form>
	);
}

// ---------------------------------------------------------------- the short check that completes a module

/**
 * A few bank questions on the module's topic (routes/plan.py). Passing completes the module as verified
 * mastery; otherwise it's recorded as partly done and the answers say what to revisit. A module without
 * questions falls back to marking it complete yourself.
 */
/** 0:42 */
const clock = (ms: number) => {
	const sec = Math.max(0, Math.floor(ms / 1000));
	return `${Math.floor(sec / 60)}:${String(sec % 60).padStart(2, "0")}`;
};
/** 42 s, 1 min 5 s */
const spoken = (ms: number) => {
	const sec = Math.max(0, Math.round(ms / 1000));
	return sec < 60 ? `${sec} s` : `${Math.floor(sec / 60)} min${sec % 60 ? ` ${sec % 60} s` : ""}`;
};

/** The short check that completes a module: one question at a time with a timer, nothing marked until the end, then
 * every question with the right answer and the time it took. */
function Check({ view, close, reload, say, id }: ViewProps & { id: string }) {
	const [check, setCheck] = useState<ModuleCheck | null>(null);
	const [missing, setMissing] = useState(false);
	const [answers, setAnswers] = useState<Record<string, string>>({});
	const [times, setTimes] = useState<Record<string, number>>({});
	const [index, setIndex] = useState(0);
	const [result, setResult] = useState<CheckResult | null>(null);
	const [round, setRound] = useState(0);
	const [busy, setBusy] = useState(false);
	// when the check and the question on screen began (performance.now), and the clock, ticking while answering
	const [checkAt, setCheckAt] = useState(0);
	const [questionAt, setQuestionAt] = useState(0);
	const [now, setNow] = useState(0);
	const activity = view.activities.find((a) => a.id === id);
	const running = !!check && !result;

	useEffect(() => {
		let live = true;
		dashboardApi.check(id).then(
			(c) => {
				if (!live) return;
				const t = performance.now();
				setCheckAt(t);
				setQuestionAt(t);
				setCheck(c);
			},
			(e) => {
				if (!live) return;
				if (e instanceof Error && "status" in e && e.status === 404) setMissing(true);
				else say(message(e));
			},
		);
		return () => {
			live = false;
		};
	}, [id, round, say]);
	useEffect(() => {
		if (!running) return;
		const t = window.setInterval(() => setNow(performance.now()), 500);
		return () => window.clearInterval(t);
	}, [running]);

	const q = check?.questions[index];
	const last = !!check && index + 1 >= check.questions.length;

	/** Leave the question on screen: its time so far is added to its total (a question can be visited again) */
	const leave = (to: number) => {
		const t = performance.now();
		const all = q ? { ...times, [q.id]: (times[q.id] ?? 0) + Math.round(t - questionAt) } : times;
		setTimes(all);
		setQuestionAt(t);
		setIndex(to);
		return all;
	};
	const next = async (e: FormEvent) => {
		e.preventDefault();
		if (!check || !q || !answers[q.id]) return;
		const all = leave(last ? index : index + 1);
		if (!last) return;
		setBusy(true);
		try {
			const r = await dashboardApi.checkAnswer(id, check.questions.map((x) => ({ question_id: x.id, option_id: answers[x.id], response_ms: all[x.id] })));
			// not passed: today it counts as partly done, so it stays the next best step
			if (!r.passed && activity && activity.status === "upcoming") await dashboardApi.outcome(id, "partial").catch(() => undefined);
			setResult(r);
			await reload();
			toast(r.passed ? "Module complete: verified mastery." : "Saved as partly done.");
		} catch (err) {
			say(message(err));
		} finally {
			setBusy(false);
		}
	};
	const again = () => {
		setResult(null);
		setAnswers({});
		setTimes({});
		setIndex(0);
		setCheck(null);
		setRound((n) => n + 1);
	};

	if (missing)
		return (
			<>
				<p>This module has no questions in the bank yet, so you can mark it complete yourself.</p>
				<Footer>
					<DashButton
						kind="primary"
						arrow="check"
						onClick={() =>
							void dashboardApi
								.outcome(id, "done")
								.then(reload)
								.then(() => {
									toast("Activity completed.");
									close();
								}, (e) => say(message(e)))
						}
					>
						Mark complete
					</DashButton>
					<DashButton onClick={close}>Cancel</DashButton>
				</Footer>
			</>
		);
	if (result) {
		const total = Object.values(times).reduce((a, b) => a + b, 0);
		return (
			<>
				<div className={`dash-answer-summary ${result.passed ? "is-correct" : "is-review"}`}>
					<Icon name={result.passed ? "shield" : "info"} size={20} />
					<strong>
						{result.correct} of {result.total} correct · {result.passed ? "Verified mastery" : `${result.pass} needed to complete it`} · {clock(total)} in all
					</strong>
				</div>
				{result.answers.map((ans, i) => (
					<div key={ans.question_id} className={`dash-answer-detail ${ans.correct ? "is-right" : "is-wrong"}`}>
						<p className="dash-answer-meta">
							Question {i + 1} · {ans.correct ? "Correct" : "Not quite"}
							{times[ans.question_id] !== undefined ? ` · ${spoken(times[ans.question_id])}` : ""}
						</p>
						<h3>
							<Markdown className="dash-md">{ans.prompt}</Markdown>
						</h3>
						<ul className="dash-answer-options">
							{ans.options.map((o) => {
								const mark = o.id === ans.answer ? "is-right" : o.id === ans.chosen ? "is-wrong" : "";
								return (
									<li key={o.id} className={mark}>
										<OptionText text={o.text} />
										{o.id === ans.answer ? <small>Right answer</small> : o.id === ans.chosen ? <small>Your answer</small> : null}
									</li>
								);
							})}
						</ul>
						{ans.why && <Markdown className="dash-md dash-answer-why">{ans.why}</Markdown>}
					</div>
				))}
				<Footer>
					{result.passed ? (
						<DashButton kind="primary" arrow="check" onClick={close}>
							Done
						</DashButton>
					) : (
						<>
							{activity?.route && (
								<DashLink to={activity.route} kind="primary" arrow="arrow" onClick={close}>
									Open on My Journey
								</DashLink>
							)}
							<DashButton kind="secondary" onClick={again}>
								Try again with new questions
							</DashButton>
							<DashButton onClick={close}>Close</DashButton>
						</>
					)}
				</Footer>
			</>
		);
	}
	if (!check || !q) return <p className="dash-helper">Choosing questions…</p>;
	return (
		<form className="dash-questions" onSubmit={(e) => void next(e)}>
			<div className="dash-weekly-meta">
				<span>
					Question {index + 1} of {check.questions.length} · {check.pass} correct to complete
				</span>
				<span className="dash-timer" aria-label={`Time on this question ${spoken(now - questionAt)}, in all ${spoken(now - checkAt)}`}>
					<span>⏱ {clock((times[q.id] ?? 0) + Math.max(0, now - questionAt))}</span>
					<span className="is-total">Total {clock(Math.max(0, now - checkAt))}</span>
				</span>
			</div>
			<div className="dash-check-steps" aria-hidden>
				{check.questions.map((x, i) => (
					<i key={x.id} className={i < index ? "is-done" : i === index ? "is-now" : ""} />
				))}
			</div>
			<fieldset key={q.id} className="dash-choice-list">
				<legend>
					<Markdown className="dash-md">{q.statement_md || q.title}</Markdown>
				</legend>
				{q.options.map((o) => (
					<label key={o.id} className="dash-choice">
						<input type="radio" name={`check-${q.id}`} value={o.id} required checked={answers[q.id] === o.id} onChange={() => setAnswers((a) => ({ ...a, [q.id]: o.id }))} />
						<OptionText text={o.text} />
					</label>
				))}
			</fieldset>
			<p className="dash-helper">You can go back and change an answer. You’ll see the right answers after the last question.</p>
			<Footer>
				<Submit disabled={busy || !answers[q.id]}>{busy ? "Checking…" : last ? "Finish and see answers" : "Next question"}</Submit>
				{index > 0 && (
					<DashButton kind="secondary" disabled={busy} onClick={() => leave(index - 1)}>
						Back
					</DashButton>
				)}
				<DashButton onClick={close}>Not yet</DashButton>
			</Footer>
		</form>
	);
}

/** Every scored quiz, test, check or practical on the activity's topic, newest first */
function TopicHistory({ topic }: { topic: string }) {
	const [rows, setRows] = useState<TopicScore[] | null>(null);
	useEffect(() => {
		let live = true;
		dashboardApi.topicHistory(topic).then(
			(r) => live && setRows(r),
			() => live && setRows([]),
		);
		return () => {
			live = false;
		};
	}, [topic]);
	return (
		<section className="dash-panel-rule">
			<h3>Your tests and quizzes on this topic</h3>
			{rows === null ? null : rows.length ? (
				<ul className="dash-simple-list">
					{rows.map((r, i) => (
						<li key={i}>
							<strong>{r.kind}</strong>
							<span>
								{formatDate(r.at.slice(0, 10), { day: "numeric", month: "short", year: "numeric" })} · {r.score}%
							</span>
						</li>
					))}
				</ul>
			) : (
				<p className="dash-helper">No tests or quizzes on this topic yet.</p>
			)}
		</section>
	);
}
