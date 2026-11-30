import type { ClassSession } from "../acads";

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
	goalFit: number;
	interests?: string[];
	prerequisite?: string;
	chance?: number;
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
	time: "past" | "current" | "future";
	cpi?: number;
	pinned: Course[];
	courses: Course[];
	groups: Group[];
	limits?: { normal: number; max: number; overloadCpi: number };
	placeholderTimetable?: boolean;
	example?: boolean;
};

export type Draft = {
	shortlist: string[];
	hidden: string[];
	order: Record<string, string[]>;
	locked?: { at: string; credits: number; groups: { id: string; name: string; optional?: boolean; codes: string[] }[] };
};

export const CATEGORIES = [
	["recommended", "Recommended"],
	["all", "All courses"],
	["open", "Open electives"],
	["department", "Departmental electives"],
	["overloads", "Overloads"],
	["shortlisted", "Shortlisted"],
] as const;
export type Category = (typeof CATEGORIES)[number][0];
export type Filters = { category: Category; query: string; department: string; credits: string; eligible: boolean; fit: boolean };

export const makeDraft = (term: Term): Draft => ({
	shortlist: [],
	hidden: [],
	order: Object.fromEntries(term.groups.map(({ id, initial }) => [id, initial ?? []])),
});

export const byCode = (term: Term, code?: string) => term.courses.find((course) => course.code === code);
export const ranked = (term: Term) => [...term.courses].sort((a, b) => b.goalFit - a.goalFit);

export function forSlot(course: Course, group: Group): Course {
	return { ...course, sessions: group.options.get(course.code) ?? course.sessions };
}

export function conflicts(course: Course, others: Course[]) {
	return others.filter((other) => other.code !== course.code && course.sessions.some((a) =>
		other.sessions.some((b) => a.day === b.day && a.start < b.end && b.start < a.end),
	));
}

export function courseFit(course: Course, term: Term) {
	const clash = conflicts(course, term.pinned);
	return {
		clash: clash.length > 0,
		text: clash.length ? `Overlaps ${clash.map((item) => item.code).join(", ")}` : course.sessions.length ? "Fits pinned timetable" : "Class times unavailable",
	};
}

export const chanceOf = (course: Course) => course.chance === undefined ? "Insufficient data" : `${course.chance}% CNF`;

export function firstChoices(term: Term, draft: Draft): Course[] {
	return term.groups.flatMap((group) => {
		const course = byCode(term, draft.order[group.id]?.[0]);
		return course && group.options.has(course.code) ? [forSlot(course, group)] : [];
	});
}

export const creditsOf = (courses: Course[]) => courses.reduce((sum, course) => sum + course.credits, 0);

export function validate(term: Term, draft: Draft) {
	const issues = new Set<string>();
	const rows = term.groups.map((group) => {
		const codes = draft.order[group.id] ?? [];
		if (!group.optional && !codes.length) issues.add(`Rank at least one course for ${group.name}.`);
		return codes.flatMap((code) => {
			const course = byCode(term, code);
			if (!course || !group.options.has(code) || course.taken) {
				issues.add(`${code} is unavailable for ${group.name}.`);
				return [];
			}
			if (course.prerequisite) issues.add(`${code} requires prior completion of ${course.prerequisite}.`);
			return [forSlot(course, group)];
		});
	});
	if (!rows.some((courses) => courses.length)) issues.add("Add a course to your preference order.");
	for (const [index, list] of rows.entries()) {
		const later = rows.slice(index + 1).flat();
		for (const course of list) {
			if (later.some(({ code }) => code === course.code) || list.filter(({ code }) => code === course.code).length > 1) issues.add(`${course.code} appears more than once.`);
			for (const other of conflicts(course, [...term.pinned, ...later])) issues.add(`${course.code} clashes with ${other.code}.`);
		}
	}
	const { limits } = term;
	if (limits) {
		const highest = creditsOf(term.pinned) + rows.reduce((sum, list) => sum + Math.max(0, ...list.map(({ credits }) => credits)), 0);
		if (highest > limits.max) issues.add(`A ranked combination exceeds the ${limits.max}-credit limit.`);
		const hasOverload = term.groups.some((group, index) => group.optional && rows[index].length > 0);
		if (hasOverload && (term.cpi ?? 0) < limits.overloadCpi) issues.add(`An overload requires a CPI of ${limits.overloadCpi.toFixed(1)} in this example.`);
	}
	return [...issues];
}

export function availableFor(group: Group, term: Term, draft: Draft) {
	const selected = new Set(term.groups.flatMap(({ id }) => draft.order[id] ?? []));
	return ranked(term).filter((course) => group.options.has(course.code) && !course.taken && !selected.has(course.code));
}

export function addPreference(term: Term, draft: Draft, groupId: string, code: string) {
	if (draft.locked || term.time !== "current") return draft;
	const group = term.groups.find(({ id }) => id === groupId);
	if (!group || !availableFor(group, term, draft).some((course) => course.code === code)) return draft;
	return { ...draft, order: { ...draft.order, [groupId]: [...(draft.order[groupId] ?? []), code] } };
}

export function arrangePreference(term: Term, draft: Draft, group: string, index: number, action: "up" | "down" | "remove") {
	if (draft.locked || term.time !== "current" || !term.groups.some(({ id }) => id === group)) return draft;
	const list = [...(draft.order[group] ?? [])];
	if (!Number.isInteger(index) || index < 0 || index >= list.length) return draft;
	const next = action === "up" ? index - 1 : index + 1;
	if (action === "remove") list.splice(index, 1);
	else {
		if (next < 0 || next >= list.length) return draft;
		[list[index], list[next]] = [list[next], list[index]];
	}
	return { ...draft, order: { ...draft.order, [group]: list } };
}

export function toggleCourse(term: Term, draft: Draft, field: "shortlist" | "hidden", code: string) {
	if (term.time !== "current" || (field === "shortlist" && draft.locked)) return draft;
	if (!byCode(term, code) && !(field === "hidden" && term.pinned.some((course) => course.code === code))) return draft;
	const list = draft[field];
	return { ...draft, [field]: list.includes(code) ? list.filter((id) => id !== code) : [...list, code] };
}

export function lockDraft(term: Term, draft: Draft, at: string) {
	if (draft.locked || term.time !== "current" || validate(term, draft).length) return draft;
	const groups = term.groups.map(({ id, name, optional }) => ({ id, name, optional, codes: [...(draft.order[id] ?? [])] }));
	return { ...draft, locked: { at, credits: creditsOf([...term.pinned, ...firstChoices(term, draft)]), groups } };
}

export function filterCourses(term: Term, draft: Draft, filters: Filters) {
	const offered = new Set(term.groups.flatMap((group) => [...group.options.keys()]));
	const optional = new Set(term.groups.filter((group) => group.optional).flatMap((group) => [...group.options.keys()]));
	const eligibility = (course: Course) => offered.has(course.code) && !course.taken && !course.prerequisite;
	const query = filters.query.trim().toLocaleLowerCase();
	return ranked(term).filter((course) => {
		const category = filters.category;
		if (category === "recommended" && (!course.goalFit || !offered.has(course.code))) return false;
		if (category === "shortlisted" && !draft.shortlist.includes(course.code)) return false;
		if (category === "overloads" && !optional.has(course.code)) return false;
		if ((category === "open" || category === "department") && course.category !== category) return false;
		return (!filters.department || course.department === filters.department) &&
			(!filters.credits || course.credits === Number(filters.credits)) &&
			(!filters.eligible || eligibility(course)) &&
			(!filters.fit || (course.sessions.length > 0 && !conflicts(course, term.pinned).length)) &&
			`${course.code} ${course.name}`.toLocaleLowerCase().includes(query);
	});
}

export function timetableCourses(term: Term, draft: Draft, preview?: Course) {
	const courses = new Map([...term.pinned, ...draft.shortlist.flatMap((code) => byCode(term, code) ?? []), ...firstChoices(term, draft)]
		.map((course) => [course.code, course]));
	const visible = [...courses.values()].filter((course) => !draft.hidden.includes(course.code));
	if (preview && !visible.some((course) => course.code === preview.code)) visible.push(preview);
	return { visible, controls: [...courses.values()] };
}
