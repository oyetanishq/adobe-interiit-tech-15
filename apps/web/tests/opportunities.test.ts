import { strict as assert } from "node:assert";
import { test } from "node:test";
import { catalogueFor, type DemoId } from "../src/lib/opportunities/catalogue.ts";
import { DEMO_AFTER_EXAMS, DEMO_NEXT_WINDOW, demoProfile } from "../src/lib/opportunities/demo.ts";
import { previewPlan } from "../src/lib/opportunities/preview.ts";
import {
	criteriaProgress,
	cyclesFor,
	evidenceSnapshot,
	evidenceWithOutcomes,
	free,
	plannedWeeks,
	recommend,
	score,
	skillEvidence,
	sum,
	totalUsed,
	type Decisions,
	type Profile,
} from "../src/lib/opportunities/radar.ts";

const evaluate = (demo: DemoId, decisions: Decisions = {}, date?: string, improved = false, override?: Partial<Profile>) => {
	const items = catalogueFor(demo);
	const base = { ...demoProfile(demo, { decisions, date, improved }), ...override };
	const profile = { ...base, evidence: evidenceWithOutcomes(base, items, decisions) };
	const criteria = criteriaProgress(items, decisions, profile.domain, profile.today);
	const weeks = plannedWeeks(profile, decisions);
	const matches = items.filter((item) => item.domain === profile.domain).map((item) => score(item, profile, weeks, decisions, criteria));
	return { profile, criteria, weeks, matches, recommended: recommend(matches, profile, decisions) };
};

test("only eligible recommendations are displayed, with deterministic diversity and action limits", () => {
	for (const demo of ["diya", "aarav", "kabir", "ananya"] as const) {
		const { recommended } = evaluate(demo);
		assert.deepEqual(recommended, evaluate(demo).recommended);
		assert.ok(recommended.length <= 3);
		assert.ok(recommended.filter((match) => match.mode === "act").length <= 1);
		assert.ok(recommended.every((match) => match.eligibility.every((row) => row.pass)));
		assert.equal(new Set(recommended.map((match) => match.item.type)).size, recommended.length);
	}
	assert.ok(catalogueFor().every((item) => !item.demo));
});

test("Diya's prep fits after exams and passing the Git check unlocks the next sprint", () => {
	const initial = evaluate("diya");
	const sprint = initial.recommended.find((match) => match.item.id === "OPP-014")!;
	assert.equal(sprint.mode, "prepare");
	const preview = previewPlan(sprint, initial.profile, initial.weeks);
	assert.equal(preview.direct, true);
	const milestone = preview.options[0].schedule!.milestone;
	assert.equal(milestone.start, DEMO_AFTER_EXAMS);
	assert.equal(sum(milestone.weeks.map((week) => week.prep)), 360);
	assert.deepEqual(milestone.shifts, []);
	const next = evaluate("diya", { [sprint.item.id]: { prep: { ...milestone, completed: milestone.end } } }, DEMO_NEXT_WINDOW);
	assert.equal(next.recommended.find((match) => match.item.id === sprint.item.id)?.mode, "act");
});

test("Aarav's exam reminder resurfaces and accepting the hackathon can move only the chosen demo work", () => {
	const initial = evaluate("aarav");
	const hackathon = initial.recommended.find((match) => match.item.id === "OPP-011")!;
	assert.equal(hackathon.mode, "later");
	assert.equal(hackathon.reminder, DEMO_AFTER_EXAMS);
	const decisions = { [hackathon.item.id]: { reminder: hackathon.reminder } };
	assert.ok(!evaluate("aarav", decisions).recommended.some((match) => match.item.id === hackathon.item.id));
	const next = evaluate("aarav", decisions, DEMO_AFTER_EXAMS);
	const shown = next.recommended.find((match) => match.item.id === hackathon.item.id)!;
	assert.equal(shown.mode, "act");
	const nextCycle = cyclesFor(hackathon.item, next.profile.today).find((cycle) => cycle.opens > shown.cycle!.closes);
	const preview = previewPlan(shown, next.profile, next.weeks, nextCycle);
	assert.equal(preview.direct, false);
	assert.equal(preview.options.length, 3);
	assert.match(preview.options[1].reason!, /0\.5 h free/);
	assert.match(preview.options[2].reason!, /goal’s target date/);
	const scheduled = preview.options[0].schedule!;
	assert.ok(scheduled.milestone.shifts.length > 0);
	assert.ok(scheduled.milestone.shifts.every((shift) => shift.id === "timed-dsa"));
	const replayed = plannedWeeks(next.profile, { [hackathon.item.id]: { participation: scheduled.milestone } });
	assert.deepEqual(replayed.map(totalUsed), scheduled.weeks.map(totalUsed));
	assert.ok(scheduled.weeks.every((week) => totalUsed(week) <= week.budget));
	assert.ok(scheduled.weeks.filter((week) => week.opportunity > 0).every((week) => !week.exam));

	const live = previewPlan(shown, { ...next.profile, demo: false }, next.weeks, nextCycle);
	assert.equal(live.options[0].schedule, undefined);

	const weaker = demoProfile("aarav", { date: DEMO_AFTER_EXAMS, decisions: {}, weakCheck: true });
	assert.equal(score(shown.item, weaker, weaker.weeks, {}, next.criteria).mode, "know");
});

test("a CPI risk, an active backlog, and stale sources prevent Act now", () => {
	assert.equal(evaluate("kabir").matches.find((match) => match.item.id === "OPP-021")?.mode, "know");
	assert.equal(evaluate("kabir", {}, undefined, true).matches.find((match) => match.item.id === "OPP-021")?.mode, "act");
	assert.ok(evaluate("ananya", {}, undefined, false, { backlog: true }).recommended.every((match) => match.mode !== "act"));
	const stale = evaluate("ananya", {}, "2028-09-01").matches.find((match) => match.item.id === "OPP-033")!;
	assert.equal(stale.stale, true);
	assert.notEqual(stale.mode, "act");
});

test("a dismissed opportunity returns only after relevant evidence changes", () => {
	const initial = evaluate("ananya");
	const best = initial.recommended[0];
	const decisions = { [best.item.id]: { dismissed: { snapshot: evidenceSnapshot(best.item, initial.profile), at: initial.profile.today } } };
	const next = evaluate("ananya", decisions);
	assert.equal(next.recommended.find((match) => match.mode === "act")?.item.id, "OPP-032");
	assert.ok(!next.recommended.some((match) => match.item.id === best.item.id));
	const refreshed = evaluate("ananya", decisions, undefined, false, {
		evidence: { ...initial.profile.evidence, process_design: [{ source: "assessed", level: 2 }] },
	});
	assert.ok(refreshed.recommended.some((match) => match.item.id === best.item.id));
});

test("course evidence decays and linked outcomes count only when they demonstrate the criterion", () => {
	const initial = evaluate("ananya");
	const evidence: Profile["evidence"] = {
		process_design: [
			{ source: "grade", level: 2, at: "2025-08-30" },
			{ source: "self", level: 2 },
		],
	};
	const grade = skillEvidence({ ...initial.profile, evidence }, "process_design");
	assert.ok(grade.weight > 0.49 && grade.weight < 0.51);
	const outcome = { status: "submitted" as const, at: initial.profile.today, link: "https://example.test/report", external: false };
	const logged = evaluate("ananya", { "OPP-031": { outcome } });
	assert.equal(logged.criteria.find((criterion) => criterion.id === "project")?.done, 1);
	assert.equal(logged.criteria.find((criterion) => criterion.id === "external")?.done, 0);
	assert.ok(logged.profile.evidence.process_design?.some((entry) => entry.source === "reported"));
	const noLink = evaluate("ananya", { "OPP-031": { outcome: { ...outcome, link: undefined } } });
	assert.equal(noLink.criteria.find((criterion) => criterion.id === "project")?.done, 0);
});

test("the last of the weekly buffer requires a choice before accepting", () => {
	const initial = evaluate("ananya");
	const match = initial.recommended.find((entry) => entry.mode === "act")!;
	const cycle = match.cycle!;
	const weeks = initial.weeks.map((week) =>
		week.date === cycle.starts ? { ...week, budget: totalUsed(week) + match.item.effort.weekly } : week,
	);
	const preview = previewPlan(match, initial.profile, weeks);
	assert.equal(preview.direct, false);
	assert.equal(preview.options[0].schedule?.tightest, 0);
	assert.equal(free(preview.options[0].schedule!.weeks.find((week) => week.date === cycle.starts)!), 0);
});
