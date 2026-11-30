import type { ForkIllustration } from "@/lib/fork-illustrations";
import type { MasteryView, TopicMastery } from "@/lib/learn";
import { isRequired, type Catalogue, type Skill } from "./catalogue";
import { exampleFor, type ExampleScore } from "./example";
import { isStudy, type EvidenceSource } from "./sources";

export type EvidenceMode = "account" | "example" | "empty";
export type SkillStatus = "demonstrated" | "assessed" | "studied" | "self-reported" | "target" | "unknown";

export const STATUS_LABEL: Record<SkillStatus, string> = {
	demonstrated: "Demonstrated",
	assessed: "Assessed",
	studied: "Previously studied",
	"self-reported": "Self-reported",
	target: "Planned target",
	unknown: "Unassessed",
};

export type Progress = {
	status: SkillStatus;
	topics?: TopicMastery[];
	example?: ExampleScore;
	sources?: EvidenceSource[];
	targetSemester?: number;
};
export type ProgressBySkill = ReadonlyMap<string, Progress>;

const NO_EVIDENCE: Progress = { status: "unknown" };

export const progressFor = (progress: ProgressBySkill, id: string): Progress => progress.get(id) ?? NO_EVIDENCE;

// Each mapping represents the same assessed capability. Broader skills require more than one topic.
const TOPICS_BY_TRACK: Record<string, Record<string, string[]>> = {
	sde: {
		algorithm_efficiency: ["dsa.complexity"],
		sorting_and_searching: ["dsa.sorting_searching"],
		stacks_queues_lists: ["dsa.arrays_linked_lists"],
		trees_and_traversals: ["dsa.trees_bst"],
		heaps_priority_queues: ["dsa.heaps_priority_queues"],
		hashing_dictionaries: ["dsa.hashing"],
		graph_traversal: ["dsa.graphs"],
		dynamic_programming: ["dsa.dynamic_programming"],
		debugging_and_testing: ["programming.testing_debugging", "version_control_tooling.debugging_profiling"],
		version_control: ["version_control_tooling.git_basics", "version_control_tooling.branching_merging"],
		shell_and_dev_tooling: ["version_control_tooling.shell", "version_control_tooling.build_test_tools"],
		design_patterns_and_practices: ["ood.design_patterns", "ood.solid_principles"],
		cpu_scheduling: ["operating_systems.scheduling"],
		virtual_memory_and_paging: ["operating_systems.memory_management"],
		filesystems: ["operating_systems.file_systems"],
		virtualization_and_containers: ["operating_systems.virtualisation_containers"],
		networking_fundamentals: ["networks.layered_model", "networks.ip_addressing_routing", "networks.transport_tcp_udp", "networks.application_http_dns"],
		sockets_and_network_io: ["networks.sockets"],
		databases_and_sql: ["databases_sql.relational_model", "databases_sql.sql_queries", "databases_sql.normalisation"],
	},
	aiml: {
		sql_databases: ["databases_sql.relational_model", "databases_sql.sql_queries"],
	},
};

function hasAssessment(topic: TopicMastery) {
	return topic.evidence.some(({ source }) => source === "score");
}

function statusFor(topics: TopicMastery[], expected: number, sources: EvidenceSource[]): SkillStatus {
	if (expected > 0 && topics.length === expected && topics.every((topic) => topic.demonstrated && hasAssessment(topic))) return "demonstrated";
	if (topics.some(hasAssessment)) return "assessed";
	if (sources.some(isStudy) || topics.some((topic) => topic.modules_finished > 0 || topic.items > 0 || topic.evidence.some(({ source }) => source === "grade"))) return "studied";
	return sources.length ? "self-reported" : "unknown";
}

export const topicIdsFor = (track: string, skill: string): readonly string[] => TOPICS_BY_TRACK[track]?.[skill] ?? [];

function exampleProgress(catalogue: Catalogue, track: string, semester?: number): ProgressBySkill {
	const example = exampleFor(track);
	if (!example) return new Map();
	const selected = semester ?? example.current;
	const stages = example.stages.filter((stage) => stage.semester <= selected);
	const demonstrated = new Set(stages.flatMap((stage) => stage.demonstrated ?? []));
	const targets = new Map(stages.flatMap((stage) => (stage.skills ?? []).map((id) => [id, stage.semester] as const)));
	const scores = selected < example.current ? example.pastScores[selected] : example.scores;
	const progress = new Map<string, Progress>();
	for (const { id } of catalogue.skills) {
		const score = scores?.[id];
		const targetSemester = targets.get(id);
		if (targetSemester !== undefined) progress.set(id, { status: "target", targetSemester });
		else if (demonstrated.has(id)) progress.set(id, { status: "demonstrated", example: score });
		else if (score) progress.set(id, { status: "assessed", example: score });
	}
	return progress;
}

export function buildProgress(
	catalogue: Catalogue, track: string, mode: EvidenceMode, account?: MasteryView,
	startingSources?: ReadonlyMap<string, EvidenceSource[]>, semester?: number,
): ProgressBySkill {
	if (mode === "example") return exampleProgress(catalogue, track, semester);
	const progress = new Map<string, Progress>();
	if (mode !== "account") return progress;
	const topics = new Map(account?.skills.flatMap((skill) => skill.topics.map((topic) => [topic.topic_id, topic] as const)));
	for (const skill of catalogue.skills) {
		const expected = topicIdsFor(track, skill.id);
		const sources = startingSources?.get(skill.id) ?? [];
		const prior = semester === undefined ? sources : sources.filter((source) => source.semester !== undefined && source.semester <= semester);
		const matches = semester === undefined ? expected.flatMap((id) => topics.get(id) ?? []) : [];
		if (matches.length || prior.length) progress.set(skill.id, { status: statusFor(matches, expected.length, prior), topics: matches, sources: prior });
	}
	return progress;
}

export function canExplore(catalogue: Catalogue, progress: ProgressBySkill, id: string) {
	const required = (catalogue.incoming.get(id) ?? []).filter(isRequired);
	return required.length > 0 && required.every((edge) => progressFor(progress, edge.fromId).status === "demonstrated");
}

type Achievement = {
	id: string;
	title: string;
	archetype: string;
	art: ForkIllustration;
	criterion: string;
	target: number;
	count: (skills: Skill[]) => number;
};

const countDomain = (domain: string) => (skills: Skill[]) => skills.filter((skill) => skill.domain === domain).length;
const countIds = (...ids: string[]) => (skills: Skill[]) => skills.filter((skill) => ids.includes(skill.id)).length;
const countFromDomains = (...domains: string[]) => (skills: Skill[]) =>
	domains.filter((domain) => skills.some((skill) => skill.domain === domain)).length;

const FIRST: Achievement = {
	id: "first", title: "First steps", archetype: "Explorer", art: "first", criterion: "Demonstrate your first skill.", target: 1, count: (skills) => skills.length,
};
const GENERAL: Achievement[] = [
	{ id: "depth", title: "Deep dive", archetype: "Explorer", art: "inquiry", criterion: "Demonstrate a level 3 or 4 skill.", target: 1, count: (skills) => skills.filter((skill) => skill.level >= 3).length },
	{ id: "breadth", title: "Connected knowledge", archetype: "Sage", art: "branch", criterion: "Demonstrate skills in four distinct domains.", target: 4, count: (skills) => new Set(skills.map((skill) => skill.domain)).size },
];

const ACHIEVEMENTS: Record<string, Achievement[]> = {
	sde: [
		{ id: "toolkit", title: "Builder’s toolkit", archetype: "Creator", art: "prototype", criterion: "Demonstrate Git, shell tooling, and debugging and testing.", target: 3, count: countIds("version_control", "shell_and_dev_tooling", "debugging_and_testing") },
		{ id: "algorithms", title: "Algorithmic mind", archetype: "Sage", art: "computation", criterion: "Demonstrate five data structures and algorithms skills.", target: 5, count: countDomain("Data structures and algorithms") },
		{ id: "programming", title: "Programming foundations", archetype: "Creator", art: "mastery", criterion: "Demonstrate five programming skills.", target: 5, count: countDomain("Programming") },
		{ id: "systems", title: "Systems thinker", archetype: "Strategist", art: "materials", criterion: "Demonstrate three operating systems skills.", target: 3, count: countDomain("Operating systems") },
		{ id: "stack", title: "Across the stack", archetype: "Creator", art: "transfer", criterion: "Demonstrate one web development skill and one systems or database skill.", target: 2, count: countFromDomains("Web development", "Systems and databases") },
	],
	aiml: [
		{ id: "math", title: "Quantitative foundations", archetype: "Sage", art: "computation", criterion: "Demonstrate three maths and statistics skills.", target: 3, count: countDomain("Math & statistics") },
		{ id: "data", title: "Data toolkit", archetype: "Creator", art: "prototype", criterion: "Demonstrate three Python and data skills.", target: 3, count: countDomain("Python & data") },
		{ id: "models", title: "Model builder", archetype: "Creator", art: "mastery", criterion: "Demonstrate four classical machine learning skills.", target: 4, count: countDomain("Classical ML") },
		{ id: "deep", title: "Neural workshop", archetype: "Sage", art: "materials", criterion: "Demonstrate three deep learning skills.", target: 3, count: countDomain("Deep learning") },
		{ id: "systems", title: "From data to production", archetype: "Strategist", art: "transfer", criterion: "Demonstrate one skill each in Python and data, classical ML, and MLOps.", target: 3, count: countFromDomains("Python & data", "Classical ML", "MLOps & ML systems") },
	],
};

export function achievementsFor(catalogue: Catalogue, track: string, progress: ProgressBySkill, illustrative = false) {
	const demonstrated = catalogue.skills.filter((skill) => progressFor(progress, skill.id).status === "demonstrated");
	const history = illustrative ? exampleFor(track)?.stages.flatMap((stage) => {
		if (stage.target !== undefined) return [];
		const earlier = exampleProgress(catalogue, track, stage.semester);
		return [{ semester: stage.semester, skills: catalogue.skills.filter((skill) => progressFor(earlier, skill.id).status === "demonstrated") }];
	}) : undefined;
	return [FIRST, ...(ACHIEVEMENTS[track] ?? []), ...GENERAL].map(({ count, ...achievement }) => {
		const current = Math.min(count(demonstrated), achievement.target);
		const semester = history?.find((stage) => count(stage.skills) >= achievement.target)?.semester;
		return { ...achievement, current, earned: current === achievement.target, semester };
	});
}

export type AchievementProgress = ReturnType<typeof achievementsFor>[number];
