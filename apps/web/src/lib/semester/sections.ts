/**
 * What each of Semester Planning's tabs holds (pages/semester/tabs.tsx): the compulsory courses, the open and the
 * departmental elective slots (Flexi core counts as departmental), the overloads (active backlogs), and the minors
 * and double majors (shown only between semester 4 and 5).
 */
import type { AcadsView, ClassSession, ElectiveSlot } from "@/lib/acads";

export const TABS = [
	["courses", "Semester courses"],
	["open", "Open electives"],
	["department", "Departmental electives"],
	["overloads", "Overloads"],
	["minors", "Minors & double majors"],
] as const;
export type Tab = (typeof TABS)[number][0];

/** The tabs this view shows: minors and double majors only while they are applied for, between semester 4 and 5
 * (api/pathways.py) */
export function visibleTabs(view: AcadsView) {
	return TABS.filter(([key]) => key !== "minors" || view.minors_window?.open);
}

const isOpen = (type: string) => /open/i.test(type);

/** "Open elective 2" as OE-2, "Department elective 2" as DE-2, a Flexi core slot as Flexi; anything else keeps its name */
export function slotLabel(slot: { name: string }): string {
	const n = slot.name.match(/(\d+)\s*$/)?.[1];
	if (/open elective/i.test(slot.name)) return n ? `OE-${n}` : "OE";
	if (/depart\w* elective/i.test(slot.name)) return n ? `DE-${n}` : "DE";
	if (/flexi/i.test(slot.name)) return "Flexi";
	return slot.name;
}

/** What each tab holds, so the tab bar can show counts */
export function tabContent(view: AcadsView) {
	const slots = view.electives.this_term;
	const chosenInSlot = new Set(slots.flatMap((slot) => (slot.chosen ? [slot.chosen.course_id] : [])));
	const slotIds = new Set(slots.map((slot) => slot.slot_id));
	const core = view.courses.filter((course) => course.chosen && !course.slot_id && course.kind !== "Flexi core");
	// an elective or flexi course already registered through a slot of another semester
	const registered = view.courses.filter((course) => course.chosen && course.slot_id && !slotIds.has(course.slot_id) && !chosenInSlot.has(course.course_id));
	return {
		courses: core,
		open: { slots: slots.filter((slot) => isOpen(slot.type)), registered: registered.filter((course) => isOpen(course.kind)) },
		department: { slots: slots.filter((slot) => !isOpen(slot.type)), registered: registered.filter((course) => !isOpen(course.kind)) },
		overloads: view.backlogs,
		minors: view.minors,
	};
}

export function tabCount(view: AcadsView, tab: Tab): number {
	const content = tabContent(view);
	if (tab === "courses") return content.courses.length;
	if (tab === "overloads") return content.overloads.length;
	if (tab === "minors") return content.minors.length;
	return content[tab].slots.length + content[tab].registered.length;
}

const toMinutes = (time: string) => {
	const [h, m] = time.split(":").map(Number);
	return h * 60 + m;
};

/** Minutes two sessions share: same day, max(0, min(ends) − max(starts)), as the API's clash check (api/eligibility.py) */
export function overlapMinutes(a: ClassSession, b: ClassSession): number {
	if (a.day !== b.day) return 0;
	return Math.max(0, Math.min(toMinutes(a.end), toMinutes(b.end)) - Math.max(toMinutes(a.start), toMinutes(b.start)));
}

/** The courses of the semester whose class times overlap these sessions, with the minutes a week they share */
export function clashesWith(sessions: ClassSession[], view: AcadsView): { course_id: string; minutes: number }[] {
	return view.courses
		.filter((course) => course.chosen)
		.map((course) => ({ course_id: course.course_id, minutes: course.sessions.reduce((sum, b) => sum + sessions.reduce((inner, a) => inner + overlapMinutes(a, b), 0), 0) }))
		.filter((clash) => clash.minutes > 0);
}

/** The saved ranking when it still matches the courses on offer, else the offer's own order (planned course first) */
export function startingOrder(slot: ElectiveSlot): string[] {
	const ids = slot.options.map((option) => option.course_id);
	const saved = slot.preference;
	if (saved && saved.length === ids.length && ids.every((id) => saved.includes(id))) return saved;
	const planned = slot.chosen?.course_id;
	return planned && ids.includes(planned) ? [planned, ...ids.filter((id) => id !== planned)] : ids;
}
