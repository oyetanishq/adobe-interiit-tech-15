/** Acads (routes/acads.py, docs/fork-redesign Phase 5): this term's courses, electives, minors and double majors. */
import { request } from "@/lib/api";
import type { Proposal } from "@/lib/learn";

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

export interface AcadsView {
	programme: { name: string; department: string };
	semester: number | null;
	term: { term_id: string; season: "odd" | "even"; current: boolean; teaching_start: string; teaching_end: string };
	credits: number;
	courses: TermCourse[];
	electives: { this_term: ElectiveSlot[]; all: ElectiveOption[] };
	minors: Pathway[];
	placeholder: { open_electives: boolean; minors: boolean; timetable: boolean };
}

export const acadsApi = {
	view: () => request<AcadsView>("/api/me/acads"),
	/** The roadmap change card for picking a course for an elective slot (applied only when accepted) */
	choose: (slot_id: string, course_id: string) => request<Proposal>("/api/me/acads/electives", { method: "POST", body: { slot_id, course_id } }),
};

/** "Mon 10:00 · Tue 10:00 · Fri 09:00 · Mon 14:00 lab" */
export function meetingTimes(sessions: ClassSession[]): string[] {
	return sessions.map((s) => `${s.day} ${s.start}${s.kind === "lab" ? " lab" : s.kind === "tutorial" ? " tut." : ""}`);
}
