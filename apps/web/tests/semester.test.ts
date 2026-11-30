import assert from "node:assert/strict";
import { test } from "node:test";
import type { AcadsView, ElectiveOption, TermCourse } from "../src/lib/acads.ts";
import { academicTerms } from "../src/lib/semester/academic.ts";
import { EXAMPLE_EVIDENCE, exampleTerms, exampleWindowOpen } from "../src/lib/semester/example.ts";
import {
	addPreference, arrangePreference, byCode, conflicts, creditsOf, filterCourses, firstChoices, lockDraft,
	makeDraft, timetableCourses, toggleCourse, validate, type Filters,
} from "../src/lib/semester/model.ts";

const term = exampleTerms()[1];
const filter: Filters = { category: "all", query: "", department: "", credits: "", eligible: false, fit: false };

test("ports the complete example catalogue, original survey cohorts, session boundaries and default load", () => {
	assert.equal(term.courses.length, 8);
	assert.equal(term.pinned.length, 5);
	assert.equal(creditsOf(term.pinned), 18);
	assert.equal(creditsOf([...term.pinned, ...firstChoices(term, makeDraft(term))]), 24);
	assert.equal(EXAMPLE_EVIDENCE["PM 301"][0].reduce((a, b) => a + b, 0), 80);
	assert.equal(EXAMPLE_EVIDENCE["PM 301"][1].reduce((a, b) => a + b, 0), 160);
	assert.equal(exampleWindowOpen(Date.parse("2026-10-31T18:29:59Z")), false);
	assert.equal(exampleWindowOpen(Date.parse("2026-10-31T18:30:00Z")), true);
	assert.equal(exampleWindowOpen(Date.parse("2027-04-30T18:30:00Z")), false);
});

test("combines search, credits, department, eligibility and timetable filters with shortlist and overload categories", () => {
	const draft = toggleCourse(term, makeDraft(term), "shortlist", "PM 301");
	assert.deepEqual(filterCourses(term, draft, { ...filter, category: "shortlisted" }).map((course) => course.code), ["PM 301"]);
	assert.deepEqual(filterCourses(term, draft, { ...filter, query: "  DATA ", department: "CS", credits: "3", eligible: true, fit: true }).map((course) => course.code), ["CS 301", "CS 302"]);
	assert.equal(filterCourses(term, draft, { ...filter, query: "BioMEMS", fit: true }).length, 0);
	assert.equal(filterCourses(term, draft, { ...filter, query: "MT 601", eligible: true }).length, 0);
	assert.deepEqual(filterCourses(term, draft, { ...filter, category: "overloads", credits: "4" }).map((course) => course.code), ["MT 601"]);
	assert.deepEqual(toggleCourse(term, draft, "shortlist", "PM 301").shortlist, []);
});

test("timetable keeps class visibility and previews distinct, and catches partial overlaps with pinned courses", () => {
	let draft = toggleCourse(term, makeDraft(term), "shortlist", "BM 501");
	draft = toggleCourse(term, draft, "hidden", "BM 501");
	const course = byCode(term, "BM 501")!;
	assert.equal(timetableCourses(term, draft).visible.some((item) => item.code === course.code), false);
	assert.equal(timetableCourses(term, draft, course).visible.some((item) => item.code === course.code), true);
	assert.equal(timetableCourses(term, draft, course).controls.filter((item) => item.code === course.code).length, 1);
	const overlap = { ...course, sessions: [{ day: "Wed", start: "09:30", end: "10:10", kind: "lecture" }] };
	assert.deepEqual(conflicts(overlap, term.pinned).map((item) => item.code), ["MTE 302"]);
});

test("reorders and removes preferences, rejects stale combinations and preserves a confirmed lock", () => {
	let draft = makeDraft(term);
	assert.deepEqual(validate(term, draft), []);
	assert.equal(addPreference(term, draft, "overload", "CS 301"), draft);
	draft = arrangePreference(term, draft, "open", 1, "up");
	assert.equal(firstChoices(term, draft)[0].code, "CS 302");
	const invalid = addPreference(term, draft, "department", "MT 601");
	assert.ok(validate(term, invalid).some((issue) => issue.includes("requires prior completion")));
	assert.equal(lockDraft(term, invalid, "2026-12-01"), invalid);
	const overloaded = addPreference(term, draft, "overload", "MT 601");
	assert.ok(validate(term, overloaded).some((issue) => issue.includes("27-credit limit")));
	assert.ok(validate(term, overloaded).includes("CS 302 clashes with MT 601."));
	const missing = arrangePreference(term, draft, "department", 0, "remove");
	assert.ok(validate(term, missing).some((issue) => issue.includes("Rank at least one")));
	const locked = lockDraft(term, draft, "2026-12-01");
	assert.equal(locked.locked?.credits, 24);
	assert.deepEqual(locked.locked?.groups[0].codes, ["CS 302", "CS 301"]);
	assert.equal(arrangePreference(term, locked, "open", 0, "remove"), locked);
	assert.equal(toggleCourse(term, locked, "shortlist", "PM 301"), locked);
	assert.equal(lockDraft(term, locked, "2026-12-02"), locked);
});

test("uses current academic slots and their individual times while protecting registered coursework", () => {
	const mt = { day: "Mon", start: "09:00", end: "10:00", kind: "lecture" };
	const tu = { ...mt, day: "Tue" };
	const elective = (id: string, sessions = [mt]): ElectiveOption => ({
		course_id: id, name: id, credits: 3, ltp: "3-0-0", department: "Computing", description: "", type: "Open elective",
		semesters: [4], slots: [], topics: [], goal_topics: 0, taken: false, chosen_for: null, placeholder: false, sessions,
	});
	const fixed: TermCourse = { ...elective("CS100"), kind: "Core", chosen: true, slot_id: null, source: null };
	const registered: TermCourse = { ...fixed, course_id: "CS200", name: "Registered course", kind: "Open elective", source: "registered", slot_id: "OE1" };
	const planned: TermCourse = { ...fixed, course_id: "CS300", name: "Planned course", kind: "Open elective", source: "plan", slot_id: "OE2", sessions: [tu] };
	const view: AcadsView = {
		programme: { name: "Engineering", department: "Computing" }, semester: 4, credits: 9, courses: [fixed, registered, planned], minors: [],
		term: { term_id: "spring", season: "even", current: false, teaching_start: "2027-01-01", teaching_end: "2027-04-30" },
		placeholder: { open_electives: false, minors: false, timetable: true },
		electives: {
			all: [elective("CS300", []), elective("CS400", [])],
			this_term: [
				{ slot_id: "OE1", name: "Registered", type: "Open elective", credits: 3, chosen: { course_id: "CS200", name: "Registered course" }, source: "registered", options: [elective("CS400")], sessions: [mt] },
				{ slot_id: "OE2", name: "Open elective 2", type: "Open elective", credits: 3, chosen: { course_id: "CS300", name: "Planned course" }, source: "plan", options: [elective("CS300", [tu]), elective("CS400", [tu])], sessions: [tu] },
			],
		},
	};
	const live = academicTerms(view)[0];
	assert.deepEqual(live.pinned.map((course) => course.code), ["CS100", "CS200"]);
	assert.deepEqual(live.groups.map((group) => group.id), ["OE2", "overload"]);
	assert.deepEqual(firstChoices(live, makeDraft(live))[0]?.sessions, [tu]);
	assert.deepEqual(byCode(live, "CS400")?.sessions, [tu]);
	assert.equal(live.limits, undefined);
	assert.deepEqual(validate(live, makeDraft(live)), []);
});
