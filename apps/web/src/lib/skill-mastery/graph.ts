import type { Relationship, Skill } from "./catalogue";

export const NODE_WIDTH = 142;
export const NODE_HEIGHT = 121;
const COLUMN_GAP = 16;
const ROW_GAP = 38;
const SIDE = 18;
const TOP = 20;

export function layoutSkills(skills: Skill[], allEdges: Relationship[]) {
	const byId = new Map(skills.map((skill) => [skill.id, skill]));
	const edges = allEdges.filter((edge) => byId.has(edge.fromId) && byId.has(edge.toId));
	const parents = new Map(skills.map(({ id }) => [id, [] as string[]]));
	const children = new Map(skills.map(({ id }) => [id, [] as string[]]));
	for (const { fromId, toId } of edges) {
		parents.get(toId)?.push(fromId);
		children.get(fromId)?.push(toId);
	}

	const pending = new Map([...parents].map(([id, ids]) => [id, ids.length]));
	const available = skills.filter(({ id }) => pending.get(id) === 0).map(({ id }) => id);
	const depth = new Map<string, number>();
	for (let i = 0; i < available.length; i++) {
		const id = available[i];
		const rank = Math.max(0, ...(parents.get(id) ?? []).map((parent) => (depth.get(parent) ?? 0) + 1));
		depth.set(id, rank);
		for (const child of children.get(id) ?? []) {
			const count = (pending.get(child) ?? 1) - 1;
			pending.set(child, count);
			if (count === 0) available.push(child);
		}
	}
	const last = Math.max(0, ...depth.values());
	const columns = Array.from({ length: last + 1 }, () => [] as Skill[]);
	for (const skill of skills) columns[depth.get(skill.id) ?? last].push(skill);
	for (const column of columns) column.sort((a, b) => a.level - b.level || a.label.localeCompare(b.label));

	// Order each layer by its neighbours to keep local paths clear.
	const positions = new Map<string, number>();
	const measure = () => columns.forEach((column) => column.forEach((skill, index) => positions.set(skill.id, index - (column.length - 1) / 2)));
	const sort = (column: Skill[], links: Map<string, string[]>) => {
		const center = (id: string) => {
			const related = links.get(id) ?? [];
			return related.length ? related.reduce((sum, other) => sum + (positions.get(other) ?? 0), 0) / related.length : positions.get(id) ?? 0;
		};
		column.sort((a, b) => center(a.id) - center(b.id));
		measure();
	};
	measure();
	for (let pass = 0; pass < 3; pass++) {
		for (let i = 1; i < columns.length; i++) sort(columns[i], parents);
		for (let i = columns.length - 2; i >= 0; i--) sort(columns[i], children);
	}

	// Skills with no local links are laid out as peers, with no implied learning order.
	const rows = edges.length > 0 ? columns : Array.from({ length: Math.ceil(skills.length / 4) }, (_, row) => columns[0].slice(row * 4, row * 4 + 4));
	const width = SIDE * 2 + Math.max(2, ...rows.map((row) => row.length)) * (NODE_WIDTH + COLUMN_GAP) - COLUMN_GAP;
	const height = TOP + rows.length * (NODE_HEIGHT + ROW_GAP) - ROW_GAP + 38;
	const points = new Map<string, { x: number; y: number }>();
	rows.forEach((row, i) => {
		const rowWidth = row.length * (NODE_WIDTH + COLUMN_GAP) - COLUMN_GAP;
		row.forEach((skill, column) => points.set(skill.id, {
			x: (width - rowWidth) / 2 + column * (NODE_WIDTH + COLUMN_GAP),
			y: TOP + i * (NODE_HEIGHT + ROW_GAP),
		}));
	});
	const paths = edges.flatMap((edge) => {
		const from = points.get(edge.fromId);
		const to = points.get(edge.toId);
		if (!from || !to) return [];
		const x1 = from.x + NODE_WIDTH / 2;
		const x2 = to.x + NODE_WIDTH / 2;
		const y1 = from.y + NODE_HEIGHT - 2;
		const y2 = to.y + 3;
		const bend = (y1 + y2) / 2;
		const d = y2 >= y1
			? `M${x1} ${y1} C${x1} ${bend}, ${x2} ${bend}, ${x2} ${y2}`
			: `M${x1} ${y1} C${x1} ${y1 + 30}, ${x2} ${y2 - 30}, ${x2} ${y2}`;
		return [{ edge, d }];
	});
	return { layers: columns, points, paths, width, height };
}

export type SkillLayout = ReturnType<typeof layoutSkills>;
