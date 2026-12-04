/**
 * Semester Planning's model, ported from the template (lib/semester/model.ts) and trimmed to what the planner's
 * left side reads: the terms, their pinned courses and elective slots, the student's draft on this device (shortlist
 * and hidden classes), the weekly timetable and the credit load. The elective explorer and the preference ranking
 * are not ported yet.
 */
import type { ClassSession, GoalFit } from "../acads";
import { overlapMinutes } from "./sections.ts";

export type CourseCategory = "open" | "department" | "other";
export type Course = {
	code: string;
	name: string;
	credits: number;
	department: string;
	kind: string;
	category: CourseCategory;
	sessions: ClassSession[];
	description: string;
	skills: string[];
	/** F-041 goal fit, 0-1 (api/fit.py); 0 when it can't be scored */
	goalFit: number;
	fit?: GoalFit;
	ltp?: string;
	taken?: boolean;
	placeholder?: boolean;
};

export type Group = {
	id: string;
	name: string;
	optional?: boolean;
	options: Map<string, ClassSession[]>;
	initial?: string[];
};

export type Term = {
	id: string;
	label: string;
	semester?: number;
	/** "current" is the term Semester Planning is for */
	time: "past" | "current" | "future";
	cgpa?: number;
	pinned: Course[];
	courses: Course[];
	groups: Group[];
	limits?: { normal: number; max: number };
	placeholderTimetable?: boolean;
};

export type Draft = {
	shortlist: string[];
	hidden: string[];
	/** Backlog courses added to this semester as overloads */
	overloads?: string[];
	order: Record<string, string[]>;
	locked?: { at: string; credits: number; groups: { id: string; name: string; optional?: boolean; codes: string[] }[] };
};

export const makeDraft = (term: Term): Draft => ({
	shortlist: [],
	hidden: [],
	order: Object.fromEntries(term.groups.map(({ id, initial }) => [id, initial ?? []])),
});

export const byCode = (term: Term, code?: string) => term.courses.find((course) => course.code === code);

export function forSlot(course: Course, group: Group): Course {
	return { ...course, sessions: group.options.get(course.code) ?? course.sessions };
}

export function conflicts(course: Course, others: Course[]) {
	return others.filter((other) => other.code !== course.code && course.sessions.some((a) => other.sessions.some((b) => overlapMinutes(a, b) > 0)));
}

/** A slot's first choice. The account's (the plan's pick or the saved ranking, lib/semester/academic.ts) comes before
 * this device's order, which nothing edits since the ranking moved to the account */
export const firstChoice = (group: Group, draft: Draft): string | undefined => group.initial?.[0] ?? draft.order[group.id]?.[0];

export function firstChoices(term: Term, draft: Draft): Course[] {
	return term.groups.flatMap((group) => {
		const course = byCode(term, firstChoice(group, draft));
		return course && group.options.has(course.code) ? [forSlot(course, group)] : [];
	});
}

export const creditsOf = (courses: Course[]) => courses.reduce((sum, course) => sum + course.credits, 0);

export function toggleCourse(term: Term, draft: Draft, field: "shortlist" | "hidden", code: string) {
	if (term.time !== "current" || (field === "shortlist" && draft.locked)) return draft;
	if (!byCode(term, code) && !(field === "hidden" && term.pinned.some((course) => course.code === code))) return draft;
	const list = draft[field];
	return { ...draft, [field]: list.includes(code) ? list.filter((id) => id !== code) : [...list, code] };
}

export function timetableCourses(term: Term, draft: Draft, preview?: Course) {
	const courses = new Map([...term.pinned, ...draft.shortlist.flatMap((code) => byCode(term, code) ?? []), ...firstChoices(term, draft)].map((course) => [course.code, course]));
	const visible = [...courses.values()].filter((course) => !draft.hidden.includes(course.code));
	if (preview && !visible.some((course) => course.code === preview.code)) visible.push(preview);
	return { visible, controls: [...courses.values()] };
}

/** Add or remove a backlog course as an overload; only for the term being planned */
export function toggleOverload(term: Term, draft: Draft, code: string): Draft {
	if (term.time !== "current" || draft.locked) return draft;
	const list = draft.overloads ?? [];
	return { ...draft, overloads: list.includes(code) ? list.filter((id) => id !== code) : [...list, code] };
}
