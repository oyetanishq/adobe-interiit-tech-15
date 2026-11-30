import type { CSSProperties } from "react";

export interface SubtleTint {
	bg: string;
	hover: string;
	border: string;
	ink: string;
	edge: string;
}

/** Unified subtle colour for all classes and course blocks. */
export const CLASS_TINT: SubtleTint = {
	bg: "#e9eff8",
	hover: "#e0eaf6",
	border: "#d5e0f0",
	ink: "#294464",
	edge: "#7898c6",
};

/** Unified subtle colour for general calendar events. */
export const EVENT_TINT: SubtleTint = {
	bg: "#e7f4f3",
	hover: "#dcf0ee",
	border: "#cde6e4",
	ink: "#245855",
	edge: "#68a9a4",
};

/** Subtle, low-saturation skill palette (distinct from CLASS_TINT, never bold). */
export const SKILL_TINTS: readonly SubtleTint[] = [
	{ bg: "#ecf6f0", hover: "#e2f1e8", border: "#d4e8dc", ink: "#2b5040", edge: "#88b89f" }, // mist sage
	{ bg: "#f3eefb", hover: "#ebe3f8", border: "#dfd6f1", ink: "#4b3d69", edge: "#ab98cf" }, // mist lavender
	{ bg: "#f9eef2", hover: "#f4e4ea", border: "#ebd6df", ink: "#613a4b", edge: "#c996aa" }, // mist rose
	{ bg: "#fbf2ea", hover: "#f6e9dc", border: "#ede0d0", ink: "#63452b", edge: "#cfa37e" }, // mist apricot
	{ bg: "#eff0fc", hover: "#e5e7f9", border: "#dadcf2", ink: "#3a4170", edge: "#959ed6" }, // mist periwinkle
	{ bg: "#f2f6ea", hover: "#eaf0de", border: "#dfe8d0", ink: "#455429", edge: "#a4b77b" }, // mist olive
	{ bg: "#f6eff7", hover: "#efe4f1", border: "#e6d7e9", ink: "#593d5e", edge: "#bc96c4" }, // mist mauve
	{ bg: "#ebf6f4", hover: "#e0f0ed", border: "#d2e7e3", ink: "#26534d", edge: "#80b5ae" }, // mist seafoam
];

const KEYWORD_SKILLS: [RegExp, string][] = [
	[/\b(dsa|algorithm|algorithms|tree|trees|bst|graph|graphs|bfs|dfs|heap|sorting|hashing|dynamic programming|big[- ]?o|linked list|stack|queue)\b/i, "dsa"],
	[/\b(sql|database|databases|dbms|postgres|normalisation|normalization|relational)\b/i, "databases_sql"],
	[/\b(operating system|os\b|paging|virtual memory|scheduling|filesystem|deadlock|process|thread)\b/i, "operating_systems"],
	[/\b(network|networks|networking|tcp|udp|http|dns|socket|routing|ip\b)\b/i, "networks"],
	[/\b(git|github|branch|merge|shell|bash|debugging|unit test|testing|docker|container)\b/i, "version_control_tooling"],
	[/\b(ood|oop|object[- ]oriented|design pattern|solid\b|uml)\b/i, "ood"],
	[/\b(web|frontend|backend|rest api|fastapi|express|html|css|react)\b/i, "web_backend"],
	[/\b(system design|scalability|load balanc|caching|sharding|microservice)\b/i, "system_design"],
	[/\b(discrete|combinatorics|propositional|recurrence|graph theory|probability)\b/i, "discrete_maths"],
	[/\b(python|c\+\+|cpp|programming|syntax|loop|recursion|variables|functions)\b/i, "programming"],
	[/\b(ml|machine learning|regression|classification|clustering|deep learning|neural|nlp|transformer)\b/i, "ml"],
];

/** Extract the canonical skill group key for a roadmap or dashboard activity. */
export function skillKeyForRoadmap(entry: { id: string; kind: string; topic_id?: string | null; route?: string; category?: string }): string {
	if (entry.kind === "semester") return "__class__";
	if (entry.topic_id) {
		const skill = entry.topic_id.split(".")[0]?.trim();
		if (skill) return `skill:${skill}`;
	}
	if (entry.route) {
		const quizMatch = /\/practice\/quiz\/([^/?#]+)/.exec(entry.route);
		if (quizMatch) {
			const skill = decodeURIComponent(quizMatch[1]).split(".")[0]?.trim();
			if (skill) return `skill:${skill}`;
		}
		const modMatch = /[?&]module=([^&#]+)/.exec(entry.route);
		if (modMatch) {
			const skill = decodeURIComponent(modMatch[1]).split(".")[0]?.trim();
			if (skill) return `skill:${skill}`;
		}
	}
	if (entry.id.includes(".")) {
		const skill = entry.id.split(".")[0]?.trim();
		if (skill) return `skill:${skill}`;
	}
	return `skill:${(entry.category || entry.kind || "learning").toLowerCase()}`;
}

/** Extract the skill group key for a user-created calendar task. */
export function skillKeyForCalendarTask(item: { title: string; notes?: string }): string {
	const text = `${item.title} ${item.notes ?? ""}`;
	for (const [pattern, skill] of KEYWORD_SKILLS) {
		if (pattern.test(text)) return `skill:${skill}`;
	}
	const prefix = /^([a-z0-9 ]{2,20})\s*[:\-–]/i.exec(item.title.trim());
	if (prefix) return `skill:custom:${prefix[1].trim().toLowerCase()}`;
	return "skill:general_task";
}

/** Build a deterministic skill -> SubtleTint map so every subtopic of a skill shares one colour while different skills get distinct colours. */
export function buildSkillTintMap(skillKeys: Iterable<string>): Map<string, SubtleTint> {
	const map = new Map<string, SubtleTint>();
	map.set("__class__", CLASS_TINT);
	map.set("__event__", EVENT_TINT);
	let idx = 0;
	for (const key of skillKeys) {
		if (map.has(key)) continue;
		map.set(key, SKILL_TINTS[idx % SKILL_TINTS.length]);
		idx++;
	}
	return map;
}

export function calendarVars(tint: SubtleTint): CSSProperties {
	return {
		"--item-bg": tint.bg,
		"--item-ink": tint.ink,
		"--item-edge": tint.edge,
	} as CSSProperties;
}

export function dashboardVars(tint: SubtleTint): CSSProperties {
	return {
		"--task-bg": tint.bg,
		"--task-hover": tint.hover,
		"--task-border": tint.border,
		"--task-accent": tint.edge,
	} as CSSProperties;
}
