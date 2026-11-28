/** The student's learning journey: onboarding, roadmap, practice, mastery and the buddy chat. */
import type { ChipTone } from "@/components/ui";
import { ApiError, request } from "@/lib/api";

const BASE_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8080";

// ── Shared ───────────────────────────────────────────────────────────────────

export type Importance = "MUST" | "SHOULD" | "COULD";

export const IMPORTANCE_TONE: Record<Importance, ChipTone> = { MUST: "alert", SHOULD: "upcoming", COULD: "plain" };

export interface PlanSummary {
	status: "fits" | "does_not_fit";
	mode: "full" | "compress";
	hard_date: string;
	finish_date: string | null;
	goal_hours: number;
	shortfall_hours: number;
	slack_hours: number;
	modules: number;
	cuts: number;
}

// ── Onboarding ───────────────────────────────────────────────────────────────

export interface GoalOption {
	variant_id: string;
	name: string;
	skills: { skill_id: string; name: string; importance: Importance; required_level: number }[];
	/** A first small step: the earliest module of the goal's most necessary skill */
	first_experiment: { title: string; minutes: number; topic: string; skill: string } | null;
}

/** The onboarding screens, in order (FORK flow, docs/fork-redesign Phase 1). */
export type OnboardingScreen =
	| "identity"
	| "goals"
	| "domain-detail"
	| "career-compare"
	| "diagnostic-intro"
	| "skills-setup"
	| "check-intro"
	| "diagnostic"
	| "check-done"
	| "results"
	| "preferences"
	| "practice-setup"
	| "week-setup"
	| "plan-build"
	| "first-week"
	| "first-action";

export type OverallLevel = "beginner" | "intermediate" | "advanced";

/** What the student told their buddy during onboarding */
export interface PreferenceNotes {
	learning?: string;
	practice?: string;
	avoid?: string[];
}

export interface OnboardingState {
	onboarded: boolean;
	today: string;
	/** Where the student left off; null on a first visit */
	screen: OnboardingScreen | null;
	has_profile: boolean;
	record: { cpi: number | null; credits_earned: number; year: number; active_backlogs: { course_id: string; name: string }[] } | null;
	programme: { roll_no: string; programme: { name: string }; current_semester: number; admission_year: number } | null;
	settings: {
		goal_variant_id: string | null;
		hard_date: string | null;
		mode: "full" | "compress";
		include_semester: boolean;
		weekday_minutes: number[];
		self_rating: Record<string, Rating>;
		overall_level: OverallLevel | null;
		/** 0 not explored … 4 can teach others; a missing skill is "not sure" */
		skill_confidence: Record<string, number>;
		learning_formats: string[];
		practice_types: string[];
		/** The template's practice settings: fb (feedback), dif, len (session length), mis (on a mistake), start */
		practice_style: Record<string, string>;
		preference_notes: PreferenceNotes;
	};
	goals: GoalOption[];
	term: { term_id: string; teaching_start: string; endsem_end: string; courses: { course_id: string; name: string; credits: number }[] } | null;
	date_presets: { label: string; date: string }[];
}

export type Rating = "new" | "some" | "confident";

export interface SettingsUpdate {
	goal_variant_id?: string;
	include_semester?: boolean;
	weekday_minutes?: number[];
	hard_date?: string;
	mode?: "full" | "compress";
	self_rating?: Record<string, Rating>;
	overall_level?: OverallLevel;
	skill_confidence?: Record<string, number>;
	learning_formats?: string[];
	practice_types?: string[];
	practice_style?: Record<string, string>;
	preference_notes?: PreferenceNotes;
	screen?: OnboardingScreen;
}

export interface DatePreview {
	full: PlanSummary;
	fit_options: { more_minutes_per_day: number | null; later_date: string | null } | null;
	compress: (PlanSummary & { note: string | null; shortened: number; dropped: number; cut_titles: string[] }) | null;
}

export interface Question {
	id: string;
	kind: "mcq" | "practical" | "written";
	software: string;
	topic_id: string;
	skill_id: string;
	title: string;
	difficulty: string | null;
	/** Coding tasks: the languages a student may use, e.g. ["cpp", "python"] */
	languages?: string[];
	statement_md: string;
	options: { id: string; text: string }[];
}

export type Language = "cpp" | "python";

export interface DiagTopic {
	skill_id: string;
	topic_id: string;
	name: string;
	level: number;
	asked: number;
	correct: number;
	stopped: boolean;
	score?: number;
}

export interface DiagView {
	progress: { asked: number; max: number; topic: DiagTopic | null; finished: boolean; results: DiagTopic[] };
	question: Question | null;
	graded?: Graded;
}

export interface Graded {
	correct: boolean;
	correct_option_id: string;
	explanation: string | null;
	counted?: boolean;
}

// ── Roadmap ──────────────────────────────────────────────────────────────────

export interface Suggestion {
	topic_id: string;
	topic: string;
	course_id: string;
	course: string;
	score: number;
	why: string;
	questions: number;
	minutes: number;
	mcq_count: number;
	practicals: number;
}

export interface PlanEntry {
	kind: "semester" | "goal" | "one_shot" | "extra";
	/** Semester self-study blocks: an id to mark them done */
	block_id?: string;
	title: string;
	minutes: number;
	module_id?: string;
	modules?: string[];
	task_id?: string;
	unit_id?: string;
	course_id?: string;
	topic_id?: string | null;
	skill_id?: string | null;
	class?: Importance;
	part?: string;
	done: boolean;
}

export interface PlanDay {
	date: string;
	kind: string;
	minutes: { available: number; semester: number; goal: number };
	entries: PlanEntry[];
}

export interface Change {
	module_id: string;
	title: string;
	change: string;
	reason: string;
	from: string[] | null;
	to: string[] | null;
}

export interface PlanView {
	version: number;
	reason: string;
	created_at: string;
	today: string;
	goal: { variant_id: string; name: string };
	summary: PlanSummary;
	plan: { days: PlanDay[]; cuts: { title: string; action: string; class: Importance; minutes_before: number; minutes_after: number }[]; rule_checks: { term_id: string; credits: number; status: string }[]; extra_tasks?: Record<string, { title: string; topic_id: string }> };
	skills: Record<string, string>;
	topics: Record<string, { name: string; skill_id: string }>;
	settings: { hard_date: string; mode: string; include_semester: boolean; weekday_minutes: number[]; breaks: { from: string; to: string; reason?: string }[]; extra_tasks: { id: string; topic_id: string; title: string; count?: number }[] };
}

export interface HistoryRow {
	version: number;
	reason: string;
	created_at: string;
	summary: { finish_date: string | null; goal_minutes: number };
	status: string;
	changes: Change[] | null;
}

export interface TodayView {
	today: string;
	version: number;
	summary: PlanSummary;
	day: PlanDay | null;
	upcoming: PlanDay[];
	missed: (PlanEntry & { date: string })[];
	missed_count: number;
}

export interface ReplanChoice {
	offered: boolean;
	finish_date: string | null;
	why_not: string | null;
	summary: PlanSummary;
	changes: Change[];
	keeps_previous_finish_date?: boolean;
	shortened?: number;
	dropped?: number;
}

export interface ReplanView {
	missed: { id: string; kind: string; planned_for: string }[];
	shift: ReplanChoice;
	compress: ReplanChoice;
	other_options: { more_minutes_per_day: number | null; later_date: string | null } | null;
}

export interface UpdatePreview {
	new_scores: number;
	changed: boolean;
	current: PlanSummary;
	proposed: PlanSummary;
	changes: Change[];
	changes_total: number;
}

// ── Mastery ──────────────────────────────────────────────────────────────────

export type Band = "LOW" | "DEVELOPING" | "READY" | "PROVISIONAL" | "UNKNOWN";
export type GapBand = "SMALL" | "MODERATE" | "LARGE" | "UNKNOWN";

export interface TopicMastery {
	topic_id: string;
	name: string;
	required_level: number;
	shown_level: number;
	demonstrated: boolean;
	weak: boolean;
	p: number | null;
	band: Band;
	items: number;
	correct: number;
	modules_total: number;
	modules_finished: number;
	modules_left_minutes: number;
	evidence: { source: string; level: number; detail: string; at: string | null }[];
}

export interface SkillMastery {
	skill_id: string;
	name: string;
	importance: Importance;
	required_level: number;
	weight: number;
	shown: number | null;
	gap: number | null;
	gap_band: GapBand;
	topics_demonstrated: number;
	topics: TopicMastery[];
	modules_total: number;
	modules_finished: number;
	minutes_left: number;
}

export interface MasteryView {
	goal: { variant_id: string; name: string };
	gap: number | null;
	gap_band: GapBand;
	unknown_skills: string[];
	skills: SkillMastery[];
}

// ── Practice ─────────────────────────────────────────────────────────────────

export interface PracticeTopic {
	topic_id: string;
	name: string;
	skill_id: string;
	skill: string;
	in_goal: boolean;
	counts: Partial<Record<"mcq" | "practical" | "written", number>>;
}

export interface TopicPractice {
	topic_id: string;
	name: string;
	skill: string;
	mcq_count: number;
	items: { id: string; kind: string; software: string; languages?: string[]; title: string; difficulty: string | null; last: { score: number | null; status: string } | null }[];
}

export interface Quiz {
	quiz_id: string;
	topic_id: string;
	questions: Question[];
}

export interface QuizGraded extends Graded {
	finished: boolean;
	score: number | null;
	answered: number;
	total: number;
}

export interface QuestionDetail extends Question {
	grader: { available: boolean; reason?: string | null; formats?: string[]; max_size_mb?: number; rubric?: { id: string; label: string; marks: number; description?: string }[]; files?: { name: string; size?: number }[] } | null;
	attempts: { id: number; status: string; score: number | null; created_at: string }[];
}

export interface AttemptView {
	id: number;
	/** A run from the editor: sample tests only, not counted as evidence */
	run?: boolean;
	status: "pending" | "graded" | "failed";
	stage?: string;
	detail?: string;
	score?: number | null;
	result?: GraderResult | null;
}

export interface GraderResult {
	report?: {
		total_marks: number;
		obtained_marks: number;
		percentage: number;
		criteria: { id: string; label: string; max_marks: number; awarded_marks: number; status: string; explanation?: string }[];
	};
	feedback?: { overall?: string } | null;
	visual?: {
		kind?: string;
		language?: Language;
		compiler?: { compiled: boolean; version?: string; warnings?: string | string[] | number; diagnostics?: string };
		tests?: { id: string; group: string; verdict: string; time_ms?: number; visible: boolean; input?: string; expected?: string; actual?: string; note?: string }[];
		/** SQL: one entry per dataset; only the sample one carries rows */
		datasets?: SqlDataset[];
		/** Notebook: each code cell as it ran */
		cells?: NotebookCell[];
		completed?: boolean;
	} | null;
	error?: { code: string; message: string };
}

export interface SqlTable {
	columns: string[];
	rows: unknown[][];
	total: number;
}

export interface SqlDataset {
	group: string;
	visible: boolean;
	verdict: string;
	time_ms?: number;
	note?: string | null;
	error?: string | null;
	expected?: SqlTable;
	actual?: SqlTable;
}

export interface NotebookCell {
	index: number | null;
	status: string;
	output: string;
	result?: string | null;
	error?: string | null;
	images?: string[];
}

export type PlaygroundTool = "cpp" | "python" | "sql" | "notebook";

export interface PlaygroundInfo {
	available: boolean;
	reason?: string;
	datasets: string[];
}

export type PlaygroundOutput =
	| {
			kind: "program";
			language: Language;
			version?: string;
			compiled: boolean;
			diagnostics: string;
			/** ok | runtime_error | time_limit | memory_limit | output_limit (null if it didn't compile) */
			status: string | null;
			exit_code?: number | null;
			signal?: number | null;
			time_ms?: number;
			memory_mb?: number;
			stdout: string;
			stderr: string;
	  }
	| {
			kind: "sql";
			version?: string;
			status: string;
			error: string | null;
			columns: string[];
			rows: unknown[][];
			truncated: boolean;
			statements: { sql: string; type: string; rows: number | null }[];
			time_ms?: number;
	  }
	| { kind: "notebook"; version?: string; completed: boolean; cells: NotebookCell[] };

export interface PlaygroundRun {
	status: "pending" | "done" | "failed";
	stage?: string;
	output?: PlaygroundOutput;
	error?: string;
}

export interface WrittenGrade {
	score: number;
	feedback: string;
	criteria: { criterion: string; met: string; comment: string }[];
}

// ── Chat ─────────────────────────────────────────────────────────────────────

export interface Proposal {
	id: number;
	status: "pending" | "accepted" | "rejected" | "stale" | "impossible";
	label: string;
	before: PlanSummary;
	after: PlanSummary;
	changes: Change[];
	moved: number;
	note: string | null;
	alternatives: { fit_options?: { more_minutes_per_day: number | null; later_date: string | null }; compress?: PlanSummary & { dropped: number; shortened: number; note: string | null } } | null;
}

export interface ChatMessage {
	id: number;
	session_id: number;
	role: "user" | "assistant";
	content: string;
	created_at: string;
	proposal: Proposal | null;
}

export interface ChatView {
	enabled: boolean;
	session_id: number;
	messages: ChatMessage[];
}

export type ChatEvent = { type: "text"; data: string } | { type: "tool"; data: string } | { type: "proposal"; data: Proposal } | { type: "done"; data: unknown } | { type: "error"; data: string };

/** Sends a message and calls `onEvent` for each server-sent event as it arrives. */
export async function streamChat(message: string, onEvent: (e: ChatEvent) => void): Promise<void> {
	let res: Response;
	try {
		res = await fetch(`${BASE_URL}/api/me/chat`, {
			method: "POST",
			credentials: "include",
			headers: { "Content-Type": "application/json" },
			body: JSON.stringify({ message }),
		});
	} catch {
		throw new ApiError(0, "Can't reach the server.");
	}
	if (!res.ok || !res.body) {
		const data = (await res.json().catch(() => null)) as { detail?: string } | null;
		throw new ApiError(res.status, data?.detail ?? `Request failed (${res.status})`);
	}
	const reader = res.body.getReader();
	const decoder = new TextDecoder();
	let buffer = "";
	for (;;) {
		const { value, done } = await reader.read();
		if (done) break;
		buffer += decoder.decode(value, { stream: true });
		let cut;
		while ((cut = buffer.indexOf("\n\n")) >= 0) {
			const block = buffer.slice(0, cut);
			buffer = buffer.slice(cut + 2);
			const type = /^event: (.*)$/m.exec(block)?.[1];
			const data = /^data: (.*)$/m.exec(block)?.[1];
			if (type && data !== undefined) onEvent({ type, data: JSON.parse(data) } as ChatEvent);
		}
	}
}

// ── Endpoints ────────────────────────────────────────────────────────────────

export const learnApi = {
	onboarding: () => request<OnboardingState>("/api/me/onboarding"),
	saveSettings: (body: SettingsUpdate) => request<{ status: string }>("/api/me/onboarding/settings", { method: "PUT", body }),
	previewDate: (hard_date: string) => request<DatePreview>("/api/me/onboarding/preview", { method: "POST", body: { hard_date } }),
	diagStart: () => request<DiagView>("/api/me/onboarding/diagnostic/start", { method: "POST" }),
	diagAnswer: (question_id: string, option_id: string, response_ms: number) =>
		request<DiagView>("/api/me/onboarding/diagnostic/answer", { method: "POST", body: { question_id, option_id, response_ms } }),
	diagRestart: () => request<DiagView>("/api/me/onboarding/diagnostic/restart", { method: "POST" }),
	/** The skill check as it stands; 404 when it was never started */
	diagGet: () => request<DiagView>("/api/me/onboarding/diagnostic"),
	finish: () => request<{ summary: PlanSummary }>("/api/me/onboarding/finish", { method: "POST" }),

	plan: () => request<PlanView>("/api/me/plan"),
	planMap: () => request<unknown>("/api/me/plan/map"),
	history: () => request<HistoryRow[]>("/api/me/plan/history"),
	today: () => request<TodayView>("/api/me/today"),
	done: (body: { module_id?: string; task_id?: string; unit_id?: string; spent_minutes?: number }) => request<{ status: string }>("/api/me/plan/done", { method: "POST", body }),
	replanOptions: () => request<ReplanView>("/api/me/plan/replan"),
	replan: (option: "shift" | "compress") => request<{ summary: PlanSummary }>("/api/me/plan/replan", { method: "POST", body: { option } }),
	updatePreview: () => request<UpdatePreview>("/api/me/plan/update"),
	applyUpdate: () => request<{ summary: PlanSummary }>("/api/me/plan/update", { method: "POST" }),
	courseBlock: (block_id: string, done: boolean) => request<{ status: string }>("/api/me/plan/course-block", { method: "POST", body: { block_id, done } }),
	suggestions: (limit = 2) => request<{ enabled: boolean; items: Suggestion[] }>(`/api/me/practice/suggestions?limit=${limit}`),
	addTestToPlan: (topic_id: string, count = 5) => request<Proposal>("/api/me/proposals", { method: "POST", body: { topic_id, count } }),
	advanceClock: (days: number) => request<{ today: string }>("/api/me/clock", { method: "POST", body: { days } }),
	resetClock: () => request<{ today: string }>("/api/me/clock/reset", { method: "POST" }),

	mastery: () => request<MasteryView>("/api/me/mastery"),

	practiceTopics: () => request<PracticeTopic[]>("/api/me/practice/topics"),
	practiceTopic: (id: string) => request<TopicPractice>(`/api/me/practice/topics/${encodeURIComponent(id)}`),
	startQuiz: (topic_id: string, count = 5, task_id?: string) => request<Quiz>("/api/me/quiz", { method: "POST", body: { topic_id, count, task_id } }),
	answerQuiz: (quiz_id: string, question_id: string, option_id: string, response_ms: number) =>
		request<QuizGraded>(`/api/me/quiz/${quiz_id}/answer`, { method: "POST", body: { question_id, option_id, response_ms } }),
	question: (id: string) => request<QuestionDetail>(`/api/me/questions/${encodeURIComponent(id)}`),
	fileUrl: (id: string, name: string) => `${BASE_URL}/api/me/questions/${encodeURIComponent(id)}/files/${encodeURIComponent(name)}`,
	submit: async (id: string, file: File): Promise<{ attempt_id: number }> => {
		const form = new FormData();
		form.append("file", file);
		const res = await fetch(`${BASE_URL}/api/me/questions/${encodeURIComponent(id)}/submit`, { method: "POST", credentials: "include", body: form });
		const data = (await res.json().catch(() => null)) as { detail?: string; attempt_id?: number } | null;
		if (!res.ok) throw new ApiError(res.status, data?.detail ?? `Upload failed (${res.status})`);
		return data as { attempt_id: number };
	},
	code: (id: string, code: string, mode: "run" | "submit", language?: Language) =>
		request<{ attempt_id: number; mode: string }>(`/api/me/questions/${encodeURIComponent(id)}/code`, { method: "POST", body: { code, mode, language } }),
	attempt: (id: number) => request<AttemptView>(`/api/me/attempts/${id}`),
	written: (id: string, text: string) => request<WrittenGrade>(`/api/me/questions/${encodeURIComponent(id)}/written`, { method: "POST", body: { text } }),

	playground: () => request<PlaygroundInfo>("/api/me/playground"),
	playgroundRun: (tool: PlaygroundTool, code: string, stdin: string, dataset: string) =>
		request<{ token: string }>("/api/me/playground/runs", { method: "POST", body: { tool, code, stdin, dataset } }),
	playgroundPoll: (token: string) => request<PlaygroundRun>(`/api/me/playground/runs/${encodeURIComponent(token)}`),

	chat: () => request<ChatView>("/api/me/chat"),
	newChat: () => request<{ session_id: number }>("/api/me/chat/new", { method: "POST" }),
	decide: (id: number, accept: boolean) => request<{ status: string }>(`/api/me/proposals/${id}`, { method: "POST", body: { accept } }),
};

// ── Formatting ───────────────────────────────────────────────────────────────

export const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

export function hm(minutes: number): string {
	const h = Math.floor(minutes / 60);
	const m = Math.round(minutes % 60);
	if (!h) return `${m}m`;
	return m ? `${h}h ${m}m` : `${h}h`;
}

export function fmtDate(iso: string | null | undefined): string {
	if (!iso) return "—";
	const d = new Date(`${iso.slice(0, 10)}T00:00:00`);
	return d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

export function fmtDay(iso: string): string {
	const d = new Date(`${iso.slice(0, 10)}T00:00:00`);
	return d.toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" });
}
