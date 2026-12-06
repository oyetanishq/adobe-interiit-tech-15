export const BASE_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8080";

type HttpMethod = "GET" | "POST" | "PUT" | "PATCH" | "DELETE";

interface RequestOptions {
	method?: HttpMethod;
	body?: unknown;
	headers?: Record<string, string>;
}

export class ApiError extends Error {
	public status: number;

	constructor(status: number, message: string) {
		super(message);
		this.status = status;
		this.name = "ApiError";
	}
}

// Called on every 401, so the auth store can drop a session the server no longer accepts
let onUnauthorized = () => {};
export function setUnauthorizedHandler(handler: () => void) {
	onUnauthorized = handler;
}

// FastAPI errors are {"detail": "..."}, or {"detail": [{"loc": [...], "msg": "..."}]} for invalid input
function errorMessage(body: unknown, fallback: string): string {
	const detail = (body as { detail?: unknown } | null)?.detail;
	if (typeof detail === "string") return detail;
	if (Array.isArray(detail) && detail.length > 0) {
		const { loc, msg } = detail[0] as { loc?: unknown[]; msg?: string };
		const field = loc?.at(-1);
		if (msg) return typeof field === "string" ? `${field}: ${msg}` : msg;
	}
	return fallback;
}

export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
	const { method = "GET", body, headers } = options;

	let res: Response;
	try {
		res = await fetch(`${BASE_URL}${path}`, {
			method,
			credentials: "include", // send the HttpOnly session cookie
			headers: { ...(body !== undefined ? { "Content-Type": "application/json" } : {}), ...headers },
			...(body !== undefined ? { body: JSON.stringify(body) } : {}),
		});
	} catch {
		throw new ApiError(0, "Can't reach the server. Is the API running?");
	}

	if (!res.ok) {
		if (res.status === 401) onUnauthorized();
		const data: unknown = await res.json().catch(() => null);
		throw new ApiError(res.status, errorMessage(data, `Request failed (${res.status})`));
	}

	if (res.status === 204) return undefined as T;
	return res.json() as Promise<T>;
}

// ── Types ────────────────────────────────────────────────────────────────────

export type Role = "admin" | "student";

export interface User {
	id: number;
	email: string;
	name: string;
	role: Role;
	/** Students only: false until they finish onboarding */
	onboarded: boolean;
	/** The companion character (lib/buddy); penguin until chosen */
	buddy?: string;
	/** The profile photo's version (when it last changed); null or missing without one */
	avatar?: number | null;
}

/** A user's profile photo. The version in the URL means a new photo is never served from cache. */
export function avatarUrl(user: Pick<User, "id" | "avatar">): string | null {
	return user.avatar ? `${BASE_URL}/api/users/${user.id}/avatar?v=${user.avatar}` : null;
}

/** The academic profile an admin enters. Everything else on a profile is worked out from the course rows. */
export interface ProfileFields {
	roll_no: string;
	programme_id: string;
	admission_year: number; // the batch
	current_semester: number; // where the student actually is
	honours: boolean;
}

/** A row of the admin's student list. */
export interface Student {
	id: number;
	name: string;
	email: string;
	profile: (ProfileFields & { programme_name: string }) | null; // null: no academic profile yet
	cgpa: number | null;
	active_backlogs: number;
	total_backlogs: number; // includes the active ones
}

export interface Programme {
	id: string;
	name: string;
	degree: string;
	department_id: string;
	department_name: string;
	semesters: number;
}

export type CourseStatus = "passed" | "failed" | "in progress" | "ungraded" | "not chosen";

/** One line of a semester: an attempt at a course, or a course or elective slot with nothing recorded yet. */
export interface CourseLine {
	row_id: number | null; // null when nothing is recorded
	course_id: string | null; // null for an elective slot with no course chosen
	name: string;
	credits: number;
	counts: boolean; // towards credits, SGPA and CGPA (activity courses don't)
	slot_id: string | null; // the elective slot this line fills, or stands for
	slot_name: string | null;
	attempt: number;
	grade: string | null;
	status: CourseStatus;
	source: string | null;
}

export interface SemesterRecord {
	semester: number;
	credits: number; // registered
	sgpa: number | null;
	courses: CourseLine[];
}

export interface CourseRef {
	course_id: string;
	name: string;
}

/** Everything the server works out from the course rows. */
export interface AcademicRecord {
	year: number; // year of study
	expected_semester: number; // where the admission year says the batch is today
	semesters_behind: number;
	cgpa: number | null;
	credits_earned: number;
	active_backlogs: CourseRef[];
	total_backlogs: CourseRef[]; // includes the active ones
	ungraded: number; // lines of earlier semesters with no grade
	semesters: SemesterRecord[];
}

export interface StudentProfile {
	id: number;
	name: string;
	email: string;
	// Both null for an account with no academic profile yet
	profile: (Omit<ProfileFields, "programme_id"> & { programme: Programme }) | null;
	record: AcademicRecord | null;
	reprocessed?: Reprocessed | null; // after an admin's edit: what was redone
}

/** What re-processing did after an admin's edit (docs/data-control/README.md). */
export interface Reprocessed {
	changes: number;
	failed: number;
	plan: "update offered" | "no longer fits" | "unchanged" | "no roadmap yet" | null;
	proposal_id: number | null;
	students_queued: number;
	generation: number | null;
}

export interface Course {
	id: string;
	programme_id: string;
	semester: number;
	name: string;
	ltp: string;
	credits: number;
	kind: "core" | "slot" | "option" | "honours" | "conditional" | "activity" | "summer";
	slots: string[]; // for an option: the elective slots it can fill
}

export interface Grade {
	grade: string;
	points: number | null; // null for pass/fail grades
	passes: boolean;
}

/** What the admin forms choose from. */
export interface Catalogue {
	programmes: Programme[];
	grades: Grade[];
	courses: Course[];
}

/** One place the user is logged in. */
export interface Session {
	id: string;
	created_at: string; // ISO date
	user_agent: string;
	ip: string;
	current: boolean; // the session making the request (this browser)
}

/** Admin registration. */
export interface NewAccount {
	name: string;
	email: string;
	password: string;
}

/** An admin creating a student: the account and its academic profile together. */
export type NewStudent = NewAccount & ProfileFields;

/** An admin editing a student. Also gives a profile to an account that has none. */
export type StudentUpdate = ProfileFields & { name: string };

/** One attempt at a course. The server numbers the attempt. */
export interface NewCourseRow {
	course_id: string;
	semester: number; // the student's semester when they took it
	slot_id?: string; // for an elective: the slot it fills
	grade?: string; // left out while the course is in progress
}

// ── Auth ─────────────────────────────────────────────────────────────────────

export const authApi = {
	me: () => request<User>("/api/auth/me"),

	login: (email: string, password: string) => request<User>("/api/auth/login", { method: "POST", body: { email, password } }),

	/** Creates an admin account and logs it in. */
	register: (account: NewAccount) => request<User>("/api/auth/register", { method: "POST", body: account }),

	logout: () => request<void>("/api/auth/logout", { method: "POST" }),

	/** Change the password; the current one must be right. Every other session is logged out. */
	changePassword: (current_password: string, new_password: string) => request<void>("/api/auth/password", { method: "POST", body: { current_password, new_password } }),
};

// ── Sessions (your own) ──────────────────────────────────────────────────────

export const sessionsApi = {
	list: () => request<Session[]>("/api/auth/sessions"),

	logOut: (id: string) => request<void>(`/api/auth/sessions/${encodeURIComponent(id)}`, { method: "DELETE" }),

	/** Logs out every session except this one. */
	logOutOthers: () => request<void>("/api/auth/sessions", { method: "DELETE" }),
};

// ── Admin ────────────────────────────────────────────────────────────────────

// Every call that changes a student returns the whole profile again, with its numbers worked out afresh
export const adminApi = {
	catalogue: () => request<Catalogue>("/api/admin/catalogue"),

	listStudents: () => request<Student[]>("/api/admin/students"),

	getStudent: (id: number) => request<StudentProfile>(`/api/admin/students/${id}`),

	createStudent: (student: NewStudent) => request<StudentProfile>("/api/admin/students", { method: "POST", body: student }),

	updateStudent: (id: number, student: StudentUpdate) => request<StudentProfile>(`/api/admin/students/${id}`, { method: "PUT", body: student }),

	deleteStudent: (id: number) => request<void>(`/api/admin/students/${id}`, { method: "DELETE" }),

	addCourse: (id: number, row: NewCourseRow) => request<StudentProfile>(`/api/admin/students/${id}/courses`, { method: "POST", body: row }),

	/** `null` clears the grade. */
	gradeCourse: (id: number, rowId: number, grade: string | null) => request<StudentProfile>(`/api/admin/students/${id}/courses/${rowId}`, { method: "PATCH", body: { grade } }),

	removeCourse: (id: number, rowId: number) => request<StudentProfile>(`/api/admin/students/${id}/courses/${rowId}`, { method: "DELETE" }),
};

// ── Profile (your own, as a student) ─────────────────────────────────────────

/** A change of the time for each day: the roadmap is re-planned from tomorrow; `id` undoes it */
export interface WeekChange {
	id: string;
	summary: string;
	weekday_minutes: number[];
	previous_finish: string | null;
	finish_date: string | null;
}

/** New times for each day, previewed: the roadmap re-planned from tomorrow, applied only with changeWeek */
export interface WeekPreview {
	proposal_id: number;
	status: "pending" | "impossible";
	/** Why it can't be applied, when impossible */
	message: string | null;
	weekday_minutes: number[];
	previous_finish: string | null;
	finish_date: string | null;
	changes_total: number;
}

/** No roadmap tasks `before` days ahead of an exam and during it, none for `rest` days after, then back over `ramp` days */
export interface ExamPause {
	on: boolean;
	before: number;
	rest: number;
	ramp: number;
}

/** New exam-pause settings, previewed like a change of times; applied only with changeExamPause */
export interface ExamPausePreview extends Omit<WeekPreview, "weekday_minutes"> {
	exam_pause: ExamPause;
}

/** Applied exam-pause settings; `id` undoes them (the dashboard's adjustments) */
export interface ExamPauseChange extends Omit<WeekChange, "weekday_minutes"> {
	exam_pause: ExamPause;
}

export const profileApi = {
	/** Delete profile: back to before onboarding, keeping the login and the academic record. */
	reset: (phrase: string, password: string) => request<void>("/api/me/reset", { method: "POST", body: { phrase, password } }),
	setBuddy: (buddy: string) => request<{ buddy: string }>("/api/me/buddy", { method: "PUT", body: { buddy } }),
	mine: () => request<StudentProfile>("/api/me/profile"),
	previewWeek: (weekday_minutes: number[]) => request<WeekPreview>("/api/me/profile/week/preview", { method: "POST", body: { weekday_minutes } }),
	changeWeek: (proposal_id: number) => request<WeekChange>("/api/me/profile/week", { method: "POST", body: { proposal_id } }),
	previewExamPause: (p: ExamPause) => request<ExamPausePreview>("/api/me/profile/exam-pause/preview", { method: "POST", body: p }),
	changeExamPause: (proposal_id: number) => request<ExamPauseChange>("/api/me/profile/exam-pause", { method: "POST", body: { proposal_id } }),
	/** Set the profile photo (the server re-encodes it); returns its new version */
	uploadAvatar: async (photo: Blob): Promise<{ avatar: number }> => {
		const form = new FormData();
		form.append("file", photo, "photo");
		let res: Response;
		try {
			res = await fetch(`${BASE_URL}/api/me/avatar`, { method: "PUT", credentials: "include", body: form });
		} catch {
			throw new ApiError(0, "Can't reach the server. Is the API running?");
		}
		const data: unknown = await res.json().catch(() => null);
		if (!res.ok) {
			if (res.status === 401) onUnauthorized();
			throw new ApiError(res.status, errorMessage(data, `Upload failed (${res.status})`));
		}
		return data as { avatar: number };
	},
	removeAvatar: () => request<void>("/api/me/avatar", { method: "DELETE" }),
};
