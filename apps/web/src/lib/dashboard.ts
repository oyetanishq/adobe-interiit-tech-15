import { activeMinutes, clearClock, questionsShown, splitResponseMs } from "@/lib/active-time";
import { request } from "@/lib/api";
import type { Resource } from "@/lib/resources";
import type { PlanSummary, StoredPreview } from "@/lib/learn";

/** One of today's activities (dashboard-model.js dayTasks), with its state */
export type ActivityStatus = "done" | "verified" | "partial" | "skipped" | "moved" | "upcoming" | "next";
export interface Activity {
	id: string;
	title: string;
	minutes: number;
	kind: "semester" | "goal" | "one_shot" | "extra";
	category: string;
	class: string | null;
	topic_id: string | null;
	/** Where the work happens; empty for course self-study, which is marked done here */
	route: string;
	/** A learning module completed by passing a short check, not by ticking it */
	check: boolean;
	status: ActivityStatus;
	/** A learning module's resources, the student's formats first (api/resources.py); nothing is left out */
	resources?: Resource[];
}

export interface Recommendation {
	title: string;
	minutes: number;
	task?: string;
	review_topic?: string;
	why: string[];
	/** The two strongest pieces of evidence behind it, each with its source and where to see or correct it */
	evidence?: { text: string; source: string; href: string }[];
	timing: string;
	description: string;
	route?: string;
	/** The one next-action score (strategy B9): U in [0, 1] and its band */
	utility?: number;
	band?: "HIGH" | "MEDIUM" | "LOW";
	/** The two factors that added most to U */
	factors?: { factor: "m" | "g" | "d" | "c"; value: number; contribution: number; text: string }[];
	/** MEDIUM: the runner-up, to compare */
	alternative?: { title: string; minutes: number; task?: string; review_topic?: string; route?: string; timing: string; utility: number; why: string };
	/** LOW: a short check instead of a guess */
	diagnostic?: { title: string; route: string; text: string };
}

/** A topic where two measured methods did not help (strategy B12), and the next step: content, peers, then a mentor */
export interface Escalation {
	topic_id: string;
	name: string;
	step: number;
	kind: "resource" | "circle" | "mentor";
	text: string;
	href: string;
	evidence: string;
}

export type DayState = "learned" | "grace" | "repair" | "today" | "future" | "empty";
export interface Protection {
	period: string;
	used: string | null;
	eligible: string | null;
}
export interface Streak {
	learning: number;
	reflection: number;
	days: { key: string; state: DayState; reflected: boolean }[];
	grace: Protection;
	repair: Protection;
	learned_today: boolean;
}

export interface CheckedAnswer {
	question_id: string;
	prompt: string;
	options: { id: string; text: string }[];
	chosen: string;
	answer: string;
	correct: boolean;
	why: string;
	/** false: saved as practice (the question was met before), not as evidence */
	counted?: boolean;
}
export interface WeeklyTopic {
	id: string;
	name: string;
	route: string;
	/** A mastered topic whose re-check is due (7, 14 or 28 days after the last one): one question */
	recheck?: boolean;
	result: { correct: number; total: number; answers: CheckedAnswer[]; at: string } | null;
	previous: { correct: number; total: number } | null;
}
export interface Assessment {
	monday: string;
	track: string;
	topics: WeeklyTopic[];
	open: string | null;
	done: number;
	/** The week's check opens on Saturday (the demo clock's date) */
	opens: string;
	unlocked: boolean;
}

/** A topic with modules finished this week, and its weekly check score if taken */
export interface LearnedTopic {
	id: string;
	name: string;
	modules: string[];
	minutes: number;
	check: { correct: number; total: number } | null;
}

/** One scored quiz, test, check or practical on a topic */
export interface TopicScore {
	at: string;
	kind: string;
	score: number;
}

export type Reason = "time" | "difficulty" | "planning" | "energy" | "external" | "other";
export type Friction = "time" | "difficulty" | "resource" | "planning" | "initiation" | "goal";
export interface CheckInRecord {
	mood: number | null;
	note: string;
	reasons: Record<string, Reason>;
}

export interface Pattern {
	kind: Friction;
	signature: string;
	text: string;
	task?: string;
	weekly?: boolean;
}

export interface FitTask {
	id: string;
	title: string;
	minutes: number;
	date: string;
	category: string;
}
export interface Adjustment {
	id: string;
	kind: "move" | Friction;
	summary: string;
	at: string;
	approach?: string;
	entry_id?: string;
	task?: FitTask;
	signature?: string;
	changes?: { title: string; change: string; reason: string }[];
}

export interface Rating {
	title: string;
	rating: "helpful" | "improve";
	reason: string;
	note: string;
	at: string;
}

export interface DashboardView {
	today: string;
	tomorrow: string;
	/** The engine's clock: the student's (demo) today at the real time of day */
	now: string;
	goal: string;
	version: number;
	summary: PlanSummary;
	activities: Activity[];
	tomorrow_tasks: Activity[];
	/** The onboarding picks resources are ranked by, and the resource formats they ask for */
	resource_prefs?: { learning_formats: string[]; formats: string[] };
	recommendation: Recommendation | null;
	escalations?: Escalation[];
	streak: Streak;
	assessment: Assessment;
	learned_topics: LearnedTopic[];
	record: CheckInRecord | null;
	pattern: Pattern | null;
	dismissal: string;
	adjustment: Adjustment | null;
	adjustments: Adjustment[];
	ratings: Record<string, Rating>;
	celebrated: number[];
	missed_count: number;
	/** The exam pause when it changes today (Profile setting): no tasks before, during and just after exams, then a lighter ramp */
	pause: { kind: "exam_prep" | "exam" | "exam_rest" | "ramp"; share: number; until: string } | null;
	/** The skill check: "none" until it is taken (skipped at onboarding, it stays on offer on Home) */
	skill_check: { status: "none" | "in_progress" | "done"; asked: number; attempt?: number; at?: string; hidden: boolean };
}

export interface RescheduleOption extends StoredPreview {
	id: "shift" | "compress";
	offered: boolean;
	why_not: string | null;
	finish_date: string | null;
	keeps_previous_finish_date: boolean;
	shortened: number;
	dropped: number;
	load: { date: string; before: number; after: number }[];
	changes: { title: string; change: string; reason: string }[];
}
export interface ReschedulePreview {
	first: string;
	options: RescheduleOption[];
	recommended: "shift" | "compress" | null;
	previous_finish: string | null;
}

export interface WeeklyQuestions {
	topic_id: string;
	questions: { id: string; title: string; statement_md: string; options: { id: string; text: string }[] }[];
}
export interface WorkedExample {
	topic_id: string;
	name: string;
	prompt: string;
	answer: string;
	why: string;
}
export interface ModuleCheck {
	module_id: string;
	title: string;
	topic: string;
	/** Correct answers needed to pass */
	pass: number;
	questions: WeeklyQuestions["questions"];
}
export interface CheckResult {
	passed: boolean;
	correct: number;
	total: number;
	pass: number;
	answers: CheckedAnswer[];
}

const base = "/api/me/dashboard";
const post = <T>(path: string, body?: unknown) => request<T>(`${base}${path}`, { method: "POST", body });

export const dashboardApi = {
	get: () => request<DashboardView>(base),
	/** "done" sends the activity's measured active minutes (lib/active-time.ts), then starts its clock afresh */
	outcome: (entry_id: string, outcome: "done" | "partial" | "skipped" | "upcoming") =>
		post<{ status: string }>("/outcome", { entry_id, outcome, spent_minutes: outcome === "done" ? activeMinutes(entry_id) : undefined }).then((r) => {
			if (outcome === "done") clearClock(entry_id);
			return r;
		}),
	rate: (body: { entry_id: string; title: string; rating: "helpful" | "improve"; reason: string; note: string }) => post<{ status: string }>("/rate", body),
	checkIn: (body: { mood: number | null; note: string; reasons: Record<string, Reason> }) => post<{ status: string; completed_elsewhere: number }>("/checkin", body),
	streak: (kind: "grace" | "repair") => post<{ status: string }>("/streak", { kind }),
	celebrated: (count: number) => post<{ status: string }>("/celebrated", { count }),
	weeklyQuestions: (topic: string) =>
		request<WeeklyQuestions>(`${base}/weekly/${encodeURIComponent(topic)}`).then((q) => {
			questionsShown(`weekly:${topic}`);
			return q;
		}),
	/** Each answer carries response_ms: the time since the questions were shown, split across them */
	weeklyAnswer: (topic: string, answers: { question_id: string; option_id: string }[]) => {
		const response_ms = splitResponseMs(`weekly:${topic}`, answers.length);
		return post<{ correct: number; total: number; answers: CheckedAnswer[] }>(`/weekly/${encodeURIComponent(topic)}`, { answers: answers.map((a) => ({ ...a, response_ms })) });
	},
	/** "Not now" on the skill check card: hides it on Home; Mastery still links to the check */
	hideSkillCheck: () => post<{ status: string }>("/skill-check/hide", {}),
	example: (topic: string) => request<WorkedExample>(`${base}/example/${encodeURIComponent(topic)}`),
	topicHistory: (topic: string) => request<TopicScore[]>(`${base}/topic/${encodeURIComponent(topic)}/history`),
	/** Both options, each stored as a preview; nothing changes until one is confirmed with its proposal id */
	reschedulePreview: () => post<ReschedulePreview>("/reschedule/preview"),
	reschedule: (proposal_id: number) => post<Adjustment>("/reschedule", { proposal_id }),
	fitPreview: (cause: Friction, entry_id?: string) => post<{ kind: Friction; approach: string; task: FitTask; summary: string }>("/fit/preview", { cause, entry_id }),
	fit: (cause: Friction, entry_id: string | undefined, signature: string) => post<Adjustment>("/fit", { cause, entry_id, signature }),
	undo: (id: string) => post<{ status: string }>(`/adjustments/${encodeURIComponent(id)}/undo`),
	dismiss: (signature: string) => post<{ status: string }>("/dismiss", { signature }),
	/** The short check that completes a learning module (routes/plan.py) */
	check: (module_id: string) =>
		request<ModuleCheck>(`/api/me/plan/check/${encodeURIComponent(module_id)}`).then((c) => {
			questionsShown(`check:${module_id}`);
			return c;
		}),
	/** Passing finishes the module: it sends the activity's active minutes (check included), then clears them */
	/** `response_ms` per answer when the page timed each question (one at a time); else the time is split evenly */
	checkAnswer: (module_id: string, answers: { question_id: string; option_id: string; response_ms?: number }[]) => {
		const even = splitResponseMs(`check:${module_id}`, answers.length);
		const body = { answers: answers.map((a) => ({ ...a, response_ms: a.response_ms ?? even })), spent_minutes: activeMinutes(module_id) };
		return request<CheckResult>(`/api/me/plan/check/${encodeURIComponent(module_id)}`, { method: "POST", body }).then((r) => {
			if (r.passed) clearClock(module_id);
			return r;
		});
	},
};

// The template's lists (dashboard-model.js)
export const REASONS: [Reason, string][] = [
	["time", "Ran out of time"],
	["difficulty", "Too difficult"],
	["planning", "Took longer"],
	["energy", "Low energy"],
	["external", "Did it elsewhere"],
	["other", "Other"],
];
export const MOODS: [string, "calm-resting" | "calm-reflective" | "calm-attentive" | "calm-encouraging" | "calm-pleased"][] = [
	["Draining", "calm-resting"],
	["Difficult", "calm-reflective"],
	["Okay", "calm-attentive"],
	["Good", "calm-encouraging"],
	["Great", "calm-pleased"],
];
export const FRICTIONS: Record<Friction, [string, string]> = {
	time: ["Time ran short", "Use a less busy time or break a long session into shorter ones."],
	difficulty: ["I got stuck", "Open a worked example before trying the activity again."],
	resource: ["The format didn’t work", "Use a short written walkthrough before opening the original material."],
	planning: ["It took longer than planned", "Allow more time in Calendar."],
	initiation: ["Getting started was hard", "Make the first five minutes a single small action."],
	goal: ["It didn’t fit my goal", "Review the activity against your learning goal before continuing."],
};
export const MILESTONES = [3, 7, 14, 30, 60, 100];
export const STATUSES: Record<ActivityStatus, string> = {
	done: "Completed",
	verified: "Verified mastery",
	partial: "Partly done",
	moved: "Rescheduled",
	skipped: "Skipped",
	next: "Next up",
	upcoming: "Upcoming",
};

// Dates: the template's formatting (calendar-plan.js formatDate), on ISO day keys
const at = (key: string) => new Date(`${key}T12:00:00`);
export const formatDate = (key: string, options: Intl.DateTimeFormatOptions = { weekday: "short", day: "numeric", month: "short" }) => at(key).toLocaleDateString("en-GB", options);
export const weekdayName = (key: string) => at(key).toLocaleDateString("en-GB", { weekday: "long" });
export const duration = (minutes: number) => (minutes >= 60 ? `${Math.floor(minutes / 60)}h${minutes % 60 ? ` ${minutes % 60}m` : ""}` : `${minutes} min`);
export const addDays = (key: string, n: number) => {
	const d = at(key);
	d.setDate(d.getDate() + n);
	return d.toISOString().slice(0, 10);
};
export function dayLabel(key: string, today: string) {
	if (key === today) return "Today";
	if (key === addDays(today, 1)) return "Tomorrow";
	return formatDate(key);
}
