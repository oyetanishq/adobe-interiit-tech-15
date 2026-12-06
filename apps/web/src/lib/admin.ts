/**
 * The admin's data control (docs/data-control/README.md, api/routes/admin_data.py and admin_courses.py): a student's
 * scores and plan settings, the course catalogue, and the log of every change with what re-processing did.
 * Every write is re-processed before it answers; `reason` is stored with the change.
 */
import { request, type Reprocessed } from "@/lib/api";

const why = (reason?: string) => (reason?.trim() ? { headers: { "X-Change-Reason": encodeURIComponent(reason.trim()) } } : {});

// ── Scores ───────────────────────────────────────────────────────────────────

export interface ScoreAttempt {
	id: number;
	question_id: string;
	title: string;
	kind: "mcq" | "written" | "practical";
	topic_id: string;
	topic: string;
	context: string;
	correct: boolean | null;
	score: number | null;
	status: string;
	at: string;
	voided_at: string | null;
	void_reason: string | null;
	simulated: boolean;
	counted: boolean;
	why: string | null; // why it does not count
}

export interface ScoreResult {
	id: number;
	at: string;
	topic_id: string;
	topic: string;
	score: number;
	source: string;
	simulated: boolean;
	label: string | null;
}

export interface ScoreCheck {
	id: number;
	purpose: string;
	topics: string[];
	status: string;
	started_at: string;
	finished_at: string | null;
}

export interface SimTopic {
	topic_id: string;
	name: string;
	skill: string;
	mcq: number;
}

export interface Scores {
	attempts: ScoreAttempt[];
	results: ScoreResult[];
	checks: ScoreCheck[];
	topics: SimTopic[];
	reprocessed?: Reprocessed;
	// after a simulated result
	asked?: number;
	right?: number;
	counting?: number;
	note?: string | null;
}

export interface PlanSettings {
	settings: {
		goal_variant_id: string | null;
		goal: string | null;
		guidance_goal: string | null;
		target_date: string | null;
		mode: "full" | "compress";
		hours: Record<string, number>;
		include_semester: boolean;
		breaks: { from: string; to: string; label?: string }[];
		elective_choices: Record<string, string>;
	} | null;
	plan: { version: number; reason: string; total_hours?: number; end_date?: string; status?: string } | null;
}

export interface SettingsOffer {
	proposal_id: number;
	status: "pending" | "impossible";
	label: string;
	note: string | null;
}

// ── Changes ──────────────────────────────────────────────────────────────────

export type ChangeStatus = "pending" | "processing" | "done" | "failed" | "skipped";

export interface DataChange {
	id: number;
	entity: string;
	entity_id: string | null;
	op: "insert" | "update" | "delete" | "fanout";
	student_id: number | null;
	student: string | null;
	summary: string;
	before: Record<string, unknown> | null;
	after: Record<string, unknown> | null;
	source: "admin_api" | "adminer" | "reprocess" | string;
	actor: string | null;
	reason: string | null;
	status: ChangeStatus;
	attempts: number;
	result: Record<string, unknown> | null;
	error: string | null;
	created_at: string;
	processed_at: string | null;
}

export interface Changes {
	changes: DataChange[];
	counts: Partial<Record<ChangeStatus, number>>;
	catalogue: { generation: number; changed_at: string; served: number | null };
	next: number | null;
}

// ── Courses ──────────────────────────────────────────────────────────────────

export type CourseKind = "core" | "slot" | "option" | "honours" | "conditional" | "activity" | "summer";

export interface CourseListRow {
	id: string;
	programme_id: string;
	semester: number;
	name: string;
	credits: number;
	kind: CourseKind;
	slots: string[];
	type: string; // what a person calls it: "Core", "Open elective", "Department elective" ...
	mode: "offline" | "online";
	department: string;
	mapping_status: "mapped" | "unmapped" | null;
	updated_at: string;
	topics: number;
	prerequisites: number;
	students: number;
}

/** A semester's elective slot ("Open elective 1"): an elective is offered by naming the slots it can fill. */
export interface ElectiveSlot {
	id: string;
	programme_id: string;
	semester: number;
	name: string;
	credits: number;
	type: string; // "Open elective", "Department elective", "Humanities elective", "Flexi core" ...
	options: number;
}

export interface CourseTopic {
	topic_id: string;
	level: number;
	status: string;
	note: string;
	name: string;
	skill_id: string | null;
	skill: string;
	known: boolean;
	// from a suggestion
	score?: number;
	matched?: string[];
	quote?: string;
	by?: "words" | "model";
}

export interface CourseFields {
	name: string;
	programme_id: string;
	semester: number;
	credits: number;
	ltp: string;
	kind: CourseKind;
	slots: string[];
	streams: string[];
	department: string;
	description: string;
	objectives: string[];
	mode: "offline" | "online";
}

export interface CourseDetail extends CourseFields {
	id: string;
	mapping_status: "mapped" | "unmapped" | null;
	mapping_note: string | null;
	updated_at: string;
	type: string;
	topics: CourseTopic[];
	prerequisites: { id: string; name: string }[];
	unlocks: { id: string; name: string }[];
	slot_names: Record<string, string>;
	options: string[];
	students: number;
	served: boolean;
	reprocessed?: Reprocessed;
}

export interface Taxonomy {
	skills: { skill_id: string; name: string; domain: string; topics: { topic_id: string; name: string }[] }[];
}

export interface Suggestions {
	suggestions: CourseTopic[];
	candidates: CourseTopic[];
	by: "words" | "model";
	fits: boolean;
	note: string | null;
	model_error: string | null;
}

export interface TopicLevel {
	topic_id: string;
	level: number;
}

export const dataApi = {
	scores: (id: number) => request<Scores>(`/api/admin/students/${id}/scores`),
	rescore: (id: number, attemptId: number, body: { score?: number; correct?: boolean }, reason?: string) =>
		request<Scores>(`/api/admin/students/${id}/attempts/${attemptId}`, { method: "PATCH", body, ...why(reason) }),
	voidAttempt: (id: number, attemptId: number, reason: string) =>
		request<Scores>(`/api/admin/students/${id}/attempts/${attemptId}/void`, { method: "POST", body: { reason }, ...why(reason) }),
	restoreAttempt: (id: number, attemptId: number) => request<Scores>(`/api/admin/students/${id}/attempts/${attemptId}/restore`, { method: "POST" }),
	simulate: (id: number, body: { topic_id: string; score: number; questions: number; label: string }, reason?: string) =>
		request<Scores>(`/api/admin/students/${id}/scores`, { method: "POST", body, ...why(reason) }),

	settings: (id: number) => request<PlanSettings>(`/api/admin/students/${id}/settings`),
	proposeSettings: (id: number, tool: "set_hours" | "change_deadline", args: Record<string, unknown>, reason?: string) =>
		request<SettingsOffer>(`/api/admin/students/${id}/settings/propose`, { method: "POST", body: { tool, args }, ...why(reason) }),

	changes: (filters: { student_id?: number; status?: string; source?: string; entity?: string; before?: number } = {}) => {
		const q = new URLSearchParams(Object.entries(filters).filter(([, v]) => v !== undefined && v !== "").map(([k, v]) => [k, String(v)]));
		return request<Changes>(`/api/admin/changes${q.size ? `?${q}` : ""}`);
	},
	retry: (changeId: number) => request<{ change: DataChange }>(`/api/admin/changes/${changeId}/retry`, { method: "POST" }),

	courses: () => request<{ courses: CourseListRow[]; slots: ElectiveSlot[]; unmapped: number; generation: number | null }>("/api/admin/courses"),
	course: (id: string) => request<CourseDetail>(`/api/admin/courses/${encodeURIComponent(id)}`),
	taxonomy: () => request<Taxonomy>("/api/admin/taxonomy"),
	updateCourse: (id: string, body: CourseFields, reason?: string) => request<CourseDetail>(`/api/admin/courses/${encodeURIComponent(id)}`, { method: "PUT", body, ...why(reason) }),
	setTopics: (id: string, topics: TopicLevel[], reason?: string) =>
		request<CourseDetail>(`/api/admin/courses/${encodeURIComponent(id)}/topics`, { method: "PUT", body: { topics }, ...why(reason) }),
	setPrerequisites: (id: string, needs: string[], reason?: string) =>
		request<CourseDetail>(`/api/admin/courses/${encodeURIComponent(id)}/prerequisites`, { method: "PUT", body: { needs }, ...why(reason) }),
	createCourse: (body: CourseFields & { id: string; topics: TopicLevel[]; prerequisites: string[] }, reason?: string) =>
		request<CourseDetail>("/api/admin/courses", { method: "POST", body, ...why(reason) }),
	suggestTopics: (body: { name: string; description: string; objectives: string[]; use_model: boolean }) =>
		request<Suggestions>("/api/admin/courses/suggest-topics", { method: "POST", body }),
};

/** One line on what re-processing did, for a toast or a note on the page. */
export function reprocessedLine(r: Reprocessed | null | undefined): string {
	if (!r) return "Saved.";
	if (r.failed) return "Saved, but re-processing failed: see Changes.";
	if (r.generation !== null) return `Saved. Catalogue v${r.generation} is live${r.students_queued ? `; ${r.students_queued} student${r.students_queued === 1 ? "" : "s"} being re-checked` : ""}.`;
	const plan = {
		"update offered": "a roadmap update is waiting in the student's bell",
		"no longer fits": "the roadmap no longer fits; the student's bell says so",
		unchanged: "the roadmap is unchanged",
		"no roadmap yet": "the student has no roadmap yet",
	}[r.plan ?? "unchanged"];
	return `Saved and re-processed: ${plan}.`;
}
