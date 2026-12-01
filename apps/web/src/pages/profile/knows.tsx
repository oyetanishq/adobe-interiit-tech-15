/**
 * What Kibo knows (/profile/knows, strategy B8): every fact Kibo uses to plan for the student, in five groups — the
 * goal, what the answers show, preferences, what My Buddy remembers, and the academic record. Each fact shows its
 * value, where it came from, its date and its state, and a way to correct it where the student owns it:
 * - the goal, date and weekly time change the roadmap, so "Change" only makes a preview, decided on the usual card;
 * - evidence can't be edited: test it again, or say "I already know this" (a short verification quiz is proposed);
 * - preferences are saved as onboarding saves them; buddy memory is edited or deleted fact by fact (dated revisions);
 * - the academic record is the institute's: an admin corrects it.
 * Two more groups (strategy B16, B17): the institute rules Kibo uses, each with whether it is verified, when it was
 * last checked and whether it holds this term; and Privacy & data, where the student turns long-term memory, the
 * buddy speaking first and kept check-in moods on or off, and downloads everything Kibo keeps.
 * Each fact has an id (#goal, #skill-…, #topic-…, #pref-…, #memory-…), so another page can link straight to it.
 * In the Profile look (fork-page.css, profile.css), with Mastery's pills (mastery.css); styles/knows.css adds the rows.
 */
import { useCallback, useEffect, useState, type ReactNode } from "react";
import { Link } from "react-router";
import { ChevronDown } from "lucide-react";
import { CalmButton, CalmDialog } from "@/components/calm";
import { Decision } from "@/components/buddy/chat";
import { domainFor, levels, practiceOptions, preferenceOptions } from "@/lib/calm-catalog";
import {
	knowsApi,
	type ConsentScope,
	type EvidenceSkill,
	type Fact,
	type FactSource,
	type FactState,
	type GoalChange,
	type GoalPick,
	type LearnerModel,
	type MemoryNote,
	type OfficialRule,
	type OfficialStatus,
	type OtherGoal,
	type PreferenceUpdate,
	type ProfileSection,
} from "@/lib/knows";
import { fmtDate, learnApi, type OnboardingState, type PreferenceNotes, type Proposal } from "@/lib/learn";
import { DayTargets } from "@/pages/onboarding/week";
import { PreferenceDialog } from "@/pages/profile";
import "@/styles/mastery.css";
import "@/styles/knows.css";

const message = (err: unknown, fallback: string) => (err instanceof Error ? err.message : fallback);

const STATE: Record<FactState, [string, string]> = {
	CURRENT: ["Current", "done"],
	STALE: ["May be out of date", "soon"],
	CONFLICT: ["Two sources disagree", "alert"],
	UNKNOWN: ["Not known yet", "faint"],
};
const SOURCE: Record<FactSource, string> = {
	you: "You told Kibo",
	you_accepted: "You accepted a change",
	student: "You corrected it",
	asked: "You asked My Buddy to remember it",
	buddy: "My Buddy noted it in a chat",
	default: "Kibo’s default",
	institute: "Institute record",
	admin: "Institute record, corrected by an admin",
	rules: "Institute rules on file",
};
const OFFICIAL: Record<OfficialStatus, [string, string]> = {
	VERIFIED: ["Verified", "done"],
	ASSUMED: ["Assumed", "soon"],
	PLACEHOLDER: ["Placeholder", "faint"],
	STALE: ["Out of date", "alert"],
};
const LEVEL: Record<string, string> = { beginner: "Beginner", intermediate: "Intermediate", advanced: "Advanced" };
const STYLE_LABEL: Record<string, string> = Object.fromEntries([...practiceOptions.map(([id, label]) => [id, label]), ["start", "Where to start"]]);
const VOICE: Record<string, string> = { quiet: "Quiet (once a day at most)", normal: "Normal (up to 3 a day)", chatty: "Chatty (up to 5 a day)" };
const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

function StatePill({ state }: { state: FactState }) {
	const [label, tone] = STATE[state];
	return <span className={`mst-pill is-${tone}`}>{label}</span>;
}

/** "Institute record · 3 Nov 2026" */
function Meta({ source, date }: { source: FactSource; date: string | null }) {
	return (
		<small className="knows-meta">
			{SOURCE[source]}
			{date ? ` · ${fmtDate(date)}` : ""}
		</small>
	);
}

/** One fact: label and value, where it came from and when, its state, and what the student can do about it */
function Row({ id, label, value, source, date, state, note, pill, children }: { id: string; label: string; value: ReactNode; source: FactSource | null; date: string | null; state: FactState; note?: string | null; pill?: ReactNode; children?: ReactNode }) {
	return (
		<li id={id} className="knows-row">
			<div className="knows-fact">
				<span className="knows-label">{label}</span>
				<span className="knows-value">{value}</span>
				{source && (state !== "UNKNOWN" || source === "default") && <Meta source={source} date={date} />}
				{note && <small className="knows-note">{note}</small>}
			</div>
			<div className="knows-side">
				{pill ?? <StatePill state={state} />}
				{children && <div className="knows-actions">{children}</div>}
			</div>
		</li>
	);
}

function Section({ id, title, intro, children }: { id: string; title: string; intro: ReactNode; children: ReactNode }) {
	return (
		<section id={id} className="card knows-card" aria-labelledby={`${id}-title`}>
			<h3 id={`${id}-title`}>{title}</h3>
			<p className="sub">{intro}</p>
			{children}
		</section>
	);
}

const hours = (mins: number[]) => {
	const total = mins.reduce((a, b) => a + b, 0);
	return `${Math.round((total / 60) * 10) / 10} h a week · ${mins.map((m, i) => `${DAYS[i]} ${m ? `${Math.round((m / 60) * 10) / 10} h` : "off"}`).join(", ")}`;
};

export default function WhatKiboKnows() {
	const [data, setData] = useState<LearnerModel | null>(null);
	const [onboarding, setOnboarding] = useState<OnboardingState | null>(null);
	const [error, setError] = useState<string | null>(null);
	const load = useCallback(() => {
		Promise.all([knowsApi.get(), learnApi.onboarding()]).then(
			([d, o]) => {
				setData(d);
				setOnboarding(o);
				setError(null);
			},
			(err: unknown) => setError(message(err, "Couldn’t load what Kibo knows")),
		);
	}, []);
	useEffect(load, [load]);
	// a fact linked from another page (#topic-…): open its skill and scroll to it once the page is in
	useEffect(() => {
		if (!data || !location.hash) return;
		document.getElementById(decodeURIComponent(location.hash.slice(1)))?.scrollIntoView({ block: "center" });
	}, [data]);

	return (
		<div className="fork-container">
			<div className="fork-page fork-profile knows">
				<div className="view-header">
					<div>
						<div className="eyebrow">
							<span className="dot" />
							<Link to="/profile">Your profile</Link>
						</div>
						<h1 className="h1">What Kibo knows.</h1>
						<p className="sub" style={{ margin: "4px 0 8px" }}>
							Everything Kibo uses to plan for you: where it came from, when, and if it still holds. If something is wrong, fix it here.
						</p>
					</div>
				</div>
				<ul className="knows-legend" aria-label="What the labels mean">
					<li>
						<StatePill state="CURRENT" /> Kibo is using it.
					</li>
					<li>
						<StatePill state="STALE" /> It is old or due a re-check. Kibo still uses it.
					</li>
					<li>
						<StatePill state="CONFLICT" /> What you said and what your answers show don’t match.
					</li>
					<li>
						<StatePill state="UNKNOWN" /> Nothing yet.
					</li>
				</ul>
				{error && (
					<p className="profile-note" role="alert">
						{error}
					</p>
				)}
				{!data && !error && <p className="sub">Loading…</p>}
				{data && onboarding && (
					<div className="knows-stack">
						<GoalGroup facts={data.goal} onChanged={load} />
						<EvidenceGroup skills={data.evidence} />
						<PreferenceGroup facts={data.preferences} skills={data.evidence} onboarding={onboarding} onSaved={load} />
						<MemoryGroup notes={data.memory.notes} profile={data.memory.profile} onChanged={load} />
						{data.record && <RecordGroup record={data.record} />}
						<RulesGroup rules={data.rules} />
						<PrivacyGroup scopes={data.privacy} hasMemory={data.memory.notes.length > 0} onChanged={load} />
					</div>
				)}
			</div>
		</div>
	);
}

// ---------------------------------------------------------------- goal

/** Make a preview of a change and show it as the usual card: nothing changes until the student applies it */
function ProposeDialog({ title, intro, children, onClose, onDecided }: { title: string; intro: string; children: (ask: (c: GoalChange) => void, busy: boolean) => ReactNode; onClose: () => void; onDecided: () => void }) {
	const [proposal, setProposal] = useState<Proposal | null>(null);
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);
	const ask = (c: GoalChange) => {
		setBusy(true);
		setError(null);
		knowsApi.propose(c).then(
			(p) => {
				setProposal(p);
				setBusy(false);
			},
			(err: unknown) => {
				setError(message(err, "Couldn’t work out the change"));
				setBusy(false);
			},
		);
	};
	return (
		<CalmDialog open onClose={onClose} title={title}>
			{proposal ? (
				<div className="knows-decision">
					<Decision proposal={proposal} onDecided={(accepted) => accepted && onDecided()} />
				</div>
			) : (
				<>
					<p className="cw-muted">{intro}</p>
					{children(ask, busy)}
				</>
			)}
			{error && (
				<p className="cw-muted" role="alert">
					{error}
				</p>
			)}
		</CalmDialog>
	);
}

function GoalGroup({ facts, onChanged }: { facts: Fact[]; onChanged: () => void }) {
	const [editing, setEditing] = useState<string | null>(null);
	const by = Object.fromEntries(facts.map((f) => [f.key, f]));
	const goal = by.goal as Fact<string | null>;
	const date = by.hard_date as Fact<string | null>;
	const week = by.weekday_minutes as Fact<number[] | null>;
	const others = by.goals as Fact<OtherGoal[]> | undefined;
	const nameOf = (id: string) => goal.options?.find((o) => o.id === id)?.name ?? id;
	const change = (key: string) => (
		<button type="button" className="link" onClick={() => setEditing(key)}>
			Change
		</button>
	);
	return (
		<Section id="goal" title="Your goal" intro="You own these. A change moves your roadmap, so you see a preview first and nothing changes until you apply it.">
			<ul className="knows-list">
				<Row id="goal-goal" label={goal.label} value={goal.value ?? "Not chosen yet"} source={goal.source} date={goal.date} state={goal.state} note={goal.note ?? (goal.interest ? interestNote(goal.interest) : null)}>
					{change("goal")}
				</Row>
				<Row id="goal-date" label={date.label} value={date.value ? `${fmtDate(date.value)} · ${date.mode === "compress" ? "trim optional work to fit" : "keep all work"}` : "Not set"} source={date.source} date={date.date} state={date.state} note={date.note}>
					{change("date")}
				</Row>
				<Row id="goal-week" label={week.label} value={week.value ? hours(week.value) : "Not set"} source={week.source} date={week.date} state={week.state} note={week.note}>
					{change("week")}
				</Row>
				{others && goal.variant_id && (
					<Row
						id="goal-goals"
						label={others.label}
						value={
							others.value.length
								? others.value.map((g) => `${g.name} · ${Math.round(g.share * 100)}% of goal time · by ${fmtDate(g.hard_date)}`).join("; ")
								: "None. Kibo plans for your goal only."
						}
						source={others.value.length ? others.source : null}
						date={others.date}
						state={others.state}
						note={
							[
								...others.value.filter((g) => g.interest).map((g) => `${g.name}: ${interestNote(g.interest!)}`),
								others.leader ? `Your choices now lean to ${nameOf(others.leader)}. Kibo won’t switch your goal for you: change it above if you want to.` : "",
							]
								.filter(Boolean)
								.join(" ") || null
						}
					>
						{change("goals")}
					</Row>
				)}
			</ul>
			{editing === "goal" && (
				<ProposeDialog title="Change your goal" intro="Pick a new goal. You’ll see how your roadmap changes before anything is saved. What you have shown so far still counts." onClose={() => setEditing(null)} onDecided={onChanged}>
					{(ask, busy) => <GoalPicker options={goal.options ?? []} current={goal.variant_id ?? null} busy={busy} onPick={(v) => ask({ tool: "change_goal", args: { variant_id: v } })} />}
				</ProposeDialog>
			)}
			{editing === "goals" && others && (
				<ProposeDialog
					title="Several goals"
					intro="Add goals beside your main one, best first. Each gets a part of your weekly goal time until its own date; your main goal keeps the rest (at least 20%). Skills two goals share are planned once. You’ll see the new roadmap before anything is saved."
					onClose={() => setEditing(null)}
					onDecided={onChanged}
				>
					{(ask, busy) => <GoalsEditor options={(goal.options ?? []).filter((o) => o.id !== goal.variant_id)} current={others.value} fallbackDate={date.value} busy={busy} onPick={(goals) => ask({ tool: "set_goals", args: { goals } })} />}
				</ProposeDialog>
			)}
			{editing === "date" && (
				<ProposeDialog title="Change your target date" intro="Pick a new date. You’ll see how your roadmap changes before anything is saved." onClose={() => setEditing(null)} onDecided={onChanged}>
					{(ask, busy) => <DatePicker current={date.value} mode={date.mode ?? "full"} busy={busy} onPick={(d, m) => ask({ tool: "change_deadline", args: { date: d, mode: m } })} />}
				</ProposeDialog>
			)}
			{editing === "week" && (
				<ProposeDialog title="Change your time each week" intro="Minutes for each day. You’ll see how your roadmap changes before anything is saved." onClose={() => setEditing(null)} onDecided={onChanged}>
					{(ask, busy) => (
						<DayTargets
							mins={week.value ?? [0, 0, 0, 0, 0, 0, 0]}
							onSave={(m) => !busy && ask({ tool: "set_hours", args: Object.fromEntries(["mon", "tue", "wed", "thu", "fri", "sat", "sun"].map((d, i) => [d, m[i] / 60])) })}
						/>
					)}
				</ProposeDialog>
			)}
		</Section>
	);
}

function GoalPicker({ options, current, busy, onPick }: { options: { id: string; name: string }[]; current: string | null; busy: boolean; onPick: (id: string) => void }) {
	const [picked, setPicked] = useState(current ?? options[0]?.id ?? "");
	return (
		<form
			className="cw-form"
			onSubmit={(e) => {
				e.preventDefault();
				if (picked && picked !== current) onPick(picked);
			}}
		>
			<div className="cw-settings-grid">
				<label>
					Goal
					<select value={picked} onChange={(e) => setPicked(e.target.value)}>
						{options.map((o) => (
							<option key={o.id} value={o.id}>
								{o.name}
							</option>
						))}
					</select>
				</label>
			</div>
			<CalmButton type="submit" disabled={busy || picked === current}>
				Preview the change
			</CalmButton>
		</form>
	);
}

/** "Interest 0.67 · your main goal": how much the student’s own choices point to a goal (F-064) */
const interestNote = (i: { pi: number; band: "PRIMARY" | "EXPLORING" }) => `Interest ${i.pi.toFixed(2)} · ${i.band === "PRIMARY" ? "your main goal" : "exploring"}.`;

const SHARES = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6];

/** The other goals, best first: each with its part of the weekly goal time and its own date */
function GoalsEditor({ options, current, fallbackDate, busy, onPick }: { options: { id: string; name: string }[]; current: OtherGoal[]; fallbackDate: string | null; busy: boolean; onPick: (goals: GoalPick[]) => void }) {
	const [rows, setRows] = useState<{ variant_id: string; hard_date: string; share: number }[]>(() => current.map((g) => ({ variant_id: g.variant_id, hard_date: g.hard_date, share: g.share })));
	const total = Math.round(rows.reduce((a, r) => a + r.share, 0) * 100);
	const unused = options.filter((o) => !rows.some((r) => r.variant_id === o.id));
	const same = JSON.stringify(rows) === JSON.stringify(current.map((g) => ({ variant_id: g.variant_id, hard_date: g.hard_date, share: g.share })));
	const set = (i: number, patch: Partial<(typeof rows)[number]>) => setRows(rows.map((r, j) => (j === i ? { ...r, ...patch } : r)));
	return (
		<form
			className="cw-form"
			onSubmit={(e) => {
				e.preventDefault();
				if (!same && total <= 80) onPick(rows);
			}}
		>
			{rows.length === 0 && <p className="cw-muted">No other goals: Kibo plans for your main goal only.</p>}
			{rows.map((r, i) => (
				<div key={i} className="cw-settings-grid">
					<label>
						{i === 0 ? "Next goal" : `Goal ${i + 2}`}
						<select value={r.variant_id} onChange={(e) => set(i, { variant_id: e.target.value })}>
							{options
								.filter((o) => o.id === r.variant_id || !rows.some((x) => x.variant_id === o.id))
								.map((o) => (
									<option key={o.id} value={o.id}>
										{o.name}
									</option>
								))}
						</select>
					</label>
					<label>
						Part of goal time
						<select value={r.share} onChange={(e) => set(i, { share: Number(e.target.value) })}>
							{[...new Set([...SHARES, r.share])]
								.sort((a, b) => a - b)
								.map((v) => (
									<option key={v} value={v}>
										{Math.round(v * 100)}%
									</option>
								))}
						</select>
					</label>
					<label>
						Its own date
						<input type="date" value={r.hard_date} onChange={(e) => set(i, { hard_date: e.target.value })} />
					</label>
					<CalmButton kind="text" style={{ justifySelf: "start", alignSelf: "end" }} onClick={() => setRows(rows.filter((_, j) => j !== i))}>
						Remove
					</CalmButton>
				</div>
			))}
			{unused.length > 0 && rows.length < 3 && (
				<CalmButton kind="text" style={{ justifySelf: "start" }} onClick={() => setRows([...rows, { variant_id: unused[0].id, hard_date: fallbackDate ?? "", share: [0.3, 0.2, 0.1][rows.length] }])}>
					Add a goal
				</CalmButton>
			)}
			<p className="cw-muted" role={total > 80 ? "alert" : undefined}>
				{total > 80 ? `The other goals take ${total}%: at most 80%, so your main goal keeps 20%.` : `Your main goal keeps ${100 - total}% of your goal time.`}
			</p>
			<CalmButton type="submit" disabled={busy || same || total > 80 || rows.some((r) => !r.hard_date)}>
				Preview the change
			</CalmButton>
		</form>
	);
}

function DatePicker({ current, mode, busy, onPick }: { current: string | null; mode: "full" | "compress"; busy: boolean; onPick: (d: string, m: "full" | "compress") => void }) {
	const [day, setDay] = useState(current ?? "");
	const [keep, setKeep] = useState(mode);
	return (
		<form
			className="cw-form"
			onSubmit={(e) => {
				e.preventDefault();
				if (day) onPick(day, keep);
			}}
		>
			<label htmlFor="knows-date">Target date</label>
			<input id="knows-date" type="date" value={day} onChange={(e) => setDay(e.target.value)} />
			<div className="cw-settings-grid">
				<label>
					If it doesn’t all fit
					<select value={keep} onChange={(e) => setKeep(e.target.value as "full" | "compress")}>
						<option value="full">Keep all work</option>
						<option value="compress">Trim optional work to fit</option>
					</select>
				</label>
			</div>
			<CalmButton type="submit" disabled={busy || !day || (day === current && keep === mode)}>
				Preview the change
			</CalmButton>
		</form>
	);
}

// ---------------------------------------------------------------- evidence

function EvidenceGroup({ skills }: { skills: EvidenceSkill[] }) {
	return (
		<Section
			id="evidence"
			title="What your answers show"
			intro={
				<>
					Your scored answers decide what you know, so you can’t edit them. If you think one is wrong, test it again, or say you already know a topic and take a short quiz. <Link to="/mastery">See Mastery</Link> for the full rules.
				</>
			}
		>
			{skills.length === 0 ? (
				<p className="sub">
					No goal yet, so there is nothing to show. <Link to="/skill-check">Take the skill check</Link> once you have one.
				</p>
			) : (
				<div className="knows-skills">
					{skills.map((s) => (
						<SkillEvidence key={s.skill_id} skill={s} />
					))}
				</div>
			)}
		</Section>
	);
}

function SkillEvidence({ skill }: { skill: EvidenceSkill }) {
	const [open, setOpen] = useState(() => skill.state === "CONFLICT" || location.hash === `#skill-${skill.skill_id}` || skill.topics.some((t) => location.hash === `#topic-${t.topic_id}`));
	const [claim, setClaim] = useState<{ id: string; name: string } | null>(null);
	const mastered = skill.topics.filter((t) => t.status === "mastered" || t.status === "refresh").length;
	return (
		<article id={`skill-${skill.skill_id}`} className={`mst-skill${open ? " is-open" : ""}`}>
			<button type="button" className="mst-skill-head knows-skill-head" aria-expanded={open} onClick={() => setOpen(!open)}>
				<span className="mst-skill-name">
					<strong>{skill.name}</strong>
				</span>
				<small className="knows-meta">
					{mastered}/{skill.topics.length} topics mastered{skill.self_rating ? ` · you said “${skill.self_rating.label.toLowerCase()}”` : ""}
				</small>
				<StatePill state={skill.state} />
				<ChevronDown size={17} className="mst-chevron" aria-hidden />
			</button>
			{open && (
				<div className="mst-skill-body">
					{skill.conflict && skill.self_rating && (
						<div className="knows-conflict" role="note">
							<div>
								<span className="knows-label">You said</span>
								<strong>{skill.self_rating.label}</strong>
								<small className="knows-meta">Your rating, in Preferences below</small>
							</div>
							<div>
								<span className="knows-label">Your answers show</span>
								<strong>{skill.status === "mastered" || skill.status === "refresh" ? "Mastered" : "Still learning"}</strong>
								<small className="knows-meta">Scored evidence</small>
							</div>
							<p>
								{skill.conflict} Kibo plans from your answers. Test it again, or change your rating in <a href="#preferences">Preferences</a>.
							</p>
						</div>
					)}
					<ul className="knows-list">
						{skill.topics.map((t) => (
							<li key={t.topic_id} id={`topic-${t.topic_id}`} className="knows-row">
								<div className="knows-fact">
									<span className="knows-value">
										{t.name} <span className="mst-pill is-plain">{t.status_label}</span>
									</span>
									<small className="knows-note">{t.reason}.</small>
									{t.answers.length > 0 ? (
										<small className="knows-meta">
											{t.counted} counted {t.counted === 1 ? "answer" : "answers"}
											{t.practice > 0 && ` · ${t.practice} practice only`}:{" "}
											{t.answers.map((a, i) => (
												<span key={i} className="knows-answer">
													{a.source_label} {a.correct ? "right" : "wrong"} · {fmtDate(a.date)}
												</span>
											))}
											{t.counted > t.answers.length && <span className="knows-answer">and {t.counted - t.answers.length} earlier</span>}
										</small>
									) : (
										<small className="knows-meta">No counted answers yet</small>
									)}
								</div>
								<div className="knows-side">
									<StatePill state={t.state} />
									<div className="knows-actions">
										<Link to={`/practice/${encodeURIComponent(t.topic_id)}`}>{t.status === "refresh" ? "Re-check" : "Test it again"}</Link>
										{t.can_claim && (
											<button type="button" className="link" onClick={() => setClaim({ id: t.topic_id, name: t.name })}>
												I already know this
											</button>
										)}
									</div>
								</div>
							</li>
						))}
					</ul>
					<p className="knows-foot">
						Not sure where you stand? <Link to="/skill-check">Take the skill check again</Link>. It asks only new questions, and your earlier answers still count.
					</p>
				</div>
			)}
			{claim && (
				<ProposeDialog
					title={`You already know ${claim.name}?`}
					intro="Kibo doesn’t skip a topic on your word alone. It adds a short quiz before the topic’s modules. Get it right and the topic counts as known."
					onClose={() => setClaim(null)}
					onDecided={() => setClaim(null)}
				>
					{(ask, busy) => (
						<CalmButton disabled={busy} onClick={() => ask({ tool: "claim_known", args: { topic_id: claim.id } })}>
							Preview the quiz
						</CalmButton>
					)}
				</ProposeDialog>
			)}
		</article>
	);
}

// ---------------------------------------------------------------- preferences

type PrefEditing = "learning" | "practice" | "overall_level" | "skill_confidence" | "preference_notes" | null;

function PreferenceGroup({ facts, skills, onboarding, onSaved }: { facts: Fact[]; skills: EvidenceSkill[]; onboarding: OnboardingState; onSaved: () => void }) {
	const [editing, setEditing] = useState<PrefEditing>(null);
	const [note, setNote] = useState<string | null>(null);
	const by = Object.fromEntries(facts.map((f) => [f.key, f]));
	const domain = domainFor(onboarding.settings.goal_variant_id);
	const names = (kind: "learning" | "practice", ids: string[]) => {
		const all = preferenceOptions(kind, domain);
		return ids.map((id) => all.find((o) => o.id === id)?.name ?? id).join(", ");
	};
	const save = async (update: PreferenceUpdate) => {
		await knowsApi.savePreferences(update);
		setEditing(null);
		setNote("Saved. Kibo uses it from now on.");
		onSaved();
	};
	const skillName = Object.fromEntries(skills.map((s) => [s.skill_id, s.name]));
	const show = (f: Fact): ReactNode => {
		const v = f.value;
		if (v === null || v === undefined) return "Not given";
		switch (f.key) {
			case "overall_level":
				return LEVEL[v as string] ?? String(v);
			case "learning_formats":
				return names("learning", v as string[]) || "Not given";
			case "practice_types":
				return names("practice", v as string[]) || "Not given";
			case "practice_style":
				return Object.entries(v as Record<string, string>).map(([k, x]) => `${STYLE_LABEL[k] ?? k}: ${x}`).join(" · ") || "Not given";
			case "preference_notes": {
				const n = v as PreferenceNotes;
				return [n.learning && `Learning: ${n.learning}`, n.practice && `Practice: ${n.practice}`, n.avoid?.length && `Avoid: ${n.avoid.join(", ")}`].filter(Boolean).join(" · ") || "Not given";
			}
			case "skill_confidence":
				return Object.entries(v as Record<string, number>).filter(([, x]) => x >= 0).map(([k, x]) => `${skillName[k] ?? k}: ${levels[x]?.toLowerCase()}`).join(" · ") || "Not given";
			case "buddy_voice":
				return VOICE[v as string] ?? String(v);
			case "routine": {
				const r = v as { bedtime?: number; wake?: number };
				const clock = (m?: number) => (m === undefined ? "?" : `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`);
				return `Asleep ${clock(r.bedtime)} to ${clock(r.wake)}`;
			}
		}
		return String(v);
	};
	const edit = (which: PrefEditing) => (
		<button type="button" className="link" onClick={() => setEditing(which)}>
			Edit
		</button>
	);
	const EDIT: Record<string, PrefEditing> = { overall_level: "overall_level", learning_formats: "learning", practice_types: "practice", practice_style: "practice", preference_notes: "preference_notes", skill_confidence: "skill_confidence" };
	return (
		<Section id="preferences" title="Your preferences" intro="What you told Kibo about how you like to learn. You own these: what you say here wins.">
			<ul className="knows-list">
				{facts.map((f) => (
					<Row key={f.key} id={`pref-${f.key}`} label={f.label} value={f.key === "routine" && f.source === "default" ? "Not set: Kibo assumes 23:00 to 07:00" : show(f)} source={f.source} date={f.date} state={f.key === "routine" && f.source === "default" ? "CURRENT" : f.state} note={f.note}>
						{f.link ? (
							<Link to={f.link}>{f.key === "routine" ? "Set on Calendar" : "Set on Profile"}</Link>
						) : (
							edit(EDIT[f.key] ?? null)
						)}
					</Row>
				))}
			</ul>
			{note && (
				<p className="profile-note" role="status">
					{note}
				</p>
			)}
			{(editing === "learning" || editing === "practice") && (
				<PreferenceDialog
					kind={editing}
					state={onboarding}
					onClose={() => setEditing(null)}
					onSave={(picked, style) => (editing === "learning" ? save({ learning_formats: picked }) : save({ practice_types: picked, practice_style: style }))}
				/>
			)}
			{editing === "overall_level" && <LevelDialog current={(by.overall_level?.value as string | null) ?? null} onClose={() => setEditing(null)} onSave={(v) => save({ overall_level: v as PreferenceUpdate["overall_level"] })} />}
			{editing === "skill_confidence" && <ConfidenceDialog skills={skills} current={(by.skill_confidence?.value as Record<string, number>) ?? {}} onClose={() => setEditing(null)} onSave={(v) => save({ skill_confidence: v })} />}
			{editing === "preference_notes" && <NotesDialog current={(by.preference_notes?.value as PreferenceNotes) ?? {}} onClose={() => setEditing(null)} onSave={(v) => save({ preference_notes: v })} />}
		</Section>
	);
}

/** A small form in a dialog with a Save button and its error */
function SaveForm({ title, onClose, onSave, children }: { title: string; onClose: () => void; onSave: () => Promise<void>; children: ReactNode }) {
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);
	return (
		<CalmDialog open onClose={onClose} title={title}>
			<form
				className="cw-form"
				onSubmit={(e) => {
					e.preventDefault();
					setBusy(true);
					setError(null);
					onSave().catch((err: unknown) => {
						setError(message(err, "Couldn’t save that"));
						setBusy(false);
					});
				}}
			>
				{children}
				{error && <p role="alert">{error}</p>}
				<CalmButton type="submit" disabled={busy}>
					Save
				</CalmButton>
			</form>
		</CalmDialog>
	);
}

function LevelDialog({ current, onClose, onSave }: { current: string | null; onClose: () => void; onSave: (v: string) => Promise<void> }) {
	const [v, setV] = useState(current ?? "beginner");
	return (
		<SaveForm title="Your level overall" onClose={onClose} onSave={() => onSave(v)}>
			<div className="cw-settings-grid">
				<label>
					Level
					<select value={v} onChange={(e) => setV(e.target.value)}>
						{Object.entries(LEVEL).map(([id, label]) => (
							<option key={id} value={id}>
								{label}
							</option>
						))}
					</select>
				</label>
			</div>
		</SaveForm>
	);
}

function ConfidenceDialog({ skills, current, onClose, onSave }: { skills: EvidenceSkill[]; current: Record<string, number>; onClose: () => void; onSave: (v: Record<string, number>) => Promise<void> }) {
	const [v, setV] = useState<Record<string, number>>(current);
	return (
		<SaveForm title="How sure you feel, per skill" onClose={onClose} onSave={() => onSave(v)}>
			<p className="cw-muted">This only changes where a skill check starts. Your answers still decide what you know.</p>
			<div className="cw-settings-grid">
				{skills.map((s) => (
					<label key={s.skill_id}>
						{s.name}
						<select value={v[s.skill_id] ?? -1} onChange={(e) => setV({ ...v, [s.skill_id]: Number(e.target.value) })}>
							<option value={-1}>Not sure</option>
							{levels.map((label, i) => (
								<option key={label} value={i}>
									{label}
								</option>
							))}
						</select>
					</label>
				))}
			</div>
		</SaveForm>
	);
}

function NotesDialog({ current, onClose, onSave }: { current: PreferenceNotes; onClose: () => void; onSave: (v: PreferenceNotes) => Promise<void> }) {
	const [learning, setLearning] = useState(current.learning ?? "");
	const [practice, setPractice] = useState(current.practice ?? "");
	const [avoid, setAvoid] = useState((current.avoid ?? []).join(", "));
	const list = avoid
		.split(",")
		.map((x) => x.trim())
		.filter(Boolean);
	return (
		<SaveForm title="Notes for your buddy" onClose={onClose} onSave={() => onSave({ learning: learning.trim(), practice: practice.trim(), avoid: list })}>
			<label htmlFor="knows-learning">How you like to learn</label>
			<textarea id="knows-learning" maxLength={320} value={learning} onChange={(e) => setLearning(e.target.value)} />
			<label htmlFor="knows-practice">How you like to practise</label>
			<textarea id="knows-practice" maxLength={320} value={practice} onChange={(e) => setPractice(e.target.value)} />
			<label htmlFor="knows-avoid">Things to avoid (commas between them)</label>
			<input id="knows-avoid" value={avoid} onChange={(e) => setAvoid(e.target.value)} />
		</SaveForm>
	);
}

// ---------------------------------------------------------------- buddy memory

function MemoryGroup({ notes, profile, onChanged }: { notes: MemoryNote[]; profile: ProfileSection[]; onChanged: () => void }) {
	const [error, setError] = useState<string | null>(null);
	const run = (action: Promise<unknown>) => {
		setError(null);
		action.then(onChanged, (err: unknown) => setError(message(err, "Couldn’t save that")));
	};
	return (
		<Section id="memory" title="What My Buddy remembers" intro="Notes My Buddy keeps from your chats. Fix a note or delete it. Each change is kept with its date.">
			<h4 className="knows-subhead">The summary My Buddy reads first</h4>
			<ul className="knows-list">
				{profile.map((s) => (
					<EditableRow
						key={s.key}
						id={`memory-${s.key}`}
						label={s.label}
						text={s.is_default ? "" : s.text}
						shown={s.is_default ? (s.key === "autonomy" ? s.text : "Not learned yet") : s.text}
						source={s.is_default ? "default" : s.source}
						date={s.date}
						state={s.state}
						onSave={(t) => run(knowsApi.editSection(s.key, t))}
						removeLabel={s.is_default ? undefined : "Reset"}
						onRemove={() => run(knowsApi.editSection(s.key, null))}
					/>
				))}
			</ul>
			<p className="knows-foot">My Buddy rewrites this summary from the notes below after each chat. To change it for good, fix the notes.</p>
			<h4 className="knows-subhead">Notes</h4>
			{notes.length === 0 ? (
				<p className="sub">Nothing yet. My Buddy notes what you tell it in chats, and you can ask it to remember something.</p>
			) : (
				<ul className="knows-list">
					{notes.flatMap((n) =>
						n.facts.map((f) => (
							<EditableRow
								key={f.id}
								id={`memory-${f.id}`}
								label={n.type === "preference" ? "Preference" : n.type === "decision" ? "Decision" : n.type === "person" ? "Person" : n.type === "workstream" ? "Ongoing work" : "Fact"}
								text={f.text}
								shown={f.text}
								source={f.source}
								date={f.date}
								state={f.state}
								onSave={(t) => run(knowsApi.editFact(f.id, t))}
								removeLabel="Delete"
								onRemove={() => run(knowsApi.deleteFact(f.id))}
							/>
						)),
					)}
				</ul>
			)}
			{error && (
				<p className="profile-note" role="alert">
					{error}
				</p>
			)}
		</Section>
	);
}

/** A row that turns into a text box to fix it, with a delete (or reset) that asks once */
function EditableRow({ id, label, text, shown, source, date, state, onSave, removeLabel, onRemove }: { id: string; label: string; text: string; shown: string; source: FactSource; date: string | null; state: FactState; onSave: (t: string) => void; removeLabel?: string; onRemove: () => void }) {
	const [editing, setEditing] = useState(false);
	const [draft, setDraft] = useState(text);
	const [confirm, setConfirm] = useState(false);
	if (editing)
		return (
			<li id={id} className="knows-row is-editing">
				<form
					className="cw-form knows-edit"
					onSubmit={(e) => {
						e.preventDefault();
						if (!draft.trim()) return;
						setEditing(false);
						onSave(draft.trim());
					}}
				>
					<label htmlFor={`${id}-input`}>{label}</label>
					<textarea id={`${id}-input`} maxLength={400} value={draft} onChange={(e) => setDraft(e.target.value)} autoFocus />
					<div className="cw-actions">
						<CalmButton type="submit" disabled={!draft.trim()}>
							Save
						</CalmButton>
						<CalmButton kind="text" onClick={() => setEditing(false)}>
							Cancel
						</CalmButton>
					</div>
				</form>
			</li>
		);
	return (
		<Row id={id} label={label} value={shown} source={source} date={date} state={state} note={state === "STALE" ? "Noted more than 6 months ago. It may be out of date." : null}>
			{confirm ? (
				<>
					<button type="button" className="link knows-danger" onClick={onRemove}>
						{removeLabel === "Reset" ? "Yes, reset" : "Yes, delete"}
					</button>
					<button type="button" className="link" onClick={() => setConfirm(false)}>
						Keep
					</button>
				</>
			) : (
				<>
					<button
						type="button"
						className="link"
						onClick={() => {
							setDraft(text);
							setEditing(true);
						}}
					>
						Edit
					</button>
					{removeLabel && (
						<button type="button" className="link" onClick={() => setConfirm(true)}>
							{removeLabel}
						</button>
					)}
				</>
			)}
		</Row>
	);
}

// ---------------------------------------------------------------- academic record

function RecordGroup({ record }: { record: NonNullable<LearnerModel["record"]> }) {
	const show = (f: Fact) => (Array.isArray(f.value) ? (f.value.length ? f.value.join(", ") : "None") : f.value === null ? "Not yet" : String(f.value));
	return (
		<Section id="record" title="Your academic record" intro="Official facts from the institute. You can’t change them here: if something is wrong, ask your department office, and an admin corrects it.">
			<ul className="knows-list">
				{record.facts.map((f) => (
					<Row key={f.key} id={`record-${f.key}`} label={f.label} value={show(f)} source={f.source} date={f.date} state={f.state} note={f.note}>
						{f.official_status && <OfficialPill status={f.official_status} />}
					</Row>
				))}
			</ul>
			{record.courses.length > 0 && (
				<details className="knows-courses">
					<summary>Grades ({record.courses.length} courses)</summary>
					<ul>
						{record.courses.map((c) => (
							<li key={`${c.course_id}-${c.semester}`}>
								<span>
									{c.name} <small className="knows-meta">Semester {c.semester}</small>
								</span>
								<b>{c.grade}</b>
							</li>
						))}
					</ul>
				</details>
			)}
		</Section>
	);
}

// ---------------------------------------------------------------- institute rules (strategy B16)

function OfficialPill({ status }: { status: OfficialStatus }) {
	const [label, tone] = OFFICIAL[status];
	return <span className={`mst-pill is-${tone}`}>{label}</span>;
}

/** What the student should make of a rule, in one line */
function ruleNote(r: OfficialRule): string {
	const parts = [r.note];
	if (r.validity.status === "BLOCK") parts.push(r.validity.note ?? "It doesn’t apply to this term.");
	else if (r.validity.status === "UNKNOWN") parts.push("The file doesn’t say which terms it applies to.");
	if (r.freshness.band === "REVIEW_NOW") parts.push("Not checked for over three months.");
	if (!r.can_assert) parts.push("Kibo uses it, but won’t state it as official: check with the academic office.");
	return parts.join(" ");
}

function RulesGroup({ rules }: { rules: OfficialRule[] }) {
	if (!rules.length) return null;
	return (
		<Section id="rules" title="Institute rules Kibo uses" intro="Official rules from the institute’s documents on file: where each one comes from, when it was last checked, and if it holds this term. A rule that is out of date never counts as met.">
			<ul className="knows-list">
				{rules.map((r) => (
					<Row key={r.key} id={`rule-${r.key}`} label={r.label} value={r.value} source="rules" date={r.freshness.checked} state={r.state} note={ruleNote(r)}>
						<OfficialPill status={r.official_status} />
						<small className="knows-meta">{r.freshness.checked ? r.freshness.label : "Never dated"}</small>
					</Row>
				))}
			</ul>
		</Section>
	);
}

// ---------------------------------------------------------------- privacy & data (strategy B17)

function PrivacyGroup({ scopes, hasMemory, onChanged }: { scopes: ConsentScope[]; hasMemory: boolean; onChanged: () => void }) {
	const [error, setError] = useState<string | null>(null);
	const [busy, setBusy] = useState(false);
	const [clearing, setClearing] = useState(false);
	const [done, setDone] = useState<string | null>(null);
	const run = (action: Promise<unknown>, said: string) => {
		setError(null);
		setDone(null);
		setBusy(true);
		action.then(
			() => {
				setBusy(false);
				setDone(said);
				onChanged();
			},
			(err: unknown) => {
				setBusy(false);
				setError(message(err, "Couldn’t save that"));
			},
		);
	};
	const download = () =>
		run(
			knowsApi.exportData().then((data) => {
				const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 1)], { type: "application/json" }));
				const a = document.createElement("a");
				a.href = url;
				a.download = "kibo-my-data.json";
				a.click();
				URL.revokeObjectURL(url);
			}),
			"Your data is downloading.",
		);
	const memoryOff = scopes.some((s) => s.scope === "memory" && !s.granted);
	return (
		<Section id="privacy" title="Privacy & data" intro="What Kibo may keep and do. Only you change these: using Kibo never turns anything on.">
			<ul className="knows-list">
				{scopes.map((s) => (
					<Row
						key={s.scope}
						id={`privacy-${s.scope}`}
						label={s.label}
						value={s.granted ? (s.scope === "mood" && !s.explicit ? `On, for ${s.retention_days ?? 30} days` : "On") : "Off"}
						source={s.explicit ? "you" : "default"}
						date={s.updated_at}
						state="CURRENT"
						note={`${s.granted ? s.on : s.off} ${s.explicit ? "" : `Default: ${s.default}`}`.trim()}
						pill={<span className={`mst-pill is-${s.granted ? "done" : "faint"}`}>{s.granted ? "On" : "Off"}</span>}
					>
						<button
							type="button"
							className="link"
							disabled={busy}
							aria-pressed={s.granted && (s.scope !== "mood" || s.explicit)}
							onClick={() => run(knowsApi.setConsent(s.scope, !(s.granted && (s.scope !== "mood" || s.explicit))), "Saved.")}
						>
							{s.scope === "mood" && s.granted && !s.explicit ? "Keep them" : s.granted ? "Turn off" : "Turn on"}
						</button>
						{s.scope === "mood" && s.granted && !s.explicit && (
							<button type="button" className="link" disabled={busy} onClick={() => run(knowsApi.setConsent("mood", false), "Saved. Moods and notes already kept are blanked.")}>
								Turn off
							</button>
						)}
					</Row>
				))}
				{memoryOff && hasMemory && (
					<Row id="privacy-clear" label="Notes My Buddy already has" value="Kept until you clear them" source={null} date={null} state="CURRENT" pill={<span />} note="Turning memory off stops new notes. To remove the ones it has, clear buddy memory: every conversation goes too.">
						{clearing ? (
							<>
								<button type="button" className="link knows-danger" disabled={busy} onClick={() => run(learnApi.forgetChat().then(() => setClearing(false)), "My Buddy’s memory and your conversations are cleared.")}>
									Yes, clear
								</button>
								<button type="button" className="link" onClick={() => setClearing(false)}>
									Keep
								</button>
							</>
						) : (
							<button type="button" className="link" onClick={() => setClearing(true)}>
								Clear buddy memory
							</button>
						)}
					</Row>
				)}
				<Row id="privacy-export" label="Your data" value="Download everything Kibo keeps about you" source={null} date={null} state="CURRENT" pill={<span />} note="Settings, record, progress, previews, buddy notes, check-ins and notifications, as one JSON file. Yours only.">
					<button type="button" className="link" disabled={busy} onClick={download}>
						Download
					</button>
				</Row>
			</ul>
			{done && (
				<p className="profile-note" role="status">
					{done}
				</p>
			)}
			{error && (
				<p className="profile-note" role="alert">
					{error}
				</p>
			)}
		</Section>
	);
}
