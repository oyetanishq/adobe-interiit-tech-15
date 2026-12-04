/**
 * The ranking pop-up's sorts (pages/semester/ranking.tsx). A sort reorders the courses that aren't locked; a locked
 * course keeps its place, and the others fill the free places in the sort's order. Courses with nothing to sort by
 * (too few reviews, no fit score) go after those that have it, in their current order.
 */
import type { ElectiveOption } from "../acads";

export type SortKey = "saved" | "fit" | "rating" | "light" | "attendance" | "grades";

export const SORTS: { key: SortKey; label: string }[] = [
	{ key: "saved", label: "Your saved ranking" },
	{ key: "fit", label: "Goal fit" },
	{ key: "rating", label: "Rating" },
	{ key: "light", label: "Lightest workload" },
	{ key: "attendance", label: "No attendance policy" },
	{ key: "grades", label: "Grades" },
];

/** The number a sort orders by, higher first; null when the course has none */
export function sortValue(key: SortKey, course: ElectiveOption): number | null {
	const s = course.stats;
	switch (key) {
		case "fit":
			return course.fit.score;
		case "rating":
			return s?.rating ?? null;
		case "light":
			return s?.hours == null ? null : -s.hours;
		case "attendance":
			return s?.no_attendance ?? null;
		case "grades":
			return s?.grade_points ?? null;
		default:
			return null;
	}
}

/** `order` sorted by `key` around the locked courses. "saved" puts the saved ranking back the same way. */
export function sortAround(order: string[], locked: ReadonlySet<string>, key: SortKey, byId: Map<string, ElectiveOption>, saved?: string[] | null): string[] {
	const free = order.filter((id) => !locked.has(id));
	let sorted: string[];
	if (key === "saved") {
		const place = new Map((saved ?? []).map((id, i) => [id, i]));
		sorted = [...free].sort((a, b) => (place.get(a) ?? Infinity) - (place.get(b) ?? Infinity));
	} else {
		const current = new Map(order.map((id, i) => [id, i]));
		const value = (id: string) => {
			const c = byId.get(id);
			return c ? sortValue(key, c) : null;
		};
		sorted = [...free].sort((a, b) => {
			const va = value(a);
			const vb = value(b);
			if (va === null || vb === null) return va === vb ? current.get(a)! - current.get(b)! : va === null ? 1 : -1;
			if (vb !== va) return vb - va;
			// ties on fit: more goal topics first; otherwise keep the current order
			if (key === "fit") {
				const ga = byId.get(a)?.goal_topics ?? 0;
				const gb = byId.get(b)?.goal_topics ?? 0;
				if (ga !== gb) return gb - ga;
			}
			return current.get(a)! - current.get(b)!;
		});
	}
	const out: string[] = [];
	let next = 0;
	for (const id of order) out.push(locked.has(id) ? id : sorted[next++]);
	return out;
}
