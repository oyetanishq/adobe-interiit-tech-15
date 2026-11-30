export type Skill = {
	id: string;
	label: string;
	domain: string;
	level: number;
	description: string;
	resources: [unitId: string, primary: 0 | 1, confidence: string][];
};

export type Relationship = {
	fromId: string;
	toId: string;
	kind: "hard" | "soft";
	confidence: "high" | "medium" | "low" | "review";
	rationale: string;
	ordering?: [agree: number, disagree: number];
	reviewNote?: string;
};

export type ResourceUnit = {
	group: string;
	provider: string;
	title: string;
	type: string;
	url?: string;
	whole?: boolean;
	note?: string;
};

export type Dataset = {
	skills: Skill[];
	edges: Relationship[];
	resources: Record<string, ResourceUnit>;
};

type TrackDefinition = {
	id: string;
	label: string;
	defaultSkill: string;
	art: string;
	load: () => Promise<Dataset>;
};

// Register another track here with its own data chunk. These are data exports from the supplied HTML viewers.
export const TRACKS = [
	{
		id: "sde",
		label: "Software engineering",
		defaultSkill: "python_builtin_data_types",
		art: "software-foundations",
		load: async () => (await import("./data/sde")).default,
	},
	{
		id: "aiml",
		label: "AI / Machine learning",
		defaultSkill: "linear_algebra_core",
		art: "software-model-lookout",
		load: async () => (await import("./data/aiml")).default,
	},
] satisfies TrackDefinition[];

export type Track = (typeof TRACKS)[number];

export function indexCatalogue(data: Dataset) {
	if (!data.skills.length) throw new Error("No skills in this catalogue");
	const byId = new Map(data.skills.map((skill) => [skill.id, skill]));
	const byDomain = new Map<string, Skill[]>();
	const incoming = new Map<string, Relationship[]>();
	const outgoing = new Map<string, Relationship[]>();
	for (const skill of data.skills) {
		const list = byDomain.get(skill.domain) ?? [];
		list.push(skill);
		byDomain.set(skill.domain, list);
		incoming.set(skill.id, []);
		outgoing.set(skill.id, []);
	}
	for (const edge of data.edges) {
		incoming.get(edge.toId)?.push(edge);
		outgoing.get(edge.fromId)?.push(edge);
	}
	return { ...data, byId, byDomain, incoming, outgoing, domains: [...byDomain.keys()] };
}

export type Catalogue = ReturnType<typeof indexCatalogue>;

const catalogueCache = new Map<string, Promise<Catalogue>>();

export function loadCatalogue(track: Track) {
	const cached = catalogueCache.get(track.id);
	if (cached) return cached;
	const pending = track.load().then(indexCatalogue).catch((error: unknown) => {
		catalogueCache.delete(track.id);
		throw error;
	});
	catalogueCache.set(track.id, pending);
	return pending;
}

export function isRequired(edge: Relationship) {
	return edge.kind === "hard" && (edge.confidence === "high" || edge.confidence === "medium");
}

export function relationshipLabel(edge: Relationship) {
	if (isRequired(edge)) return "Required";
	if (edge.kind === "hard") return "Proposed requirement";
	return "Recommended";
}

export function prerequisiteIds(catalogue: Catalogue, id: string) {
	const prerequisites = new Set<string>();
	const pending = [id];
	while (pending.length) {
		const next = pending.pop()!;
		for (const { fromId } of catalogue.incoming.get(next) ?? []) {
			if (fromId === id || prerequisites.has(fromId)) continue;
			prerequisites.add(fromId);
			pending.push(fromId);
		}
	}
	return prerequisites;
}

export function connectedIds(catalogue: Catalogue, id: string) {
	return new Set([id, ...prerequisiteIds(catalogue, id), ...(catalogue.outgoing.get(id) ?? []).map(({ toId }) => toId)]);
}

export function resourceGroups(catalogue: Catalogue, skill: Skill) {
	const groups = new Map<string, { id: string; unit: ResourceUnit; primary: boolean; confidence: string }[]>();
	for (const [id, primary, confidence] of skill.resources) {
		const unit = catalogue.resources[id];
		if (!unit) continue;
		const entries = groups.get(unit.group) ?? [];
		entries.push({ id, unit, primary: primary === 1, confidence });
		groups.set(unit.group, entries);
	}
	return Array.from(groups.values(), (entries) => {
		entries.sort((a, b) => Number(b.primary) - Number(a.primary));
		return { provider: entries[0].unit.provider, group: entries[0].unit.group, entries, primary: entries.some((entry) => entry.primary) };
	}).sort((a, b) => Number(b.primary) - Number(a.primary) || a.provider.localeCompare(b.provider));
}

export function shortSkillName(skill: Skill) {
	return skill.label.split(": ")[0];
}
