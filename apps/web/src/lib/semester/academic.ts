import type { AcadsView, ElectiveOption, TermCourse } from "../acads";
import type { StudentProfile } from "../api";
import type { Course, CourseCategory, Group, Term } from "./model";

/*
 * The planner's terms from the student's own data, ported from the template (lib/semester/academic.ts): the term
 * Semester Planning is for (its courses, elective slots and an optional overload group), with the semesters on the
 * record before and after it.
 */

function category(kind: string): CourseCategory {
	if (/open/i.test(kind)) return "open";
	if (/dept|department/i.test(kind)) return "department";
	return "other";
}

function asCourse(course: ElectiveOption): Course {
	return {
		code: course.course_id,
		name: course.name,
		department: course.department,
		credits: course.credits,
		ltp: course.ltp,
		kind: course.type,
		category: category(course.type),
		sessions: course.sessions,
		description: course.description,
		skills: [...new Set(course.topics.map((topic) => topic.skill))],
		goalFit: course.fit.score ?? 0,
		fit: course.fit,
		taken: course.taken,
		placeholder: course.placeholder,
	};
}

function fixed(course: TermCourse): Course {
	return {
		code: course.course_id,
		name: course.name,
		department: course.department,
		credits: course.credits,
		ltp: course.ltp,
		kind: course.kind,
		category: category(course.kind),
		sessions: course.sessions,
		description: "",
		skills: [...new Set(course.topics.map((topic) => topic.skill))],
		goalFit: course.fit.score ?? 0,
		fit: course.fit,
		placeholder: course.placeholder,
	};
}

export function academicTerms(view: AcadsView, student?: StudentProfile): Term[] {
	const pinned = view.courses.filter((course) => course.chosen && course.source !== "plan").map(fixed);
	const pinnedCodes = new Set(pinned.map((course) => course.code));
	const options = new Map(view.electives.all.map((course) => [course.course_id, asCourse(course)]));
	const scheduled = new Set<string>();
	const groups: Group[] = [];
	for (const slot of view.electives.this_term) {
		if (slot.source === "registered") continue;
		const available = new Map<string, ElectiveOption["sessions"]>();
		for (const course of slot.options) {
			const id = course.course_id;
			const planned = slot.chosen?.course_id === id && slot.source === "plan";
			if (pinnedCodes.has(id) || (course.taken && !planned)) continue;
			if (planned || !scheduled.has(id) || (course.sessions.length && !options.get(id)?.sessions.length)) {
				options.set(id, { ...asCourse(course), taken: false });
				scheduled.add(id);
			}
			available.set(id, course.sessions);
		}
		// the slot's first choice: the top of the ranking saved to the account, else the course the plan picked
		// (the ranking pop-up's own starting order, lib/semester/sections.ts startingOrder)
		const code = [...(slot.preference ?? []), slot.chosen?.course_id].find((id) => id && available.has(id));
		groups.push({ id: slot.slot_id, name: slot.name, options: available, initial: code ? [code] : undefined });
	}
	const overloads = new Map(groups.flatMap((group) => [...group.options]).map(([id, sessions]) => [id, options.get(id)?.sessions ?? sessions]));
	if (overloads.size) groups.push({ id: "overload", name: "Overload", optional: true, options: overloads });
	const current: Term = {
		id: view.term.term_id,
		label: view.semester == null ? view.term.term_id : `Semester ${view.semester}`,
		semester: view.semester ?? undefined,
		time: "current",
		cgpa: student?.record?.cgpa ?? undefined,
		pinned,
		courses: [...options.values()],
		groups,
		placeholderTimetable: view.placeholder.timetable,
	};
	const records: Term[] = (student?.record?.semesters ?? []).flatMap((record) => {
		if (view.semester == null || record.semester === view.semester) return [];
		const time = record.semester < view.semester ? ("past" as const) : ("future" as const);
		const pinned = new Map<string, Course>();
		for (const row of record.courses) {
			if (!row.course_id || row.status === "not chosen" || (time === "past" && row.row_id == null && !row.grade)) continue;
			pinned.set(row.course_id, {
				code: row.course_id,
				name: row.name,
				credits: row.credits,
				category: "other",
				kind: time === "past" ? "Recorded course" : "Curriculum",
				department: view.programme.department,
				sessions: [],
				description: "",
				skills: [],
				goalFit: 0,
			});
		}
		return [{ id: `semester-${record.semester}`, label: `Semester ${record.semester}`, semester: record.semester, time, pinned: [...pinned.values()], courses: [], groups: [] }];
	});
	return [...records, current].sort((a, b) => (a.semester ?? 0) - (b.semester ?? 0));
}
