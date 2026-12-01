/**
 * The academic view (routes/acads.py): a term's courses, electives, minors and double majors. Semester Planning
 * reads it through /planning, with the registration window from the academic calendar.
 */
import { request } from "@/lib/api";

export interface ClassSession {
	day: string; // Mon … Sun
	start: string; // "09:00"
	end: string;
	kind: "lecture" | "tutorial" | "lab" | string;
}

export interface CourseTopic {
	topic_id: string;
	name: string;
	skill: string;
	level: number;
	/** The topic belongs to a skill of the student's goal */
	in_goal: boolean;
}

export interface TermCourse {
	course_id: string;
	name: string;
	credits: number;
	ltp: string;
	kind: string; // Core, Department elective, …
	/** false for an elective slot with no course chosen yet */
	chosen: boolean;
	slot_id: string | null;
	source: "registered" | "plan" | null;
	department: string;
	topics: CourseTopic[];
	sessions: ClassSession[];
	placeholder: boolean;
}

export interface ElectiveOption {
	course_id: string;
	name: string;
	credits: number;
	ltp: string;
	department: string;
	description: string;
	type: string;
	semesters: number[];
	slots: { slot_id: string; name: string; semester: number }[];
	topics: CourseTopic[];
	goal_topics: number;
	/** Already in the student's record */
	taken: boolean;
	chosen_for: string | null;
	placeholder: boolean;
	sessions: ClassSession[];
}

export interface ElectiveSlot {
	slot_id: string;
	name: string;
	type: string;
	credits: number;
	chosen: { course_id: string; name: string } | null;
	/** registered in the record (locked), or picked for the roadmap */
	source: "registered" | "plan" | null;
	options: ElectiveOption[];
	sessions: ClassSession[];
	/** The student's ranking of every course on offer (Semester Planning), first choice first; null until saved */
	preference: string[] | null;
}

export interface Pathway {
	id: string;
	kind: "minor" | "double_major" | string;
	name: string;
	department: string;
	description: string;
	credits: number | null;
	apply_in_semester: number | null;
	window: string | null; // "open now", "passed", "in semester 4"
	rules: { label: string; met: boolean; detail: string }[];
	eligible: boolean;
}

/** An active backlog, which the student may take again this semester as an overload */
export interface Backlog {
	course_id: string;
	name: string;
	credits: number;
	ltp: string;
	/** The semester the course belongs to */
	semester: number | null;
	department: string;
	/** It runs in this term (a course runs in odd or even terms only, like its semester) */
	offered: boolean;
	/** Already among this term's courses */
	in_term: boolean;
	topics: CourseTopic[];
	sessions: ClassSession[];
}

export interface AcadsView {
	programme: { name: string; department: string };
	/** Credits a semester from the institute's rules; null where the rule gives none */
	credit_limit: { min: number | null; max: number | null; source: string | null };
	backlogs: Backlog[];
	semester: number | null;
	term: { term_id: string; season: "odd" | "even"; current: boolean; teaching_start: string; teaching_end: string };
	credits: number;
	courses: TermCourse[];
	electives: { this_term: ElectiveSlot[]; all: ElectiveOption[] };
	minors: Pathway[];
	placeholder: { open_electives: boolean; minors: boolean; timetable: boolean };
}

/** A term's registration window (api/planning_window.py); dates are YYYY-MM-DD, both days included */
export interface PlanningWindow {
	open: boolean;
	/** null when no window lies ahead */
	term_id: string | null;
	opens: string | null;
	closes: string | null;
	/** While open: days until it closes (0 on the last day) */
	days_left?: number;
	/** Before it opens: days until it does */
	days_until?: number;
}

export interface PlanningView {
	window: PlanningWindow;
	/** The term the window plans, or the current term when no window lies ahead */
	view: AcadsView;
}

export const acadsApi = {
	view: () => request<AcadsView>("/api/me/acads"),
	planning: () => request<PlanningView>("/api/me/acads/planning"),
	/** Save a slot's ranking: every course on offer, first choice first. Only while planning is open. */
	saveRanking: (slot_id: string, ranking: string[]) =>
		request<{ slot_id: string; term_id: string; ranking: string[]; updated_at: string }>(`/api/me/acads/planning/preferences/${encodeURIComponent(slot_id)}`, { method: "PUT", body: { ranking } }),
};

/** "Mon 10:00 · Tue 10:00 · Fri 09:00 · Mon 14:00 lab" */
export function meetingTimes(sessions: ClassSession[]): string[] {
	return sessions.map((s) => `${s.day} ${s.start}${s.kind === "lab" ? " lab" : s.kind === "tutorial" ? " tut." : ""}`);
}
