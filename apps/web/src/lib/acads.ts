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

/** How well a course fits the goal (api/fit.py, handoff F-041): the share of what is still left for the goal that it
 * covers, each goal skill weighted by its necessity and the student's remaining gap. INSUFFICIENT_DATA (score null)
 * when the course has no syllabus on file or the catalogue maps under 80% of the goal. */
export interface GoalFit {
	score: number | null;
	band: "HIGH" | "MEDIUM" | "LOW" | "INSUFFICIENT_DATA";
	/** Share of the goal's weight the catalogue can't speak to */
	missing_weight: number;
	/** The two goal skills that give most of the score, with each one's part of it */
	reasons: { skill_id: string; name: string; share: number }[];
	/** One plain sentence built from the numbers */
	why: string;
}

/** The semester draft's weekly study load against the student's study hours (api/fit.py, handoff F-042): an estimate
 * from L-T-P (2 h per lecture hour, 1 per tutorial hour) with a 20% margin. Never from grades. */
export interface Workload {
	status: "LOW LOAD" | "WATCH" | "OVER CAPACITY" | "UNKNOWN" | "NONE";
	/** Load with the margin over study hours; null when unknown or the study hours are 0 */
	ratio: number | null;
	/** Weekly hours with the 20% margin */
	hours: number;
	/** Weekly hours before the margin */
	course_hours: number;
	capacity_hours: number | null;
	buffer: number;
	courses: { course_id: string; hours: number | null }[];
	/** Courses with no L-T-P on file */
	missing: string[];
	estimate: true;
}

export interface TermCourse {
	course_id: string;
	name: string;
	credits: number;
	ltp: string;
	/** Weekly hours outside class, estimated from L-T-P; null when not known */
	weekly_hours: number | null;
	kind: string; // Core, Department elective, …
	/** false for an elective slot with no course chosen yet */
	chosen: boolean;
	slot_id: string | null;
	source: "registered" | "plan" | null;
	department: string;
	topics: CourseTopic[];
	fit: GoalFit;
	sessions: ClassSession[];
	placeholder: boolean;
	/** What it teaches of the roadmap's modules before and after the mid-sem, and how much is done; null when nothing */
	study?: CourseStudy | null;
	/** Related to the student's guided goal (docs/guidance-goals/README.md); null when not */
	guidance?: GuidedCourse | null;
}

/** A course matched by hand to a guided goal from its name ("assumed"): a hint, not evidence */
export interface GuidedCourse {
	goal: string;
	why: string;
	mapping: "assumed";
}

/** A course's modules for one half of the term (docs/roadmap/semester-and-roadmap.md): due the day before that half's exams */
export interface CourseHalf {
	modules: number;
	done: number;
	minutes: number;
	done_minutes: number;
	due: string;
}
export type CourseStudy = Record<"before" | "after", CourseHalf>;

/** Hours, to the half hour, for a number of minutes */
export const hoursLabel = (minutes: number) => `${Math.round(minutes / 30) / 2} h`;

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
	fit: GoalFit;
	weekly_hours: number | null;
	/** Already in the student's record */
	taken: boolean;
	/** The student ruled it out (a lock): left out of every slot's options */
	ruled_out: boolean;
	chosen_for: string | null;
	placeholder: boolean;
	sessions: ClassSession[];
	/** What past students found (api/course_insights.py summaries); a value is null below the minimum number of students */
	stats?: OptionStats | null;
	/** Chosen for this slot: the roadmap modules it would teach, which then come off the roadmap (slot options only) */
	roadmap?: { modules: number; minutes: number } | null;
	guidance?: GuidedCourse | null;
}

export interface OptionStats {
	reviews: number;
	rating: number | null;
	/** median independent study hours a week */
	hours: number | null;
	/** share of reviewers who said attendance isn't taken */
	no_attendance: number | null;
	grade_points: number | null;
	graded: number;
}

export interface Share {
	key: string;
	label: string;
	count: number;
	share: number;
}

/** GET /api/me/acads/courses/{id}/insights: worked out from the records and reviews in the database */
export interface CourseInsights {
	course_id: string;
	min_students: number;
	grades: { n: number; mean_points: number | null; bins: { grade: string; count: number; share: number }[] };
	reviews: {
		n: number;
		enough: boolean;
		rating?: { mean: number; bins: { stars: number; count: number; share: number }[] };
		hours?: { bins: { label: string; count: number; share: number }[]; most: string; median: number };
		reasons?: Share[];
		attendance?: Share[];
		quizzes?: Share[];
		comments: { text: string; rating: number; hours: number; year: number }[];
		comments_total?: number;
	};
	pathways: {
		prerequisites: { course_id: string; name: string; status: "passed" | "taking" | "failed" | "missing" }[];
		unlocks: { course_id: string; name: string }[];
		similar: { course_id: string; name: string; shared_topics: number }[];
		source: string;
	};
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

/** Where a rule comes from, read from its seed file's status line (api/eligibility.provenance); "missing" when the
 * institute's rules on file don't give it at all */
export interface Provenance {
	label: "verified" | "assumed" | "placeholder" | "missing";
	note: string;
	/** strategy B16: how fresh (F-049), whether it holds this term, and whether Kibo may state it as official */
	official_status?: "VERIFIED" | "ASSUMED" | "PLACEHOLDER" | "STALE";
	can_assert?: boolean;
	freshness?: { checked: string | null; band: "RECENT" | "REVIEW_SOON" | "REVIEW_NOW" | "UNDATED"; label: string };
	validity?: { status: "VALID" | "BLOCK" | "UNKNOWN"; note: string | null };
}

/** A rule checked three ways: met (true), not met (false), or unknown (null: the record or the rules can't say yet) */
export interface RuleCheck {
	label: string;
	pass: boolean | null;
	detail: string;
}

export interface Pathway {
	id: string;
	kind: "minor" | "double_major" | string;
	name: string;
	department: string;
	description: string;
	credits: number | null;
	/** One rule for every programme: CGPA 8.0 or higher (api/pathways.py) */
	rules: RuleCheck[];
	/** true only when the rule is met; null when the record can't say */
	eligible: boolean | null;
	status: "pass" | "fail" | "unknown";
	source: Provenance;
	/** Goal fit of its courses taken together (api/fit.programme_fit) */
	fit: GoalFit;
	/** The courses the fit was worked out from: the programme's own list ("listed", every course, `mapped` when its
	 * syllabus is mapped to topics) or, when it lists none, its department's courses in the catalogue ("department") */
	fit_courses: { course_id: string; name: string; credits: number | null; mapped: boolean }[];
	fit_basis: "listed" | "department";
}

/** When minors and double majors are applied for: from the day after semester 4's end-sem exams to the day before
 * semester 5's teaching starts, both days included (api/pathways.py). The tab shows only while it is open. */
export interface MinorsWindow {
	open: boolean;
	state: "open" | "not yet" | "passed" | "unknown";
	opens: string | null;
	closes: string | null;
	days_left?: number;
	days_until?: number;
}

/** May a backlog be taken again as an overload: a precheck, never approval. UNKNOWN while a rule is missing */
export interface OverloadPrecheck {
	status: "PASS" | "FAIL" | "UNKNOWN";
	checks: (RuleCheck & { key: string; source: Provenance | null })[];
	next_step: string;
	permission: string;
}

/** Courses meeting at the same time: every clashing pair with its overlap in minutes a week. CLEAR only when every
 * class time is known */
export interface ClashCheck {
	status: "CLASH" | "CLEAR" | "UNKNOWN";
	pairs: { courses: [string, string]; minutes: number; meetings: { day: string; minutes: number; a: string; b: string }[] }[];
	/** Courses whose class times aren't known */
	unresolved: string[];
}

/** POST /planning/check: a draft's clashes and its overloads' prechecks, with all of them counted together */
export interface PlanCheck {
	workload: Workload;
	clashes: ClashCheck;
	overloads: { credits: number; max: number | null; status: OverloadPrecheck["status"] | null; items: (OverloadPrecheck & { course_id: string })[] };
}

/** An active backlog, which the student may take again this semester as an overload */
export interface Backlog {
	course_id: string;
	name: string;
	credits: number;
	ltp: string;
	weekly_hours: number | null;
	/** The semester the course belongs to */
	semester: number | null;
	department: string;
	/** It runs in this term (a course runs in odd or even terms only, like its semester) */
	offered: boolean;
	/** Already among this term's courses */
	in_term: boolean;
	topics: CourseTopic[];
	sessions: ClassSession[];
	/** Adding this one alone */
	precheck: OverloadPrecheck;
	/** Its clashes with this term's courses */
	clash: ClashCheck;
}

export interface AcadsView {
	programme: { name: string; department: string };
	/** Credits a semester from the institute's rules; null where the rule gives none */
	credit_limit: { min: number | null; max: number | null; source: string | null; provenance: Provenance };
	backlogs: Backlog[];
	semester: number | null;
	term: { term_id: string; season: "odd" | "even"; current: boolean; teaching_start: string; teaching_end: string };
	credits: number;
	/** The study hours a week the student set; null when not set */
	capacity_hours: number | null;
	courses: TermCourse[];
	electives: { this_term: ElectiveSlot[]; all: ElectiveOption[] };
	minors: Pathway[];
	minors_window: MinorsWindow;
	placeholder: { open_electives: boolean; minors: boolean; timetable: boolean };
	provenance: Record<"credit_limit" | "minors" | "timetable" | "open_electives" | "grades" | "overload", Provenance>;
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
	/** What past students found in a course: grades, reviews, workload, pathways */
	insights: (course_id: string) => request<CourseInsights>(`/api/me/acads/courses/${encodeURIComponent(course_id)}/insights`),
	/** Check a draft: clashes between the chosen sections, and the overloads added. Nothing is saved. */
	check: (sections: { course_id: string; slot_id?: string | null }[], overloads: string[]) =>
		request<PlanCheck>("/api/me/acads/planning/check", { method: "POST", body: { sections, overloads } }),
};

/** "High fit", "Not enough course data", … for a fit band */
export function fitLabel(fit: GoalFit): string {
	return { HIGH: "High fit", MEDIUM: "Medium fit", LOW: "Low fit", INSUFFICIENT_DATA: "Fit unknown" }[fit.band];
}

/** "62% goal fit", or "Fit unknown" when it can't be scored */
export function fitPercent(fit: GoalFit): string {
	return fit.score === null ? "Fit unknown" : `${Math.round(100 * fit.score)}% goal fit`;
}

/** "Placeholder data", "Assumed rule", … for the tag beside a rule or limit */
export function provenanceLabel(p: Provenance): string {
	if (p.official_status === "STALE") return "Out-of-date rule";
	return { verified: "Verified rule", assumed: "Assumed rule", placeholder: "Placeholder data", missing: "No rule on file" }[p.label];
}

/** The hover text for a rule's tag: its source, when it was last checked, and whether it holds this term */
export function provenanceNote(p: Provenance): string {
	const checked = p.freshness ? (p.freshness.checked ? `${p.freshness.label} (${p.freshness.checked}).` : "Never dated.") : "";
	const holds = p.validity?.status === "BLOCK" ? (p.validity.note ?? "Doesn’t apply to this term.") : "";
	return [p.note, checked, holds].filter(Boolean).join(" ");
}

/** "Mon 09:30–09:55" style lines for a clashing pair */
export function clashText(pair: ClashCheck["pairs"][number]): string {
	return `${pair.courses[0]} and ${pair.courses[1]}: ${pair.minutes} min a week (${pair.meetings.map((m) => `${m.day} ${m.minutes} min`).join(", ")})`;
}

/** "Mon 10:00 · Tue 10:00 · Fri 09:00 · Mon 14:00 lab" */
export function meetingTimes(sessions: ClassSession[]): string[] {
	return sessions.map((s) => `${s.day} ${s.start}${s.kind === "lab" ? " lab" : s.kind === "tutorial" ? " tut." : ""}`);
}
