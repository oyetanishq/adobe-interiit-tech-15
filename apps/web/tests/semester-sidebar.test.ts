/**
 * Semester Planning's left side lists each elective slot's first choice: the ranking saved to the account (the
 * ranking pop-up), not this device's order, which nothing edits any more. An added overload is listed too.
 */
import assert from "node:assert/strict";
import test from "node:test";

import { academicTerms } from "../src/lib/semester/academic.ts";
import { makeDraft, timetableCourses } from "../src/lib/semester/model.ts";

const at = (day: string) => [{ day, start: "09:00", end: "09:55", kind: "lecture" }];
const option = (course_id: string, type: string, day: string) => ({
	course_id, name: course_id, department: "X", credits: 3, ltp: "3-0-0", type, sessions: at(day), description: "", topics: [], fit: { score: null }, taken: false, placeholder: false,
});
const slot = (slot_id: string, options: ReturnType<typeof option>[], preference: string[] | null) => ({ slot_id, name: slot_id, source: "open", chosen: null, options, preference });

const OE = [option("OE-1", "Open elective", "Mon"), option("OE-2", "Open elective", "Tue")];
const DE = [option("DE-1", "Department elective", "Wed"), option("DE-2", "Department elective", "Thu")];

function view() {
	return {
		courses: [{ course_id: "CORE-1", name: "Core", department: "X", credits: 4, ltp: "3-1-0", kind: "Core", chosen: true, source: null, sessions: at("Fri"), topics: [], fit: { score: null }, placeholder: false }],
		electives: { all: [...OE, ...DE], this_term: [slot("OE", OE, ["OE-2", "OE-1"]), slot("DE", DE, null)] },
		term: { term_id: "2026-even" },
		semester: 8,
		programme: { department: "X" },
		placeholder: { timetable: false },
	} as never;
}

test("a slot's saved ranking gives the sidebar its first choice", () => {
	const term = academicTerms(view()).find((t) => t.time === "current")!;
	// a draft saved on this device before the ranking: its order is empty
	const draft = { ...makeDraft(term), order: {} };
	const codes = timetableCourses(term, draft).controls.map((c) => c.code);
	assert.deepEqual(codes, ["CORE-1", "OE-2"]);
});

test("an added overload is listed with the rest", () => {
	const term = academicTerms(view()).find((t) => t.time === "current")!;
	const backlog = { ...term.pinned[0], code: "BACK-1", sessions: at("Sat") };
	const codes = timetableCourses({ ...term, pinned: [...term.pinned, backlog] }, makeDraft(term)).controls.map((c) => c.code);
	assert.deepEqual(codes, ["CORE-1", "BACK-1", "OE-2"]);
});
