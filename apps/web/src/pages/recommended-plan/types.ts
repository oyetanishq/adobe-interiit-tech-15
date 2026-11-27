/** The recommended plan as it arrives: goal -> variant -> skills -> topics -> modules. */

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
	/** A student's live roadmap also has tests on the route; a semester island has self-study and practice stops */
	kind?: "module" | "test" | "study" | "practice";
	/** Semester islands: rows for the detail panel in place of level and skill, and a line on why */
	facts?: [string, string][];
	note?: string | null;
	/** Practice stops: the knowledge-base topic to practise, and whether the bank has a quiz for it */
	topic_ref?: string;
	can_practise?: boolean;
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
	/** Live maps: which island this is, its chip label, and (on the goal island) the semester islands */
	kind?: "goal" | "semester";
	island_id?: string;
	label?: string;
	current?: boolean;
	exams?: { what: string; from: string; to: string }[];
	islands?: Plan[];
};

/** The five zoom levels, outermost first. */
export const LEVELS = ["goal", "variant", "skills", "topics", "modules"] as const;
export type Level = (typeof LEVELS)[number];

export const LEVEL_LABEL: Record<Level, string> = {
	goal: "Goal",
	variant: "Variant",
	skills: "Skills",
	topics: "Topics",
	modules: "Modules",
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
