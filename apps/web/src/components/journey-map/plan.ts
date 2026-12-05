/**
 * The roadmap as <JourneyMap> takes it (goal → variant → skills → topics → modules: the shape /api/me/plan/map
 * returns and the sample file holds), the check that a file has that shape, and how its times and days read.
 * Moved here from the old map (pages/recommended-plan), deleted in Phase 3 of docs/fork-redesign.
 */
import type { Resource } from "@/lib/resources";


export type Importance = "MUST" | "SHOULD" | "COULD";
export type ModuleStatus = "done" | "current" | "upcoming";

export type PlanModule = {
	module_id: string;
	title: string;
	/** Position on the study route, 1..N across the whole plan */
	order: number;
	status: ModuleStatus;
	level: number;
	minutes: number;
	first_day: string;
	last_day: string;
	/** Other topics this module also counts toward. It is drawn once, in its own topic. */
	also_topics?: string[];
	/**
	 * A student's live roadmap also has tests on the route, and "known" modules: done, never scheduled, because
	 * their answers already show them (Mastery), and "course" modules: a college course teaches them before the goal's
	 * date, so they are studied there, not as goal work (docs/roadmap/semester-and-roadmap.md). A semester island has
	 * self-study and practice stops.
	 */
	kind?: "module" | "test" | "study" | "practice" | "known" | "course";
	/** Course stops: the course that teaches it */
	course?: string;
	/** Known stops a passed course's grade vouches for, with no questions to check them: the grade ("CH2-03 grade B") */
	grade?: string;
	/** Semester islands: rows for the detail panel in place of level and skill, and a line on why */
	facts?: [string, string][];
	note?: string | null;
	/** Practice stops: the knowledge-base topic to practise, and whether the bank has a quiz for it */
	topic_ref?: string;
	can_practise?: boolean;
	/** Where to learn it, the student's formats first (api/resources.py); live roadmaps only */
	resources?: Resource[];
};

export type PlanTopic = {
	topic_id: string;
	name: string;
	level: number;
	modules: PlanModule[];
};

export type PlanSkill = {
	skill_id: string;
	name: string;
	importance: Importance;
	required_level: number;
	topics: PlanTopic[];
	/** The island map only: the picture for this skill's island, by its file name. Without it one is chosen. */
	art?: string;
};

export type PlanVariant = {
	variant_id: string;
	name: string;
	description: string;
	skills: PlanSkill[];
};

export type PlanGoal = {
	goal_id: string;
	name: string;
	description: string;
	variant: PlanVariant;
};

export type Plan = {
	version: number;
	student_id: string;
	hard_date: string | null;
	goal: PlanGoal;
	/** Live roadmaps only: the student's today, the planned finish, and a key that changes with any progress */
	today?: string;
	finish_date?: string | null;
	fingerprint?: string;
	/** Live goal maps: the topic the student chose to study first, while some of it is still to do */
	focus?: { topic_id: string; name: string } | null;
	/** Live maps: which island this is, its chip label, and (on the goal island) the semester islands */
	kind?: "goal" | "semester";
	island_id?: string;
	label?: string;
	current?: boolean;
	exams?: { what: string; from: string; to: string }[];
	islands?: Plan[];
};

const IMPORTANCE = new Set<string>(["MUST", "SHOULD", "COULD"]);
const STATUS = new Set<string>(["done", "current", "upcoming"]);

/**
 * Checks the parts of the file the map depends on, so a bad file gives a readable message
 * instead of a broken drawing. It is a shape check, not a full schema.
 */
export function parsePlan(raw: unknown): Plan {
	const fail = (what: string): never => {
		throw new Error(`The plan file is not in the expected shape: ${what}`);
	};
	const plan = raw as Plan;
	const variant = plan?.goal?.variant;
	if (!plan?.goal?.name) fail("goal.name is missing");
	if (!variant?.name) fail("goal.variant.name is missing");
	if (!Array.isArray(variant.skills) || variant.skills.length === 0) fail("goal.variant.skills is empty");

	const orders = new Set<number>();
	for (const skill of variant.skills) {
		if (!skill.skill_id || !skill.name) fail("a skill has no skill_id or name");
		if (!IMPORTANCE.has(skill.importance)) fail(`skill ${skill.skill_id} has importance "${skill.importance}"`);
		if (!Array.isArray(skill.topics) || skill.topics.length === 0) fail(`skill ${skill.skill_id} has no topics`);
		for (const topic of skill.topics) {
			if (!topic.topic_id || !topic.name) fail(`a topic of ${skill.skill_id} has no topic_id or name`);
			if (!Array.isArray(topic.modules) || topic.modules.length === 0) fail(`topic ${topic.topic_id} has no modules`);
			for (const module of topic.modules) {
				if (!module.module_id || !module.title) fail(`a module of ${topic.topic_id} has no module_id or title`);
				if (!STATUS.has(module.status)) fail(`module ${module.module_id} has status "${module.status}"`);
				if (!Number.isFinite(module.order)) fail(`module ${module.module_id} has no order`);
				if (!(module.minutes > 0)) fail(`module ${module.module_id} has no minutes`);
				if (orders.has(module.order)) fail(`order ${module.order} is used twice`);
				orders.add(module.order);
			}
		}
	}
	return plan;
}

const STATUS_LABEL: Record<ModuleStatus, string> = { done: "Done", current: "You are here", upcoming: "Upcoming" };

/** A stop's status in words. Semester stops (practice, self-study) say it their own way. */
export function statusLabel(kind: string | undefined, status: ModuleStatus): string {
	if (kind === "known") return "Proved";
	if (kind === "course") return status === "done" ? "Done" : "In your course";
	if (kind === "practice") return status === "done" ? "Ready" : status === "current" ? "Suggested first" : "Suggested";
	if (kind === "study") return status === "done" ? "All done" : "Self-study";
	return STATUS_LABEL[status];
}

export function formatMinutes(minutes: number) {
	if (minutes < 60) return `${minutes} min`;
	const hours = Math.floor(minutes / 60);
	return minutes % 60 === 0 ? `${hours} h` : `${hours} h ${minutes % 60} min`;
}

export const formatHours = (minutes: number) => `${Math.round(minutes / 60)} h`;

// Dates in the file are plain days (2025-08-15); read them as local days, not UTC midnights
const day = (iso: string) => new Date(`${iso}T00:00:00`);

export function formatDay(iso: string) {
	return day(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

/** "15 Aug 2025", "15 – 16 Aug 2025" or "30 Sep – 1 Oct 2025" */
export function formatDays(first: string, last: string) {
	if (first === last) return formatDay(first);
	const a = day(first);
	const b = day(last);
	const sameMonth = a.getMonth() === b.getMonth() && a.getFullYear() === b.getFullYear();
	const start = sameMonth ? String(a.getDate()) : a.toLocaleDateString("en-GB", { day: "numeric", month: "short", ...(a.getFullYear() === b.getFullYear() ? {} : { year: "numeric" }) });
	return `${start} – ${formatDay(last)}`;
}
