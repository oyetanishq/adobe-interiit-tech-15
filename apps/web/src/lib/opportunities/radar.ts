import { CRITERIA, DOMAINS, SKILLS, type CycleDates, type Domain, type Opportunity, type Skill } from "./catalogue.ts";

export type Mode = "act" | "prepare" | "know" | "later";
export const MODE_LABEL: Record<Mode, string> = { act: "Act now", prepare: "Prepare for next cycle", know: "Good to know", later: "Not now" };

const DAY = 86_400_000;
const asDate = (date: string) => new Date(`${date}T00:00:00Z`);
const iso = (date: Date) => date.toISOString().slice(0, 10);
export const daysBetween = (from: string, to: string) => (asDate(to).getTime() - asDate(from).getTime()) / DAY;
export const addDays = (date: string, days: number) => iso(new Date(asDate(date).getTime() + days * DAY));
export const monday = (date: string) => addDays(date, -((asDate(date).getUTCDay() + 6) % 7));
export const monthStart = (date: string, offset = 0) => {
	const d = asDate(date);
	return iso(new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + offset, 1)));
};
export const dateLabel = (date: string, options: Intl.DateTimeFormatOptions = { day: "numeric", month: "short" }) =>
	asDate(date).toLocaleDateString("en-GB", { ...options, timeZone: "UTC" });
export const fullDate = (date: string) => dateLabel(date, { day: "numeric", month: "short", year: "numeric" });
export const hours = (minutes: number) => `${Number((minutes / 60).toFixed(1))} h`;
export const dateRange = (start: string, end: string) => `${dateLabel(start)} – ${fullDate(end)}`;
export const effortLabel = (item: Opportunity, prep = item.effort.prep) =>
	`${hours(item.effort.weekly)}/week × ${item.effort.weeks} ${item.effort.weeks === 1 ? "week" : "weeks"}${prep ? ` · ${hours(prep)} prep` : ""}`;

export interface Cycle extends CycleDates {
	confidence: "confirmed" | "estimated" | "ongoing";
}

export function cyclesFor(item: Opportunity, today: string): Cycle[] {
	const { window, effort } = item;
	if (window.kind === "announced") return [];
	if (window.kind === "ongoing") {
		const starts = addDays(monday(today), 7);
		return [{ opens: today, closes: addDays(today, 55), starts, ends: addDays(starts, effort.weeks * 7 - 1), confidence: "ongoing" }];
	}
	const [openMonth, closeMonth] = window.months;
	const year = Number(today.slice(0, 4));
	return Array.from({ length: 5 }, (_, i): Cycle => {
		const y = year - 1 + i;
		if (window.confirmed?.opens.startsWith(`${y}-`)) return { ...window.confirmed, confidence: "confirmed" };
		const opens = iso(new Date(Date.UTC(y, openMonth - 1, 1)));
		const closes = iso(new Date(Date.UTC(y + Number(closeMonth < openMonth), closeMonth, 0)));
		const starts = addDays(monday(closes), 7);
		return { opens, closes, starts, ends: addDays(starts, effort.weeks * 7 - 1), confidence: "estimated" };
	});
}

export function windowLabel(item: Opportunity, cycle?: Cycle) {
	if (item.window.kind === "announced") return item.window.note;
	if (item.window.kind === "ongoing") return "Open year-round";
	if (cycle?.confidence === "confirmed") return `${dateLabel(cycle.opens)} – ${fullDate(cycle.closes)}`;
	if (!cycle) return "Next cycle to be announced";
	const format: Intl.DateTimeFormatOptions = { month: "short", year: "numeric" };
	const start = dateLabel(cycle.opens, format);
	const end = dateLabel(cycle.closes, format);
	return `${start === end ? start : `${start} – ${end}`} (typical)`;
}

export interface Evidence {
	level: number;
	source: "assessed" | "grade" | "self" | "reported";
	at?: string;
	detail?: string;
}

export interface Exam {
	name: string;
	start: string;
	end: string;
}

export interface Work {
	id: string;
	title: string;
	minutes: number;
	canMove?: boolean;
}

export interface Week {
	date: string;
	budget: number;
	coursework: number;
	commitments: number;
	work: Work[];
	opportunity: number;
	exam?: Exam;
}

export interface Profile {
	name: string;
	programme: string;
	semester: number | null;
	year: number | null;
	age?: number;
	team?: number;
	cpi: number | null;
	cutoff?: number;
	backlog: boolean;
	domain: Domain | null;
	goal: string;
	deadline: string | null;
	finish: string | null;
	today: string;
	budget: number;
	weeks: Week[];
	exams: Exam[];
	goals: Partial<Record<Skill, { level: number; weight: number }>>;
	evidence: Partial<Record<Skill, Evidence[]>>;
	trigger: string;
	demo?: boolean;
}

export interface Allocation {
	date: string;
	prep: number;
	participation: number;
}
export interface Shift {
	id: string;
	title: string;
	from: string;
	to: string;
	minutes: number;
}

export interface Milestone {
	name: string;
	start: string;
	end: string;
	weeks: Allocation[];
	shifts: Shift[];
	tasks?: { title: string; minutes: number }[];
	completed?: string;
	lighter?: boolean;
}

export const OUTCOMES = { registered: "Registered", submitted: "Submitted", shortlisted: "Shortlisted", won: "Won" } as const;
export type Outcome = { status: keyof typeof OUTCOMES; link?: string; external: boolean; at: string };
export interface Decision {
	saved?: boolean;
	dismissed?: { snapshot: string; at: string };
	reminder?: string;
	prep?: Milestone;
	participation?: Milestone;
	outcome?: Outcome;
}

export type Decisions = Record<string, Decision>;

export const sum = (values: number[]) => values.reduce((total, value) => total + value, 0);
export const totalUsed = (week: Week) => week.coursework + week.commitments + sum(week.work.map((work) => work.minutes)) + week.opportunity;
export const free = (week: Week) => (week.exam ? 0 : Math.max(0, week.budget - totalUsed(week)));
export const laterDate = (a: string, b: string) => (a > b ? a : b);
export const earlierDate = (a: string, b: string) => (a < b ? a : b);

export function plannedWeeks(profile: Profile, decisions: Decisions) {
	const weeks = profile.weeks.map((week) => ({ ...week, work: [...week.work] }));
	const byDate = new Map(weeks.map((week) => [week.date, week]));
	for (const record of Object.values(decisions)) {
		for (const plan of [record.prep, record.participation]) {
			if (!plan) continue;
			for (const move of plan.shifts) {
				const from = byDate.get(move.from);
				const to = byDate.get(move.to);
				if (from) from.work = from.work.filter((work) => work.id !== move.id);
				if (to) to.work.push({ id: move.id, title: move.title, minutes: move.minutes });
			}
			for (const allocation of plan.weeks) {
				if (plan.completed && allocation.date > monday(plan.completed)) continue;
				const week = byDate.get(allocation.date);
				if (week) week.opportunity += allocation.prep + allocation.participation;
			}
		}
	}
	return weeks;
}

export function criteriaProgress(items: Opportunity[], decisions: Decisions, domain: Domain | null, today: string) {
	if (!domain) return [];
	return CRITERIA[domain].map((criterion) => ({
		...criterion,
		done: items.filter((item) => {
			const outcome = decisions[item.id]?.outcome;
			return (
				item.domain === domain &&
				item.criteria.includes(criterion.id) &&
				!decisions[item.id]?.participation?.lighter &&
				outcome?.link &&
				outcome.at <= today &&
				outcome.status !== "registered" &&
				(criterion.id !== "external" || outcome.external)
			);
		}).length,
	}));
}

export function evidenceWithOutcomes(profile: Profile, items: Opportunity[], decisions: Decisions): Profile["evidence"] {
	const evidence = { ...profile.evidence };
	for (const item of items) {
		const outcome = decisions[item.id]?.outcome;
		if (!outcome?.link || outcome.status === "registered" || outcome.at > profile.today) continue;
		for (const skill of item.exercises) {
			evidence[skill] = [
				...(evidence[skill] ?? []),
				{ level: item.required[skill] ?? 1, source: "reported", at: outcome.at, detail: item.name },
			];
		}
	}
	return evidence;
}

export const EVIDENCE_SOURCE: Record<Evidence["source"], string> = {
	assessed: "Assessed in FORK",
	grade: "Course grade",
	self: "Self-declared",
	reported: "Outcome with a link",
};

function evidenceWeight(evidence: Evidence, today: string) {
	switch (evidence.source) {
		case "assessed":
			return 1;
		case "reported":
			return 0.6;
		case "self":
			return 0.3;
		case "grade":
			return evidence.at ? Math.max(0, 0.8 - (0.15 * Math.max(0, daysBetween(evidence.at, today))) / 365.25) : 0.5;
	}
}

export function skillEvidence(profile: Profile, id: Skill) {
	const evidence = (profile.evidence[id] ?? []).filter((entry) => !entry.at || entry.at <= profile.today);
	// A recent graded check supersedes an older check. A transcript and a self-rating use their own weights.
	const sources = (Object.keys(EVIDENCE_SOURCE) as Evidence["source"][]).map(
		(source) =>
			evidence.filter((entry) => entry.source === source).sort((a, b) => (b.at ?? "").localeCompare(a.at ?? "") || b.level - a.level)[0],
	);
	const best = sources
		.filter((entry) => !!entry)
		.map((entry) => {
			const weight = evidenceWeight(entry, profile.today);
			return { entry, weight, effective: entry.level * weight };
		})
		.sort((a, b) => b.effective - a.effective)[0];
	return best ?? { entry: undefined, weight: 0, effective: 0 };
}

export function eligibility(item: Opportunity, profile: Profile) {
	const rules = item.eligibility ?? {};
	const rows: { label: string; detail: string; pass: boolean }[] = [
		{
			label: rules.year ? `Year ${rules.year} or later` : "Any year",
			detail: profile.year ? `Year ${profile.year}` : "Year unavailable",
			pass: !rules.year || (profile.year ?? 0) >= rules.year,
		},
		{
			label: rules.branch ? `${rules.branch} engineering` : "Any branch",
			detail: profile.programme || "Programme unavailable",
			pass: !rules.branch || profile.programme.toLowerCase().includes(rules.branch.toLowerCase()),
		},
		{
			label: rules.cpi ? `CPI of at least ${rules.cpi}` : "No recorded CPI minimum",
			detail: profile.cpi?.toFixed(2) ?? "CPI unavailable",
			pass: !rules.cpi || (profile.cpi ?? 0) >= rules.cpi,
		},
	];
	if (rules.age)
		rows.push({
			label: `Age ${rules.age}+`,
			detail: profile.age ? `Age ${profile.age}` : "Age unavailable",
			pass: (profile.age ?? 0) >= rules.age,
		});
	if (rules.team)
		rows.push({
			label: `Team of ${rules.team[0] === rules.team[1] ? rules.team[0] : rules.team.join("–")}`,
			detail: profile.team ? `Can form a team of up to ${profile.team}` : "Team size unconfirmed",
			pass: !!profile.team && profile.team >= rules.team[0],
		});
	if (rules.organizerCheck) rows.push({ label: "Organizer eligibility review", detail: "Requires confirmation", pass: false });
	return rows;
}

// Snapshot raw evidence so the passage of time alone doesn't undo a dismissal.
export function evidenceSnapshot(item: Opportunity, profile: Profile) {
	const skills = [...new Set([...Object.keys(item.required), ...item.exercises])].sort() as Skill[];
	return JSON.stringify(skills.map((id) => (profile.evidence[id] ?? []).filter((entry) => !entry.at || entry.at <= profile.today)));
}

export interface Match {
	item: Opportunity;
	mode: Mode;
	cycle?: Cycle;
	prepCycle?: Cycle;
	readiness: number;
	feasibility: number;
	fit: number;
	value: number;
	rank: number;
	tier: "High" | "Medium" | "Low";
	eligibility: ReturnType<typeof eligibility>;
	skills: (ReturnType<typeof skillEvidence> & { id: Skill; required: number; ratio: number; prep: number })[];
	criteria: ReturnType<typeof criteriaProgress>;
	prep: number;
	available: number;
	stale: boolean;
	why: string;
	reasons: string[];
	next: string[];
	reminder?: string;
}

export const openCriteria = (match: Match) =>
	match.criteria.filter((criterion) => match.item.criteria.includes(criterion.id) && criterion.done < criterion.target);

export const horizon = (weeks: Week[], start: string, end: string) =>
	weeks.filter((week) => week.date >= monday(start) && week.date <= monday(end));

export function examConflict(profile: Profile, cycle?: Cycle) {
	return profile.exams.find(
		(exam) =>
			exam.end >= profile.today &&
			(exam.start <= profile.today ||
				(cycle &&
					cycle.confidence !== "ongoing" &&
					((exam.start <= cycle.ends && exam.end >= cycle.starts) ||
						(daysBetween(profile.today, exam.start) <= 14 && exam.start <= cycle.starts)))),
	);
}

export function preparationStart(profile: Profile) {
	const exam = profile.exams.find((period) => period.end >= profile.today && daysBetween(profile.today, period.start) <= 14);
	return exam ? addDays(exam.end, 1) : profile.today;
}

const STRENGTH = { weak: 0.3, medium: 0.6, strong: 1 } as const;
export const PREP_PER_WEEK = 90;
const ACT_READINESS = 0.7;
const ACT_WINDOW_DAYS = 56;

export function score(item: Opportunity, profile: Profile, weeks: Week[], decisions: Decisions, criteria: Match["criteria"]): Match {
	const { today } = profile;
	const cycles = cyclesFor(item, today);
	const cycle = cycles.find((next) => next.closes >= today && next.ends >= today);
	const prepCycle =
		cycle && (cycle.confidence === "ongoing" || cycle.opens >= today ? cycle : cycles.find((next) => next.opens > cycle.closes));
	const skills = (Object.entries(item.required) as [Skill, number][]).map(([id, required]) => {
		const evidence = skillEvidence(profile, id);
		const prep = Math.max(0, Math.round((required - evidence.effective) * SKILLS[id].hours * 2) * 30);
		return { id, required, ...evidence, ratio: Math.min(1, evidence.effective / required), prep };
	});
	const readiness = skills.length ? sum(skills.map((skill) => skill.ratio)) / skills.length : 1;
	const gapPrep = sum(skills.map((skill) => skill.prep));
	const completed = decisions[item.id]?.prep?.completed;
	const prep = gapPrep + (completed && completed <= today ? 0 : item.effort.prep);
	const gaps = (Object.entries(profile.goals) as [Skill, { level: number; weight: number }][]).map(([id, goal]) => ({
		id,
		gap: Math.max(0, goal.level - skillEvidence(profile, id).effective) * goal.weight,
	}));
	const total = sum(gaps.map((entry) => entry.gap));
	const covered = gaps.filter((gap) => item.exercises.includes(gap.id) && gap.gap > 0).sort((a, b) => b.gap - a.gap);
	const open = criteria.filter((criterion) => item.criteria.includes(criterion.id) && criterion.done < criterion.target);
	const fit = item.domain === profile.domain ? Math.min(1, (total ? sum(covered.map((gap) => gap.gap)) / total : 0) + 0.1 * open.length) : 0;
	const available = cycle ? sum(horizon(weeks, today, cycle.confidence === "ongoing" ? cycle.closes : cycle.ends).map(free)) : 0;
	const effort = prep + item.effort.weekly * item.effort.weeks;
	const feasibility = effort ? Math.min(1, available / effort) : 1;
	const value = STRENGTH[item.strength] * (cycle && profile.deadline && cycle.ends > profile.deadline ? 0.45 : 1);
	const rank = fit * value;
	const stale = daysBetween(item.source.checked, today) > 365;
	const exam = examConflict(profile, cycle);
	const busy = Object.values(decisions).some(
		(record) => record.participation && record.participation.end >= today && record.participation.start <= addDays(today, ACT_WINDOW_DAYS),
	);
	const cap = profile.backlog
		? "Your academic record has an active backlog."
		: profile.cpi !== null && profile.cutoff !== undefined && profile.cpi - profile.cutoff <= 0.2
			? `Your CPI (${profile.cpi.toFixed(2)}) is close to the ${profile.cutoff.toFixed(1)} cut-off.`
			: profile.year === 1 && item.selectivity === "selective"
				? "FORK keeps selective programmes light in your first year."
				: busy
					? "You already have an opportunity in your plan."
					: undefined;
	const near = cycle && daysBetween(today, cycle.opens) <= ACT_WINDOW_DAYS;
	const actionable = cycle && !stale && cycle.confidence !== "estimated" && (cycle.confidence === "ongoing" || today <= cycle.starts);
	const due = prepCycle && (prepCycle.confidence === "ongoing" ? prepCycle.closes : addDays(prepCycle.opens, -1));
	const prepStart = preparationStart(profile);
	const nextCycleAfterDeadline = prepCycle && prepCycle.confidence !== "ongoing" && profile.deadline && prepCycle.ends > profile.deadline;
	const canPrepare =
		!nextCycleAfterDeadline &&
		due &&
		due >= prepStart &&
		sum(
			horizon(weeks, prepStart, due)
				.filter((week) => addDays(week.date, 6) <= due)
				.map((week) => Math.min(PREP_PER_WEEK, free(week))),
		) >= prep;
	const goalDeadline = profile.deadline && cycle && cycle.ends > profile.deadline;
	let mode: Mode = "know";
	let reminder: string | undefined;
	if (!cap && !goalDeadline) {
		if (exam && near && readiness >= ACT_READINESS && cycle && (cycle.confidence === "ongoing" || exam.end < cycle.starts)) {
			mode = "later";
			reminder = addDays(exam.end, 1);
		} else if (!exam && actionable && near && readiness >= ACT_READINESS && feasibility === 1) {
			mode = "act";
		} else if (readiness < ACT_READINESS && prep > 0 && canPrepare && !decisions[item.id]?.prep) {
			mode = "prepare";
		} else if (actionable && near && readiness >= ACT_READINESS && feasibility < 1) {
			const next = weeks.find((week) => week.date > monday(today) && week.date <= cycle.closes && free(week) >= item.effort.weekly);
			if (next) {
				mode = "later";
				reminder = next.date;
			}
		}
	}
	const reasons = [
		cap,
		readiness < ACT_READINESS
			? `Your readiness is ${Math.round(readiness * 100)}%. Act now requires at least ${Math.round(ACT_READINESS * 100)}%.`
			: null,
		exam
			? `${exam.name} occupy ${dateLabel(exam.start)} – ${dateLabel(exam.end)}${mode === "later" ? ". You can revisit this after exams." : "."}`
			: null,
		stale ? "The source was checked over a year ago and may be outdated." : null,
		!cycle
			? "The organizer has yet to confirm an upcoming window."
			: cycle.confidence === "estimated"
				? "The window is based on typical timing. Current-cycle dates are unconfirmed."
				: !near
					? `The next window opens ${fullDate(cycle.opens)}.`
					: null,
		feasibility < 1 && cycle ? `This needs about ${hours(effort)} and your plan has ${hours(available)} free across the window.` : null,
		goalDeadline ? "The expected outcome falls after your goal’s target date." : null,
		!goalDeadline && readiness < ACT_READINESS && nextCycleAfterDeadline
			? "The next cycle would finish after your goal’s target date."
			: null,
	].filter((reason): reason is string => !!reason);
	const next = [
		gapPrep
			? `Build ${skills
					.filter((skill) => skill.prep > 0)
					.map((skill) => SKILLS[skill.id].short)
					.join(" and ")} with about ${hours(gapPrep)} of practice.`
			: null,
		reminder ? `Review this again on ${fullDate(reminder)}.` : null,
		cycle && !near ? "Recheck when the window is within eight weeks." : null,
		!actionable && !reminder ? "Check the organizer’s next confirmed dates." : null,
	].filter((reason): reason is string => !!reason);
	const related = covered.slice(0, 2).map(({ id }) => SKILLS[id].name.toLowerCase());
	const why = related.length
		? `${profile.trigger} This builds ${related.join(" and ")} for your ${DOMAINS[item.domain].toLowerCase()} goal.`
		: `${profile.trigger} This gives you a way to collect evidence for your ${DOMAINS[item.domain].toLowerCase()} goal.`;
	return {
		item,
		mode,
		cycle,
		prepCycle,
		readiness,
		feasibility,
		fit,
		value,
		rank,
		tier: rank >= 0.45 ? "High" : rank >= 0.23 ? "Medium" : "Low",
		eligibility: eligibility(item, profile),
		skills,
		criteria,
		prep,
		available,
		stale,
		why,
		reasons,
		next,
		reminder,
	};
}

export function recommend(matches: Match[], profile: Profile, decisions: Decisions) {
	const result: Match[] = [];
	const types = new Set<Opportunity["type"]>();
	const ordered = matches
		.filter((match) => {
			const item = match.item;
			const record = decisions[item.id];
			if (!match.rank || !match.eligibility.every((row) => row.pass)) return false;
			if (
				record?.participation ||
				(record?.reminder && record.reminder > profile.today) ||
				record?.dismissed?.snapshot === evidenceSnapshot(item, profile)
			)
				return false;
			if (!record?.prep) return true;
			return !!record.prep.completed && (match.mode === "act" || match.mode === "later");
		})
		.sort((a, b) => b.rank - a.rank || a.item.id.localeCompare(b.item.id));
	const action = ordered.find((match) => match.mode === "act");
	if (action) {
		result.push(action);
		types.add(action.item.type);
	}
	for (const match of ordered) {
		const { item } = match;
		if (types.has(item.type)) continue;
		result.push(match.mode === "act" ? { ...match, mode: "know", reasons: ["Another opportunity is in your Act now slot."] } : match);
		types.add(item.type);
		if (result.length === 3) break;
	}
	return result;
}
