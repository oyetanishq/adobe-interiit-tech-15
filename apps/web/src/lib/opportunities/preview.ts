import { SKILLS, type Effort } from "./catalogue.ts";
import {
	addDays,
	daysBetween,
	earlierDate,
	free,
	fullDate,
	horizon,
	hours,
	laterDate,
	monday,
	preparationStart,
	PREP_PER_WEEK,
	sum,
	totalUsed,
	windowLabel,
	type Allocation,
	type Cycle,
	type Match,
	type Milestone,
	type Profile,
	type Shift,
	type Week,
} from "./radar.ts";

interface Schedule {
	weeks: Week[];
	milestone: Milestone;
	tightest: number;
}

type Attempt = { schedule: Schedule; reason?: never } | { reason: string; schedule?: never };

export interface PlanOption {
	id: "full" | "lighter" | "defer";
	label: string;
	reason?: string;
	schedule?: Schedule;
	reminder?: string;
}

export interface Preview {
	match: Match;
	preparing: boolean;
	before: Week[];
	direct: boolean;
	options: PlanOption[];
	reason?: string;
	alternatives: PlanOption[];
}

function trySchedule(
	match: Match,
	profile: Profile,
	base: Week[],
	effort: Effort,
	prep: number,
	preparing: boolean,
	shifts: Shift[] = [],
): Attempt {
	const cycle = preparing ? match.prepCycle : match.cycle;
	if (!cycle) return { reason: "A planning window is needed to pick dates." };
	const deadline = profile.deadline ?? "9999-12-31";
	const prepBy = cycle.confidence === "ongoing" ? earlierDate(cycle.closes, deadline) : earlierDate(addDays(cycle.opens, -1), deadline);
	const first = monday(profile.today);
	const prepStart = preparing ? preparationStart(profile) : profile.today;
	const starts = preparing
		? [profile.today]
		: cycle.confidence === "ongoing"
			? horizon(base, first, cycle.closes).map((week) => laterDate(week.date, profile.today))
			: [cycle.starts];
	let reason = "There isn’t enough time in the available weeks.";
	for (const start of starts) {
		const run = new Map<string, number>();
		const active = preparing ? [] : Array.from({ length: effort.weeks }, (_, i) => addDays(monday(start), i * 7));
		const ends = active.length ? addDays(active[active.length - 1], 6) : start;
		if (start < profile.today || ends > deadline) {
			reason = "Those dates fall outside your goal’s planning period.";
			continue;
		}
		const unavailable = active.find((date) => {
			const week = base.find((candidate) => candidate.date === date);
			return !week || free(week) < effort.weekly;
		});
		if (unavailable) {
			const week = base.find((candidate) => candidate.date === unavailable);
			reason = !week
				? `Your roadmap has no available time data for the week of ${fullDate(unavailable)}.`
				: week.exam
					? `${week.exam.name} protect the week of ${fullDate(unavailable)}.`
					: `The week of ${fullDate(unavailable)} has ${hours(free(week))} free and this needs ${hours(effort.weekly)}.`;
			continue;
		}
		for (const date of active) run.set(date, effort.weekly);
		const by = preparing ? prepBy : earlierDate(cycle.closes, addDays(monday(start), -1));
		const prepWeeks =
			by >= prepStart ? horizon(base, prepStart, by).filter((week) => (profile.demo && !preparing) || addDays(week.date, 6) <= by) : [];
		let remaining = prep;
		const allocations: Allocation[] = [];
		for (const week of base) {
			const participation = run.get(week.date) ?? 0;
			const prepCapacity = Math.floor((free(week) * Math.min(7, daysBetween(week.date, by) + 1)) / 7);
			const prepMinutes = prepWeeks.includes(week)
				? Math.min(remaining, preparing ? PREP_PER_WEEK : Math.max(PREP_PER_WEEK, effort.weekly), prepCapacity)
				: 0;
			remaining -= prepMinutes;
			if (prepMinutes || participation) allocations.push({ date: week.date, prep: prepMinutes, participation });
		}
		if (remaining || !allocations.length) {
			reason = remaining ? `There’s ${hours(remaining)} of prep left to fit before ${fullDate(by)}.` : "There is no work to schedule.";
			continue;
		}
		const byDate = new Map(allocations.map((allocation) => [allocation.date, allocation]));
		const weeks = base.map((week) => {
			const allocation = byDate.get(week.date);
			return allocation ? { ...week, opportunity: week.opportunity + allocation.prep + allocation.participation } : week;
		});
		const lighter = effort === match.item.lighter?.effort;
		const tasks = lighter
			? [{ title: "Prepare the idea-track submission", minutes: prep }]
			: [
					...match.skills
						.filter((skill) => skill.prep)
						.map((skill) => ({ title: `Practise ${SKILLS[skill.id].name}`, minutes: skill.prep })),
					{ title: "Set up and prepare your submission", minutes: prep - sum(match.skills.map((skill) => skill.prep)) },
				];
		return {
			schedule: {
				weeks,
				tightest: Math.min(...weeks.filter((week) => byDate.has(week.date)).map(free)),
				milestone: {
					name: match.item.name,
					start: laterDate(allocations[0].date, profile.today),
					end: preparing ? addDays(allocations[allocations.length - 1].date, 6) : ends,
					weeks: allocations,
					shifts,
					tasks: tasks.filter((task) => task.minutes > 0),
				},
			},
		};
	}
	return { reason };
}

function shiftedOption(match: Match, profile: Profile, before: Week[], work: Week["work"][number], preparing: boolean): PlanOption | undefined {
	const sources = before.filter((week) => week.work.some((entry) => entry.id === work.id));
	const first = sources[0].date;
	const last = sources[sources.length - 1].date;
	for (let start = addDays(last, 7); start <= before[before.length - 1].date; start = addDays(start, 7)) {
		const offset = daysBetween(first, start);
		const shifts = sources.map((week) => ({
			id: work.id,
			title: work.title,
			minutes: sum(week.work.filter((entry) => entry.id === work.id).map((entry) => entry.minutes)),
			from: week.date,
			to: addDays(week.date, offset),
		}));
		if (
			shifts.some(
				(shift) =>
					!before.some((week) => week.date === shift.to && free(week) >= shift.minutes) ||
					(profile.deadline && addDays(shift.to, 6) > profile.deadline),
			)
		)
			continue;
		const replacements = new Map(shifts.map((shift) => [shift.to, { id: work.id, title: work.title, minutes: shift.minutes }]));
		const candidate = before.map((week) => ({
			...week,
			work: [...week.work.filter((entry) => entry.id !== work.id), ...(replacements.has(week.date) ? [replacements.get(week.date)!] : [])],
		}));
		const attempt = trySchedule(match, profile, candidate, match.item.effort, match.prep, preparing, shifts);
		if (attempt.schedule) return { id: "full", label: `Accept and move ${work.title}`, schedule: attempt.schedule };
	}
	return undefined;
}

export function previewPlan(match: Match, profile: Profile, before: Week[], nextCycle?: Cycle): Preview {
	const preparing = match.mode === "prepare";
	const direct = trySchedule(match, profile, before, match.item.effort, match.prep, preparing);
	const approved = direct.schedule && direct.schedule.tightest > 0;
	const verb = preparing ? "Add prep to roadmap" : "Add to roadmap";
	const work = new Map(before.flatMap((week) => week.work.filter((entry) => entry.canMove).map((entry) => [entry.id, entry] as const)));
	const moves =
		profile.demo && !direct.schedule
			? [...work.values()].map((entry) => shiftedOption(match, profile, before, entry, preparing)).filter((option) => !!option)
			: [];
	const full = moves[0] ?? {
		id: "full" as const,
		label: direct.schedule && !approved ? "Accept with no free buffer in the busiest week" : verb,
		...direct,
	};
	if (approved) return { match, preparing, before, direct: true, options: [full], alternatives: [] };
	const variant = match.item.lighter;
	const light = !preparing && variant ? trySchedule(match, profile, before, variant.effort, variant.effort.prep, preparing) : null;
	if (light?.schedule && variant) light.schedule.milestone = { ...light.schedule.milestone, name: variant.title, lighter: true };
	const afterDeadline = nextCycle && profile.deadline && nextCycle.ends > profile.deadline;
	const options: PlanOption[] = [
		full,
		{
			id: "lighter",
			label: variant && !preparing ? `Accept a lighter version · ${variant.title}` : "Accept a lighter version",
			...(light ?? { reason: "This opportunity has no lighter version for this decision." }),
		},
		{
			id: "defer",
			label: nextCycle ? `Revisit the next cycle · ${windowLabel(match.item, nextCycle)}` : "Revisit the next cycle",
			reminder: !afterDeadline ? nextCycle?.opens : undefined,
			reason: !nextCycle
				? "There’s no known next cycle."
				: afterDeadline
					? "The next cycle would produce evidence after your goal’s target date."
					: undefined,
		},
	];
	return { match, preparing, before, direct: false, options, reason: direct.reason, alternatives: moves.slice(1) };
}

export function planLoad(preview: Preview, option?: PlanOption) {
	const after = new Map(option?.schedule?.weeks.map((week) => [week.date, week]));
	const shown = preview.before.slice(0, 8);
	for (const week of preview.before.slice(8)) {
		const planned = after.get(week.date);
		if (planned && (planned.opportunity !== week.opportunity || totalUsed(planned) !== totalUsed(week))) shown.push(week);
	}
	return shown.map((before) => ({ before, after: after.get(before.date) ?? before }));
}

export function readinessAfter(profile: Profile, shifts: Shift[]) {
	if (!shifts.length) return profile.finish;
	const last = shifts
		.map((shift) => addDays(shift.to, 6))
		.sort()
		.at(-1)!;
	return profile.finish ? laterDate(profile.finish, last) : last;
}
