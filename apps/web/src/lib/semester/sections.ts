/**
 * What each of Semester Planning's tabs holds (pages/semester/tabs.tsx): the compulsory courses, the open and the
 * departmental elective slots (Flexi core counts as departmental), and the overloads (active backlogs).
 */
import type { AcadsView, ClassSession, ElectiveSlot } from "@/lib/acads";

export const TABS = [
	["courses", "Semester courses"],
	["open", "Open electives"],
	["department", "Departmental electives"],
	["overloads", "Overloads"],
] as const;
export type Tab = (typeof TABS)[number][0];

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
	};
}

export function tabCount(view: AcadsView, tab: Tab): number {
	const content = tabContent(view);
	if (tab === "courses") return content.courses.length;
	if (tab === "overloads") return content.overloads.length;
	return content[tab].slots.length + content[tab].registered.length;
}

/** The courses of the semester whose class times overlap these sessions */
export function clashesWith(sessions: ClassSession[], view: AcadsView): string[] {
	const overlaps = (a: ClassSession, b: ClassSession) => a.day === b.day && a.start < b.end && b.start < a.end;
	return view.courses.filter((course) => course.chosen && course.sessions.some((b) => sessions.some((a) => overlaps(a, b)))).map((course) => course.course_id);
}

/** The saved ranking when it still matches the courses on offer, else the offer's own order (planned course first) */
export function startingOrder(slot: ElectiveSlot): string[] {
	const ids = slot.options.map((option) => option.course_id);
	const saved = slot.preference;
	if (saved && saved.length === ids.length && ids.every((id) => saved.includes(id))) return saved;
	const planned = slot.chosen?.course_id;
	return planned && ids.includes(planned) ? [planned, ...ids.filter((id) => id !== planned)] : ids;
}
