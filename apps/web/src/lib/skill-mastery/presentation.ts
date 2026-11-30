import type { ForkIllustration } from "@/lib/fork-illustrations";
import { shortSkillName, type Skill } from "./catalogue";
import { progressFor, STATUS_LABEL, type Progress, type ProgressBySkill, type SkillStatus } from "./progress";

const DOMAIN_ART: Record<string, ForkIllustration> = {
	Programming: "computation",
	"Data structures and algorithms": "second",
	"Software engineering": "prototype",
	"Operating systems": "plan",
	"Parallel computing": "teammate",
	"Computer networks": "branch",
	Security: "inquiry",
	"Real-time systems": "practice",
	"Systems and databases": "materials",
	"Web development": "computation",
	"Math & statistics": "materials",
	"Python & data": "computation",
	"Classical ML": "practice",
	"Probabilistic ML": "inquiry",
	"Deep learning": "branch",
	"Computer vision": "inquiry",
	"NLP & LLMs": "voice",
	"LLM apps & agents": "prototype",
	"Reinforcement learning": "return",
	"Graph ML": "branch",
	"Recommenders & data mining": "inquiry",
	"MLOps & ML systems": "plan",
	"GPU & systems": "materials",
	"Responsible AI & career": "teammate",
};

const SKILL_ART: Record<string, ForkIllustration> = {
	python_builtin_data_types: "second",
	recursion_and_functional_style: "return",
	python_classes_oop: "prototype",
	exceptions_and_files: "first",
	python_automation: "plan",
	regular_expressions: "inquiry",
	scientific_python: "materials",
	basic_algorithms_gcd: "practice",
	parsing_and_little_languages: "branch",
	stacks_queues_lists: "second",
	algorithm_efficiency: "practice",
	number_theory_and_puzzles: "inquiry",
	hashing_dictionaries: "prototype",
	heaps_priority_queues: "materials",
	shortest_paths_and_mst: "plan",
	union_find_and_disk_structures: "transfer",
	tries_and_string_search: "branch",
	trees_and_traversals: "branch",
	balanced_search_trees: "branch",
	graph_traversal: "branch",
	backtracking_recursion: "return",
	sorting_and_searching: "transfer",
	dynamic_programming: "practice",
	databases_and_sql: "materials",
	version_control: "branch",
	debugging_and_testing: "inquiry",
	linear_algebra_core: "materials",
	orthogonality_projections: "transfer",
	eigen_decomposition: "second",
	probability_basics: "practice",
	statistics_inference: "inquiry",
	gradient_descent: "return",
	numpy_scientific_python: "second",
	pandas_data_wrangling: "plan",
	model_evaluation_selection: "inquiry",
};

export const illustrationForSkill = (skill: Skill) => SKILL_ART[skill.id] ?? DOMAIN_ART[skill.domain] ?? "first";
export const illustrationForDomain = (domain: string) => DOMAIN_ART[domain] ?? "first";

const MAP_LABELS: Record<string, string> = {
	python_builtin_data_types: "Python data types",
	python_classes_oop: "Classes & objects",
	recursion_and_functional_style: "Recursion",
	basic_algorithms_gcd: "Basic algorithms",
	stacks_queues_lists: "Stacks & queues",
	trees_and_traversals: "Trees & traversals",
	graph_traversal: "Graph traversal",
	backtracking_recursion: "Backtracking",
	algorithm_efficiency: "Algorithm efficiency",
	linear_algebra_core: "Linear algebra",
};

export const mapLabel = (skill: Skill) => MAP_LABELS[skill.id] ?? shortSkillName(skill);

const EXAMPLE_LABEL = { learning: "Developing", proficient: "Proficient", mastered: "Mastered" };
export const STATUS_TONE: Record<SkillStatus, string> = {
	unknown: "unassessed", "self-reported": "reported", studied: "studied", assessed: "assessed",
	demonstrated: "demonstrated", target: "target",
};

export function skillAppearance(progress: Progress) {
	if (progress.example) {
		const { value, band } = progress.example;
		return { tone: band, label: EXAMPLE_LABEL[band], score: value };
	}
	return { tone: STATUS_TONE[progress.status], label: STATUS_LABEL[progress.status], score: undefined };
}

export function domainCounts(members: Skill[], progress: ProgressBySkill) {
	const statuses = members.map(({ id }) => progressFor(progress, id).status);
	const demonstrated = statuses.filter((status) => status === "demonstrated").length;
	return {
		demonstrated,
		observed: statuses.filter((status) => status !== "unknown" && status !== "target").length,
		assessed: demonstrated + statuses.filter((status) => status === "assessed").length,
		studied: statuses.filter((status) => status === "studied").length,
		targets: statuses.filter((status) => status === "target").length,
		total: members.length,
	};
}
