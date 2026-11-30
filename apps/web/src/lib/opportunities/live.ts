import { useEffect, useState } from "react";
import { request } from "@/lib/api";
import { calendarApi, type CalendarDay } from "@/lib/calendar";
import { learnApi, type MasteryView, type OnboardingState, type PlanDay, type PlanSummary } from "@/lib/learn";
import { SKILLS, type Domain, type Skill } from "./catalogue";
import { addDays, fullDate, monday, sum, type Evidence, type Exam, type Profile, type Week } from "./radar";

interface RoadmapRead {
	today: string;
	summary: PlanSummary;
	plan: { days: PlanDay[] };
	settings?: { weekday_minutes?: number[]; breaks?: { from: string; to: string }[] };
}

const LOOKAHEAD = 12;

function goalDomain(goal: MasteryView["goal"]): Domain | null {
	const id = goal.variant_id;
	if (id.startsWith("sde")) return "sde";
	if (id.startsWith("chemical")) return "chemical";
	if (id.startsWith("product") || id.startsWith("pm_")) return "product";
	return null;
}

function examPeriods(days: CalendarDay[]) {
	const exams: Exam[] = [];
	for (const day of days) {
		for (const exam of day.academic.filter((event) => event.kind === "exam")) {
			const previous = exams.find((period) => period.name === exam.title && addDays(period.end, 1) === day.date);
			if (previous) previous.end = day.date;
			else exams.push({ name: exam.title, start: day.date, end: day.date });
		}
	}
	return exams;
}

function fromRoadmap(name: string, setup: OnboardingState, mastery: MasteryView, roadmap: RoadmapRead, days: CalendarDay[]): Profile {
	const today = roadmap.today;
	const exams = examPeriods(days);
	const evidence: Profile["evidence"] = {};
	const goals: Profile["goals"] = {};
	let latest: { at: string; skill: Skill } | undefined;
	for (const skill of mastery.skills) {
		if (!Object.hasOwn(SKILLS, skill.skill_id)) continue;
		const id = skill.skill_id as Skill;
		goals[id] = { level: skill.required_level, weight: skill.weight };
		const entries: Evidence[] = [];
		for (const item of skill.topics.flatMap((topic) => topic.evidence)) {
			if (item.source !== "score" && item.source !== "grade") continue;
			const at = item.at?.slice(0, 10);
			entries.push({
				source: item.source === "score" ? "assessed" : "grade",
				level: Math.max(0, Math.min(item.level, skill.shown ?? item.level)),
				at,
				detail: item.detail,
			});
			if (item.source === "score" && at && at <= today && (!latest || at > latest.at)) latest = { at, skill: id };
		}
		const self = setup.settings.skill_confidence[id];
		if (self > 0) entries.push({ level: self, source: "self" });
		evidence[id] = entries;
	}
	const start = monday(today);
	const planDays = new Map(roadmap.plan.days.map((day) => [day.date, day]));
	const calendarDays = new Map(days.map((day) => [day.date, day]));
	const weekdayMinutes = roadmap.settings?.weekday_minutes ?? setup.settings.weekday_minutes;
	const breaks = roadmap.settings?.breaks ?? [];
	const budget = sum(weekdayMinutes);
	const weeks: Week[] = Array.from({ length: LOOKAHEAD }, (_, i) => {
		const date = addDays(start, i * 7);
		const week: Week = {
			date,
			budget: 0,
			coursework: 0,
			commitments: 0,
			work: [],
			opportunity: 0,
			exam: exams.find((exam) => exam.start <= addDays(date, 6) && exam.end >= date),
		};
		for (let j = 0; j < 7; j++) {
			const day = addDays(date, j);
			if (day < today) continue;
			const planDay = planDays.get(day);
			const onBreak = breaks.some((period) => period.from <= day && day <= period.to);
			week.budget += onBreak ? 0 : (planDay?.minutes.available ?? weekdayMinutes[j] ?? 0);
			for (const entry of planDay?.entries ?? []) {
				if (entry.kind === "semester") week.coursework += entry.minutes;
				else if (entry.kind === "extra") week.commitments += entry.minutes;
				else week.work.push({ id: entry.module_id ?? entry.task_id ?? entry.title, title: entry.title, minutes: entry.minutes });
			}
			week.commitments += sum((calendarDays.get(day)?.items ?? []).filter((item) => !item.done).map((item) => item.minutes ?? 0));
		}
		return week;
	});
	return {
		name,
		today,
		budget,
		weeks,
		exams,
		goals,
		evidence,
		programme: setup.programme?.programme.name ?? "",
		semester: setup.programme?.current_semester ?? null,
		year: setup.record?.year ?? null,
		cpi: setup.record?.cpi ?? null,
		backlog: !!setup.record?.active_backlogs.length,
		domain: goalDomain(mastery.goal),
		goal: mastery.goal.name,
		deadline: roadmap.summary.hard_date,
		finish: roadmap.summary.finish_date,
		trigger: latest
			? `FORK used your ${SKILLS[latest.skill].short} assessment from ${fullDate(latest.at)} and your current roadmap.`
			: "FORK checked your goal, skills and upcoming roadmap.",
	};
}

async function loadProfile(name: string) {
	const [setup, mastery, roadmap] = await Promise.all([learnApi.onboarding(), learnApi.mastery(), request<RoadmapRead>("/api/me/plan")]);
	const from = monday(roadmap.today);
	const firstEnd = addDays(from, 41);
	const [first, second] = await Promise.all([
		calendarApi.range(from, firstEnd),
		calendarApi.range(addDays(firstEnd, 1), addDays(from, LOOKAHEAD * 7 - 1)),
	]);
	return fromRoadmap(name, setup, mastery, roadmap, [...first.days, ...second.days]);
}

export function useOpportunityProfile(name: string, enabled: boolean) {
	const [result, setResult] = useState<{ profile?: Profile; error?: string }>({});
	const [attempt, setAttempt] = useState(0);
	useEffect(() => {
		if (!enabled) return;
		let latest = 0;
		let live = true;
		const load = async () => {
			const id = ++latest;
			try {
				const profile = await loadProfile(name);
				if (live && id === latest) setResult({ profile });
			} catch {
				if (live && id === latest) setResult({ error: "Your learning profile or upcoming calendar could not be loaded." });
			}
		};
		void load();
		const visible = () => {
			if (document.visibilityState === "visible") void load();
		};
		window.addEventListener("plan-changed", load);
		document.addEventListener("visibilitychange", visible);
		return () => {
			live = false;
			window.removeEventListener("plan-changed", load);
			document.removeEventListener("visibilitychange", visible);
		};
	}, [attempt, enabled, name]);
	return {
		...result,
		retry: () => {
			setResult({});
			setAttempt((value) => value + 1);
		},
	};
}
