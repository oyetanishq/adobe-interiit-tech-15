/** The ranking pop-up's sorts: locked courses keep their place, the rest are sorted into the free places. */
import assert from "node:assert/strict";
import test from "node:test";

import { sortAround } from "../src/lib/semester/ranking-sort.ts";

const course = (id: string, fit: number | null, rating: number | null, hours: number | null, noAttendance: number | null) =>
	[id, { course_id: id, fit: { score: fit }, goal_topics: 0, stats: { reviews: 9, rating, hours, no_attendance: noAttendance, grade_points: null, graded: 0 } }] as const;
const byId = new Map([course("A", 0.2, 3.1, 8, 0.1), course("B", 0.9, 4.5, 3, 0.7), course("C", null, 2.0, 5, 0.4), course("D", 0.5, null, null, null)]) as never;
const none = new Set<string>();

test("a sort orders every course when none is locked; those without a value go last", () => {
	assert.deepEqual(sortAround(["A", "B", "C", "D"], none, "fit", byId), ["B", "D", "A", "C"]);
	assert.deepEqual(sortAround(["A", "B", "C", "D"], none, "rating", byId), ["B", "A", "C", "D"]);
	assert.deepEqual(sortAround(["A", "B", "C", "D"], none, "light", byId), ["B", "C", "A", "D"]);
	assert.deepEqual(sortAround(["A", "B", "C", "D"], none, "attendance", byId), ["B", "C", "A", "D"]);
});

test("a locked course keeps its place and the rest are sorted around it", () => {
	// A is locked at the top: B, C, D are sorted by rating into places 2-4
	assert.deepEqual(sortAround(["A", "D", "C", "B"], new Set(["A"]), "rating", byId), ["A", "B", "C", "D"]);
	// C locked at place 2
	assert.deepEqual(sortAround(["A", "C", "B", "D"], new Set(["C"]), "fit", byId), ["B", "C", "D", "A"]);
});

test("the saved ranking comes back around the locks", () => {
	assert.deepEqual(sortAround(["B", "A", "C", "D"], new Set(["C"]), "saved", byId, ["D", "C", "B", "A"]), ["D", "B", "C", "A"]);
});
