/**
 * Which islands a roadmap needs and which picture each one gets.
 *
 * Every skill is an island, and its topics are the island's stops. A skill with more topics than an
 * island holds continues on another one.
 * Pictures come from a short table of hand-picked matches; any other skill, in any roadmap, is given
 * one automatically, so nothing here has to be touched when the knowledge base grows.
 */
import type { PlanModule, PlanSkill, PlanTopic } from "./plan";
import { MAX_ISLAND_STOPS } from "./placement.ts";
import { TERRAINS, type Family, type Terrain } from "./terrain.ts";

/**
 * Hand-picked pictures, by skill id. A match is a picture drawn for that subject, or the nearest in
 * spirit. Within any one of today's goals no two skills share a picture.
 */
export const PAIRING: Record<string, string> = {
	// Software goals
	programming: "software-foundations",
	dsa: "algorithms",
	discrete_maths: "engineering-principles",
	ood: "product-prototype-studio",
	databases_sql: "software-query-delta",
	operating_systems: "software-systems",
	networks: "product-signals-bay",
	version_control_tooling: "software-version-grove",
	web_backend: "software-launch",
	system_design: "engineering-summit",
	aptitude: "product-foundations",
	interview_communication: "discovery",
	backend_delivery: "product-summit",
	service_resilience: "engineering-testing",
	backend_caching: "research-evidence",
	event_processing: "product-priority-cape",
	api_operations: "software-chart-ridge",
	// Chemical core
	process_balances: "engineering-principles",
	process_thermo: "island-equilibrium-crater",
	fluid_heat: "island-stewardship-cove",
	separations: "island-extraction-highlands",
	reactor_engineering: "island-kinetics-basin",
	process_control: "product-signals-bay",
	plant_operations: "engineering-testing",
	heat_transfer: "island-thermal-springs",
	energy_utilization: "software-launch",
	mechanical_operations: "engineering-workshop",
	mass_transfer_operations: "software-systems",
	equipment_design: "product-prototype-studio",
	process_design: "engineering-summit",
	industrial_environment: "research-methods",
	process_instrumentation: "island-uncertainty-basin",
	chemical_technology: "product-lab",
};

/**
 * Which sets of pictures suit a goal, best first. An automatic choice looks there before anywhere
 * else, so a chemical skill lands on an engineering island. A new goal needs one line here; without
 * one, every picture is as good as another.
 */
const GOAL_FAMILIES: [prefix: string, families: Family[]][] = [
	["sde", ["software", "product"]],
	["chemical", ["engineering", "research"]],
];

export function familiesFor(goalId: string): Family[] {
	return GOAL_FAMILIES.find(([prefix]) => goalId.startsWith(prefix))?.[1] ?? [];
}

/** One island's share of a skill: all of it, or one part of a skill with too many topics for a single island. */
export type Part = {
	skill: PlanSkill;
	/** 1 for a whole skill or its first part */
	part: number;
	parts: number;
	/** The topics on this island, in study order, each with its modules in study order */
	topics: { topic: PlanTopic; modules: PlanModule[] }[];
	/** Every module of those topics */
	modules: PlanModule[];
};

const firstOrder = (modules: PlanModule[]) => Math.min(...modules.map((module) => module.order));

/**
 * A skill's topics in study order, cut into islands that each hold at most `capacity` of them. An
 * island's stops are its topics; a topic is never cut. A skill that needs several islands is shared
 * out evenly, so 30 topics become 15 and 15, not 28 and 2.
 */
export function splitSkill(skill: PlanSkill, capacity = MAX_ISLAND_STOPS): Part[] {
	const topics = skill.topics
		.map((topic) => ({ topic, modules: [...topic.modules].sort((a, b) => a.order - b.order) }))
		.filter((item) => item.modules.length > 0)
		.sort((a, b) => firstOrder(a.modules) - firstOrder(b.modules));

	const parts = Math.max(1, Math.ceil(topics.length / capacity));
	const share = Math.ceil(topics.length / parts);
	return Array.from({ length: parts }, (_, index) => {
		const group = topics.slice(index * share, (index + 1) * share);
		return { skill, part: index + 1, parts, topics: group, modules: group.flatMap((item) => item.modules) };
	});
}

/** A small, repeatable number from a string, so an automatic choice is the same on every visit. */
function hash(text: string): number {
	let h = 2166136261;
	for (let i = 0; i < text.length; i++) {
		h ^= text.charCodeAt(i);
		h = Math.imul(h, 16777619);
	}
	return h >>> 0;
}

const LARGE = 1000; // pictures wider than this are the template's later, sharper ones

/**
 * A picture for each island, given the islands in route order.
 *
 *  1. A picture the plan names for a skill.
 *  2. The pairing table.
 *     In both, if two islands want the same picture, the one earlier on the route keeps it.
 *  3. An automatic choice for every island still without one: an unused picture, from the goal's own
 *     sets first, large ones first. Islands with the most modules choose first. Once all the pictures are
 *     used they repeat, each as far along the route from its other uses as it can be.
 */
export function choosePictures(parts: Part[], goalId: string): Terrain[] {
	const chosen: (Terrain | undefined)[] = parts.map(() => undefined);
	const usedAt = new Map<string, number[]>();
	const take = (index: number, asset: string) => {
		chosen[index] = TERRAINS[asset];
		usedAt.set(asset, [...(usedAt.get(asset) ?? []), index]);
	};

	for (const wanted of [(part: Part) => part.skill.art, (part: Part) => PAIRING[part.skill.skill_id]]) {
		parts.forEach((part, index) => {
			if (chosen[index] || part.part > 1) return; // only a skill's first island gets its named picture
			const asset = wanted(part);
			if (asset && TERRAINS[asset] && !usedAt.has(asset)) take(index, asset);
		});
	}

	const families = familiesFor(goalId);
	const tier = (terrain: Terrain) => {
		const at = families.indexOf(terrain.family);
		return at === -1 ? families.length : at;
	};
	const waiting = parts.map((_, index) => index).filter((index) => !chosen[index]);
	waiting.sort((a, b) => parts[b].modules.length - parts[a].modules.length || a - b);
	for (const index of waiting) {
		const id = parts[index].skill.skill_id;
		// How far, in islands, to the nearest island already using this picture
		const clear = (asset: string) => Math.min(...(usedAt.get(asset) ?? []).map((other) => Math.abs(other - index)), Infinity);
		const best = Object.values(TERRAINS).reduce((a, b) => {
			const order =
				clear(b.asset) - clear(a.asset) || // unused first (infinitely clear), else the furthest reuse
				tier(a) - tier(b) ||
				Number(b.width > LARGE) - Number(a.width > LARGE) ||
				hash(`${id}:${a.asset}`) - hash(`${id}:${b.asset}`);
			return order > 0 ? b : a;
		});
		take(index, best.asset);
	}
	return chosen as Terrain[];
}
