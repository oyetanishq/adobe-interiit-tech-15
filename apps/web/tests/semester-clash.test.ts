/**
 * Semester Planning's own overlap rule (lib/semester/sections.ts) agrees with the API's clash check
 * (api/eligibility.py): same day, max(0, min(ends) − max(starts)) minutes.
 */
import assert from "node:assert/strict";
import test from "node:test";

import { overlapMinutes } from "../src/lib/semester/sections.ts";

const s = (day: string, start: string, end: string) => ({ day, start, end, kind: "lecture" });

test("overlap is the minutes two sessions share on the same day", () => {
	assert.equal(overlapMinutes(s("Mon", "09:00", "09:55"), s("Mon", "09:30", "10:25")), 25);
	assert.equal(overlapMinutes(s("Wed", "14:00", "15:55"), s("Wed", "15:00", "16:00")), 55);
	assert.equal(overlapMinutes(s("Mon", "09:00", "10:00"), s("Mon", "10:00", "11:00")), 0);
	assert.equal(overlapMinutes(s("Mon", "09:00", "10:00"), s("Tue", "09:00", "10:00")), 0);
});
