import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router";
import { ArrowRight, Bookmark, CalendarDays, Compass, FlaskConical, FolderOpen, ListChecks, Sparkles } from "lucide-react";
import { Button, ButtonLink, Input, Select } from "@/components/fork/ui";
import { keyOf } from "@/lib/calendar";
import { catalogueFor, type DemoId } from "@/lib/opportunities/catalogue";
import { EMPTY_STATE, useOpportunityState, type OpportunityState } from "@/lib/opportunities/decisions";
import { DEMO_AFTER_EXAMS, DEMO_NEXT_WINDOW, DEMO_START, DEMOS, demoId, demoProfile } from "@/lib/opportunities/demo";
import { useOpportunityProfile } from "@/lib/opportunities/live";
import { previewPlan, type PlanOption } from "@/lib/opportunities/preview";
import {
	criteriaProgress,
	cyclesFor,
	evidenceSnapshot,
	evidenceWithOutcomes,
	fullDate,
	hours,
	laterDate,
	OUTCOMES,
	plannedWeeks,
	recommend,
	score,
	type Decision,
	type Match,
	type Outcome,
} from "@/lib/opportunities/radar";
import { toast } from "@/lib/toast";
import CampusProjects from "@/pages/studio";
import CampusItem from "@/pages/studio/item";
import { useAuthStore } from "@/store/auth";
import Catalogue from "./catalogue";
import OpportunityDetail from "./detail";
import { BuddyDialog, OutcomeDialog, TradeOffDialog, WhyDialog } from "./dialogs";
import { Blank, ProjectShortcuts, Recommendation, SectionHeading, StudentContext } from "./parts";
import OpportunityPlan from "./plan";
import Timeline from "./timeline";

const TABS = [
	["for-you", "For you", Compass, "For you"],
	["projects", "Projects & faculty", FolderOpen, "Projects"],
	["timeline", "Window timeline", CalendarDays, "Timeline"],
	["catalogue", "Catalogue", Bookmark, "Catalogue"],
	["plan", "Your plan", ListChecks, "Your plan"],
] as const;
type Tab = (typeof TABS)[number][0];
type DialogState = { kind: "why" | "trade" | "outcome"; id: string } | { kind: "buddy"; id?: string };

function withLog(state: OpportunityState, date: string, title: string, reason: string): OpportunityState {
	return { ...state, log: [{ id: `${state.revision + 1}-${date}`, date, title, reason }, ...state.log] };
}

export default function Opportunities() {
	const user = useAuthStore((state) => state.user);
	const { id } = useParams();
	const [params] = useSearchParams();
	const demo = demoId(params.get("demo"));
	if (!user) return null;
	if (id && !/^OPP-\d+$/.test(id)) return <CampusItem />;
	return <Workspace key={`${user.id}-${demo ?? "student"}`} account={user.id} name={user.name} demo={demo} id={id} />;
}

function Workspace({ account, name, demo, id }: { account: number; name: string; demo?: DemoId; id?: string }) {
	const [params] = useSearchParams();
	const [state, update] = useOpportunityState(account, demo);
	const [dialog, setDialog] = useState<DialogState>();
	const [calendarToday] = useState(() => keyOf(new Date()));
	const requestedTab = params.get("tab") === "catalogue" && params.has("collection") ? "projects" : params.get("tab");
	const tab = TABS.find(([key]) => key === requestedTab)?.[0] ?? "for-you";
	const live = useOpportunityProfile(name, !demo && tab !== "projects");
	const items = useMemo(() => catalogueFor(demo), [demo]);
	const base = useMemo(() => (demo ? demoProfile(demo, state) : live.profile), [demo, live.profile, state]);
	const profile = useMemo(
		() => base && { ...base, evidence: evidenceWithOutcomes(base, items, state.decisions) },
		[base, items, state.decisions],
	);
	const today = profile?.today ?? calendarToday;
	const criteria = criteriaProgress(items, state.decisions, profile?.domain ?? null, today);
	const weeks = profile ? plannedWeeks(profile, state.decisions) : [];
	const matches = profile
		? items.filter((item) => item.domain === profile.domain).map((item) => score(item, profile, weeks, state.decisions, criteria))
		: [];
	const recommended = profile ? recommend(matches, profile, state.decisions) : [];
	const matchFor = (key: string) => recommended.find((match) => match.item.id === key) ?? matches.find((match) => match.item.id === key);
	const item = items.find((entry) => entry.id === id);
	const detail = item && matchFor(item.id);
	const close = () => setDialog(undefined);

	useEffect(() => {
		window.scrollTo({ top: 0, behavior: "instant" });
	}, [id, tab]);

	const url = (next: Tab = tab, options: { detail?: string; focus?: string; collection?: string; demo?: DemoId | null } = {}) => {
		const values = new URLSearchParams();
		if (next !== "for-you") values.set("tab", next);
		const scenario = options.demo === null ? undefined : (options.demo ?? demo);
		if (scenario) values.set("demo", scenario);
		if (options.focus) values.set("focus", options.focus);
		if (options.collection) values.set("collection", options.collection);
		return `/opportunities${options.detail ? `/${encodeURIComponent(options.detail)}` : ""}${values.size ? `?${values}` : ""}`;
	};
	const toDetail = (id: string) => url(tab, { detail: id });
	const change = (id: string, edit: (decision: Decision) => Decision) =>
		update((current) => ({ ...current, decisions: { ...current.decisions, [id]: edit(current.decisions[id] ?? {}) } }));
	const save = (id: string) => {
		let added = false;
		change(id, (previous) => {
			added = !previous.saved;
			return { ...previous, saved: added };
		});
		toast(added ? "Saved to your window timeline." : "Removed from saved opportunities.");
	};
	const dismiss = (match: Match) => {
		if (!profile) return;
		change(match.item.id, (previous) => ({
			...previous,
			dismissed: { at: today, snapshot: evidenceSnapshot(match.item, profile) },
			reminder: undefined,
		}));
		toast("Recommendation dismissed. You can restore it in Your plan.");
	};
	const remind = (match: Match) => {
		if (!match.reminder) return;
		const id = match.item.id;
		const date = match.reminder;
		update((current) =>
			withLog(
				{ ...current, decisions: { ...current.decisions, [id]: { ...current.decisions[id], reminder: date } } },
				today,
				`Reminder set for ${match.item.name}`,
				`Review it on ${fullDate(date)}.`,
			),
		);
		toast(`Reminder saved for ${fullDate(date)}.`);
	};
	const previewFor = (match: Match) => {
		const next = cyclesFor(match.item, today).find(
			(cycle) => cycle.opens > ((match.mode === "prepare" ? match.prepCycle?.closes : match.cycle?.closes) ?? today),
		);
		return profile && previewPlan(match, profile, weeks, next);
	};
	const commit = (match: Match, option: PlanOption) => {
		if (option.reason || (!option.schedule && !option.reminder)) return;
		const id = match.item.id;
		const preparing = match.mode === "prepare";
		const milestone = option.schedule?.milestone;
		const applied = update((current) => {
			const record = current.decisions[id] ?? {};
			if (current.revision !== state.revision || (preparing ? record.prep : record.participation)) return current;
			const code = preparing ? "prep" : "participation";
			const title = milestone ? `${preparing ? "Prep added" : "Milestone added"} · ${match.item.name}` : `Deferred ${match.item.name}`;
			const shift = milestone?.shifts[0];
			const reason = milestone
				? shift
					? `${shift.title} moves to the week of ${fullDate(shift.to)} to make room.`
					: `Scheduled ${fullDate(milestone.start)} – ${fullDate(milestone.end)} within your weekly budget.`
				: `Revisit on ${fullDate(option.reminder!)}.`;
			const decision = { ...record, dismissed: undefined, reminder: option.reminder, ...(milestone ? { [code]: milestone } : {}) };
			return withLog({ ...current, decisions: { ...current.decisions, [id]: decision } }, today, title, reason);
		});
		if (applied) {
			close();
			toast(
				milestone
					? `${preparing ? "Prep" : "Milestone"} added to your opportunity plan. ${hours(option.schedule!.tightest)} free in the busiest week.`
					: `Deferred until ${fullDate(option.reminder!)}.`,
			);
		} else {
			close();
			toast("Your decisions changed. Open the plan preview again.");
		}
	};
	const plan = (match: Match) => {
		const preview = previewFor(match);
		if (preview?.direct) commit(match, preview.options[0]);
		else if (preview) setDialog({ kind: "trade", id: match.item.id });
	};
	const complete = (id: string) => {
		const applied = update((current) => {
			const record = current.decisions[id];
			if (!record?.prep || record.prep.completed) return current;
			const date = demo ? laterDate(today, record.prep.end) : today;
			const decisions = { ...current.decisions, [id]: { ...record, prep: { ...record.prep, completed: date } } };
			return withLog(
				{ ...current, decisions, date: demo ? date : current.date },
				date,
				`Prep completed · ${record.prep.name}`,
				demo === "diya" && id === "OPP-014"
					? "The demo Git assessment is now part of Diya’s skill evidence."
					: "Preparation marked complete.",
			);
		});
		if (applied) toast("Preparation marked complete.");
	};
	const logOutcome = (id: string, outcome: Outcome) => {
		const item = items.find((entry) => entry.id === id);
		if (!item) return;
		const applied = update((current) => {
			const record = current.decisions[id];
			if (!record?.participation) return current;
			return withLog(
				{ ...current, decisions: { ...current.decisions, [id]: { ...record, outcome } } },
				today,
				`${OUTCOMES[outcome.status]} · ${item.name}`,
				outcome.link && outcome.status !== "registered"
					? "Outcome recorded with an evidence link."
					: "Progress recorded in your opportunity plan.",
			);
		});
		if (applied) {
			close();
			toast("Outcome saved to your opportunity plan.");
		}
	};

	const actions = (id: string, match?: Match) => {
		const record = state.decisions[id];
		const inPlan = record?.participation || (record?.prep && !record.prep.completed);
		const isDismissed = !!(record?.dismissed && profile && match && record.dismissed.snapshot === evidenceSnapshot(match.item, profile));
		const hasReminder = record?.reminder && record.reminder > today;
		const visible = match?.eligibility.every((row) => row.pass) && !isDismissed;
		return (
			<>
				{inPlan ? (
					<ButtonLink size="sm" to={url("plan")} className="opp-primary">
						View in your plan <ArrowRight size={13} aria-hidden />
					</ButtonLink>
				) : visible && match && (match.mode === "act" || match.mode === "prepare") ? (
					<Button size="sm" className="opp-primary" onClick={() => plan(match)}>
						{match.mode === "act" ? "Add to roadmap" : "Add prep to roadmap"}
					</Button>
				) : visible && match?.mode === "later" && match.reminder ? (
					<Button size="sm" className="opp-primary" disabled={!!hasReminder} onClick={() => remind(match)}>
						{hasReminder ? "Reminder set" : "Remind me"}
					</Button>
				) : null}
				<Button variant="secondary" size="sm" aria-pressed={!!record?.saved} onClick={() => save(id)}>
					<Bookmark size={13} fill={record?.saved ? "currentColor" : "none"} aria-hidden />
					{record?.saved ? "Saved" : match?.mode === "know" || !match ? "Save to timeline" : "Save"}
				</Button>
				{visible && match?.mode === "know" && (
					<Link className="opp-text-link" to={url("timeline", { focus: id })}>
						View window
					</Link>
				)}
				{!inPlan && visible && match && (
					<Button size="sm" variant="ghost" onClick={() => dismiss(match)}>
						Dismiss
					</Button>
				)}
				{!inPlan && visible && match && match.mode !== "act" && (
					<button className="opp-text-link" type="button" onClick={() => setDialog({ kind: "why", id })}>
						Why not Act now?
					</button>
				)}
				{isDismissed && (
					<Button size="sm" variant="ghost" onClick={() => change(id, (previous) => ({ ...previous, dismissed: undefined }))}>
						Restore recommendation
					</Button>
				)}
			</>
		);
	};

	const modalItem = items.find((entry) => entry.id === dialog?.id);
	const modalMatch = dialog?.id ? matchFor(dialog.id) : undefined;
	const preview = dialog?.kind === "trade" && modalMatch ? previewFor(modalMatch) : undefined;
	return (
		<div className="fork-container opp-container">
			<div className="fork-page opportunities">
				{id ? (
					item ? (
						<OpportunityDetail
							item={item}
							match={detail}
							profile={profile}
							back={url(tab)}
							actions={actions(id, detail)}
							ask={() => setDialog({ kind: "buddy", id })}
						/>
					) : (
						<Blank title="Opportunity unavailable">
							<ButtonLink to={url("catalogue")} variant="secondary">
								Back to the catalogue
							</ButtonLink>
						</Blank>
					)
				) : (
					<>
						<header className="opp-hero">
							<div className="opp-hero-copy">
								<h1 className="h1">Opportunities</h1>
								<p>Find your next project, competition or faculty mentor.</p>
								<Button variant="secondary" size="sm" onClick={() => setDialog({ kind: "buddy" })}>
									<Sparkles size={15} aria-hidden /> Ask about opportunities
								</Button>
							</div>
							<img className="opp-hero-art" src="/fork/journey/discovery.webp" alt="" width={300} height={200} decoding="async" />
						</header>
						<div className="opp-nav-row">
							<nav className="opp-nav" aria-label="Opportunities views">
								{TABS.map(([key, label, Icon, short]) => (
									<Link key={key} to={url(key)} aria-current={tab === key ? "page" : undefined} aria-label={label}>
										<Icon size={16} aria-hidden />
										<span className="opp-tab-label">{label}</span>
										<span className="opp-tab-short">{short}</span>
									</Link>
								))}
							</nav>
							<Link
								className="opp-demo-link opp-text-link"
								to={demo ? url(tab, { demo: null }) : url("for-you", { demo: "diya" })}
							>
								<FlaskConical size={15} aria-hidden />
								{demo ? "Exit demo" : "Try a demo"}
							</Link>
						</div>
						{demo && tab !== "projects" && (
							<DemoControls
								demo={demo}
								state={state}
								today={today}
								onDemo={(id) => url(tab, { demo: id })}
								changeDate={(date) => update((current) => ({ ...current, date }))}
								applyEvent={() =>
									update((current) =>
										demo === "aarav"
											? { ...current, weakCheck: !current.weakCheck }
											: { ...current, improved: !current.improved },
									)
								}
								complete={() => complete("OPP-014")}
								reset={() => {
									update(() => EMPTY_STATE);
									close();
								}}
							/>
						)}
						{tab === "for-you" && (
							<>
								{profile ? (
									<div className="opp-grid">
										<section className="opp-stack">
											<SectionHeading title="For you now" detail={fullDate(today)} />
											{recommended.length ? (
												recommended.map((match) => (
													<Recommendation
														key={match.item.id}
														match={match}
														decision={state.decisions[match.item.id]}
														to={toDetail(match.item.id)}
														actions={actions(match.item.id, match)}
													/>
												))
											) : (
												<Blank title={profile.domain ? "You’re all caught up" : "Explore the catalogue"}>
													<p>
														{profile.domain
															? "New suggestions appear as your skills, windows or available time change."
															: "Browse the catalogue for opportunities beyond your current goal."}
													</p>
													<ButtonLink to={url("catalogue")} size="sm" variant="secondary">
														Browse catalogue <ArrowRight size={13} aria-hidden />
													</ButtonLink>
												</Blank>
											)}
											{recommended.length > 0 && (
												<details className="opp-ranking">
													<summary>How FORK chose these</summary>
													<p>
														FORK checks eligibility, skills and free time across {matches.length} entries. It shows
														your strongest actionable match first and fills the remaining slots with different types
														of opportunities.
													</p>
												</details>
											)}
										</section>
										<aside className="opp-stack">
											<StudentContext profile={profile} weeks={weeks} criteria={criteria} />
											<ProjectShortcuts to={(collection) => url("projects", { collection })} />
										</aside>
									</div>
								) : live.error ? (
									<Blank title="Recommendations are unavailable">
										<p role="alert">{live.error}</p>
										<div className="opp-actions">
											<Button variant="secondary" size="sm" onClick={live.retry}>
												Try again
											</Button>
											<ButtonLink to={url("catalogue")} variant="secondary" size="sm">
												Browse catalogue
											</ButtonLink>
										</div>
									</Blank>
								) : (
									<p role="status" className="opp-meta">
										Loading your recommendations…
									</p>
								)}
							</>
						)}
						{tab === "projects" && <CampusProjects />}
						{tab === "timeline" && (
							<Timeline
								key={params.get("focus") ?? "timeline"}
								items={items}
								today={today}
								profile={profile}
								decisions={state.decisions}
								focus={params.get("focus") ?? undefined}
								to={toDetail}
							/>
						)}
						{tab === "catalogue" && <Catalogue items={items} today={today} decisions={state.decisions} to={toDetail} save={save} />}
						{tab === "plan" && (
							<OpportunityPlan
								items={items}
								model={state}
								profile={profile}
								weeks={weeks}
								to={toDetail}
								restore={(id, kind) => change(id, (previous) => ({ ...previous, [kind]: undefined }))}
								complete={complete}
								outcome={(id) => setDialog({ kind: "outcome", id })}
							/>
						)}
					</>
				)}
				{dialog?.kind === "why" && modalMatch && <WhyDialog match={modalMatch} details={toDetail(modalMatch.item.id)} onClose={close} />}
				{dialog?.kind === "trade" && preview && profile && (
					<TradeOffDialog
						key={`${dialog.id}-${state.revision}`}
						preview={preview}
						profile={profile}
						confirm={(option) => commit(preview.match, option)}
						onClose={close}
					/>
				)}
				{dialog?.kind === "outcome" && modalItem && (
					<OutcomeDialog
						item={modalItem}
						latest={state.decisions[modalItem.id]?.outcome}
						lighter={state.decisions[modalItem.id]?.participation?.lighter}
						today={today}
						onSave={(outcome) => logOutcome(modalItem.id, outcome)}
						onClose={close}
					/>
				)}
				{dialog?.kind === "buddy" && (
					<BuddyDialog item={modalItem} items={items} recommended={recommended} to={toDetail} onClose={close} />
				)}
			</div>
		</div>
	);
}

function DemoControls({
	demo,
	state,
	today,
	onDemo,
	changeDate,
	applyEvent,
	complete,
	reset,
}: {
	demo: DemoId;
	state: OpportunityState;
	today: string;
	onDemo: (id: DemoId) => string;
	changeDate: (date: string) => void;
	applyEvent: () => void;
	complete: () => void;
	reset: () => void;
}) {
	const prep = state.decisions["OPP-014"]?.prep;
	const navigate = useNavigate();
	return (
		<details className="opp-demo" open>
			<summary>
				<FlaskConical size={16} aria-hidden />
				<strong>Demo scenario</strong>
				<span>{DEMOS[demo].label}</span>
			</summary>
			<div className="opp-demo-controls">
				<label className="opp-demo-field">
					<span>Demo student</span>
					<Select value={demo} onChange={(event) => void navigate(onDemo(event.target.value as DemoId))}>
						{Object.entries(DEMOS).map(([id, person]) => (
							<option value={id} key={id}>
								{person.name}
							</option>
						))}
					</Select>
				</label>
				<div className="opp-demo-field">
					<label htmlFor="opportunity-date">Simulated date</label>
					<Input
						id="opportunity-date"
						type="date"
						min={DEMO_START}
						max="2029-12-31"
						value={today}
						onChange={(event) => {
							if (event.target.value && event.target.validity.valid) changeDate(event.target.value);
						}}
					/>
				</div>
				<div className="opp-actions">
					{demo === "diya" && (
						<>
							<Button variant="secondary" size="sm" disabled={!prep || !!prep.completed} onClick={complete}>
								Complete Git prep
							</Button>
							<Button
								variant="secondary"
								size="sm"
								disabled={today === DEMO_NEXT_WINDOW}
								onClick={() => changeDate(DEMO_NEXT_WINDOW)}
							>
								Jump to next window
							</Button>
						</>
					)}
					{demo === "aarav" && (
						<>
							<Button
								variant="secondary"
								size="sm"
								disabled={today === DEMO_AFTER_EXAMS}
								onClick={() => changeDate(DEMO_AFTER_EXAMS)}
							>
								Jump past mid-sems
							</Button>
							{today >= DEMO_AFTER_EXAMS && (
								<Button variant="secondary" size="sm" aria-pressed={!!state.weakCheck} onClick={applyEvent}>
									{state.weakCheck ? "Restore strong check" : "Simulate weaker check"}
								</Button>
							)}
						</>
					)}
					{demo === "kabir" && (
						<Button variant="secondary" size="sm" aria-pressed={!!state.improved} onClick={applyEvent}>
							{state.improved ? "Restore initial CPI" : "Simulate a higher CPI"}
						</Button>
					)}
					<Button variant="ghost" size="sm" onClick={reset}>
						Reset demo
					</Button>
				</div>
			</div>
		</details>
	);
}
