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
	bg: "light-dark(#e9eff8, #1e2227)",
	hover: "light-dark(#e0eaf6, #20262e)",
	border: "light-dark(#d5e0f0, #262d38)",
	ink: "light-dark(#294464, #9dbce2)",
	edge: "light-dark(#7898c6, #4e6c97)",
};

/** Unified subtle colour for general calendar events. */
export const EVENT_TINT: SubtleTint = {
	bg: "light-dark(#e7f4f3, #1a2221)",
	hover: "light-dark(#dcf0ee, #1a2726)",
	border: "light-dark(#cde6e4, #1f302f)",
	ink: "light-dark(#245855, #86bbb7)",
	edge: "light-dark(#68a9a4, #31736e)",
};

/** Subtle, low-saturation skill palette (distinct from CLASS_TINT, never bold). */
export const SKILL_TINTS: readonly SubtleTint[] = [
	{ bg: "light-dark(#ecf6f0, #1a201c)", hover: "light-dark(#e2f1e8, #1c2620)", border: "light-dark(#d4e8dc, #212e27)", ink: "light-dark(#2b5040, #98c0ad)", edge: "light-dark(#88b89f, #35634d)" }, // mist sage
	{ bg: "light-dark(#f3eefb, #211e26)", hover: "light-dark(#ebe3f8, #292431)", border: "light-dark(#dfd6f1, #332c3e)", ink: "light-dark(#4b3d69, #bbace0)", edge: "light-dark(#ab98cf, #665486)" }, // mist lavender
	{ bg: "light-dark(#f9eef2, #241d20)", hover: "light-dark(#f4e4ea, #2c2226)", border: "light-dark(#ebd6df, #382a30)", ink: "light-dark(#613a4b, #d4a5b8)", edge: "light-dark(#c996aa, #794c5e)" }, // mist rose
	{ bg: "light-dark(#fbf2ea, #221d18)", hover: "light-dark(#f6e9dc, #2a221a)", border: "light-dark(#ede0d0, #31291f)", ink: "light-dark(#63452b, #cca98d)", edge: "light-dark(#cfa37e, #734c29)" }, // mist apricot
	{ bg: "light-dark(#eff0fc, #1f1f26)", hover: "light-dark(#e5e7f9, #242530)", border: "light-dark(#dadcf2, #2c2d3b)", ink: "light-dark(#3a4170, #a8b3ea)", edge: "light-dark(#959ed6, #545b8e)" }, // mist periwinkle
	{ bg: "light-dark(#f2f6ea, #1c1f18)", hover: "light-dark(#eaf0de, #212419)", border: "light-dark(#dfe8d0, #262c1c)", ink: "light-dark(#455429, #a6b889)", edge: "light-dark(#a4b77b, #4d5d23)" }, // mist olive
	{ bg: "light-dark(#f6eff7, #221e22)", hover: "light-dark(#efe4f1, #2a232b)", border: "light-dark(#e6d7e9, #342b36)", ink: "light-dark(#593d5e, #c7a7cd)", edge: "light-dark(#bc96c4, #704e78)" }, // mist mauve
	{ bg: "light-dark(#ebf6f4, #19201f)", hover: "light-dark(#e0f0ed, #1c2624)", border: "light-dark(#d2e7e3, #202e2c)", ink: "light-dark(#26534d, #8fbeb6)", edge: "light-dark(#80b5ae, #30645e)" }, // mist seafoam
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
