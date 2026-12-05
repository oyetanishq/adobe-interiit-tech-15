/**
 * Guidance-only goals (docs/guidance-goals/README.md): UPSC, a startup, MS abroad / PhD, MBA / CAT. The buddy guides
 * them but doesn't track them: no roadmap, no mastery for the goal itself. The API is api/routes/guidance.py.
 */
import { request } from "@/lib/api";

export interface GuidanceCatalogueItem {
	goal_id: string;
	name: string;
	family: string;
	description: string;
	hours_per_week: { low: number; high: number; note: string };
	/** skill areas in all, and how many have tracked topics with real evidence */
	areas: number;
	tracked_areas: number;
	can_verify: string[];
	cannot_verify: string[];
	tracked_companions: { variant_id: string; name: string }[];
}

export interface GuidanceResource {
	name: string;
	url: string;
	kind: string;
	provider: string;
	source_id: string;
	note: string;
}

export type TopicState = "mastered" | "refresh" | "provisional" | "learning" | "stuck" | "weak" | "unknown" | string;

export interface GuidanceSkill {
	skill_id: string;
	name: string;
	area: string;
	note: string;
	measured: boolean;
	topics?: { topic_id: string; name: string; state: TopicState }[];
	shown?: number;
	mastered?: number;
	resources: GuidanceResource[];
}

export type CourseStatus = "done" | "chosen" | "open" | "planned" | "closed" | "backlog" | "past" | "minor" | "unverified" | "unknown";

export interface GuidanceCourse {
	course_id: string;
	name: string;
	why: string;
	mapping: string;
	status: CourseStatus;
	detail: string;
	semester: number | null;
	credits?: number;
}

export interface Milestone {
	id: string;
	name: string;
	kind: "exam" | "application" | "deadline" | "season";
	start: string | null;
	end: string | null;
	window: string;
	days_away: number | null;
	past: boolean;
	official_status: "VERIFIED" | "ASSUMED" | "HEURISTIC";
	can_assert: boolean;
	source_id: string;
	as_of: string;
	note: string;
}

export interface ExamBreak {
	kind: "exam";
	reason: string;
	from: string;
	to: string;
}

export interface GuidanceView {
	goal_id: string;
	name: string;
	family: string;
	description: string;
	is_mine: boolean;
	tracked_goal: string | null;
	has_roadmap: boolean;
	hours_per_week: { low: number; high: number; note: string };
	coverage: { areas: number; measured: number; shown: number };
	skills: GuidanceSkill[];
	courses: GuidanceCourse[];
	milestones: Milestone[];
	next_milestone: Milestone | null;
	exam_breaks: ExamBreak[];
	resources: GuidanceResource[];
	can_verify: string[];
	cannot_verify: string[];
	outside_help: string[];
	tracked_companions: { variant_id: string; name: string }[];
	source: { status: string; checked: string | null };
}

/** The onboarding goal step, which builds the first roadmap when there is none: "Add a tracked goal" opens it */
export const ADD_TRACKED_GOAL = "/onboarding?screen=goals";

export const guidanceApi = {
	catalogue: () => request<GuidanceCatalogueItem[]>("/api/me/guidance/catalogue"),
	mine: () => request<GuidanceView>("/api/me/guidance"),
	preview: (goalId: string) => request<GuidanceView>(`/api/me/guidance/goals/${encodeURIComponent(goalId)}`),
	choose: (goalId: string | null) => request<{ goal_id: string | null; name: string | null }>("/api/me/guidance", { method: "PUT", body: { goal_id: goalId } }),
};

export const STATUS_LABEL: Record<Milestone["official_status"], string> = {
	VERIFIED: "Official date",
	ASSUMED: "Expected, not announced",
	HEURISTIC: "Typical timing",
};

export const COURSE_TONE: Record<CourseStatus, "good" | "open" | "muted" | "warn"> = {
	done: "good",
	chosen: "good",
	open: "open",
	planned: "open",
	minor: "open",
	closed: "muted",
	past: "muted",
	backlog: "warn",
	unverified: "warn",
	unknown: "muted",
};

const day = (iso: string) => new Date(`${iso}T00:00:00`).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });

/** The date (or span, "20 Aug 2027 – 29 Aug 2027"), with "in 12 days" or "today" when near */
export function whenLabel(m: Milestone): string {
	if (m.start == null) return m.window;
	const date = m.end && m.end !== m.start ? `${day(m.start)} – ${day(m.end)}` : day(m.start);
	if (m.days_away == null) return date;
	if (m.days_away === 0) return `${date} · today`;
	if (m.days_away > 0 && m.days_away <= 120) return `${date} · in ${m.days_away} days`;
	return date;
}
