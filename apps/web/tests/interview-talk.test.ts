/**
 * The interview room's turn-taking and what the interviewer says (src/pages/interview-studio/talk.ts): an answer is
 * never cut off while it is still starting or after it was typed into, and the question is read out without its
 * markdown.
 */
import assert from "node:assert/strict";
import test from "node:test";

import { againLine, askLine, asksToRepeat, codingRequest, greeting, hintLine, MIN_WORDS, patience, PATIENCE_MS, PATIENCE_SHORT_MS, speakable, timeLeftLine, words } from "../src/pages/interview-studio/talk.ts";

test("nothing said, or too little, never ends by itself", () => {
	assert.equal(patience(0, false), null);
	assert.equal(patience(MIN_WORDS - 1, false), null);
});

test("a short answer gets a longer pause than a full one", () => {
	assert.equal(patience(5, false), PATIENCE_SHORT_MS);
	assert.equal(patience(40, false), PATIENCE_MS);
	assert.ok(PATIENCE_SHORT_MS > PATIENCE_MS);
});

test("an answer typed into is sent only by the student", () => {
	assert.equal(patience(80, true), null);
});

test("words counts what was said", () => {
	assert.equal(words("  "), 0);
	assert.equal(words("I led the  team of four"), 6);
});

test("markdown is read without its marks; code and tables stay on screen", () => {
	const s = speakable("## Design\n\nTell me about **one** time you used `git rebase`, see [the guide](https://x.y).\n\n```py\nprint(1)\n```\n\n| a | b |\n|---|---|\n| 1 | 2 |");
	assert.ok(!/[#*`|[\]]/.test(s), s);
	assert.ok(s.includes("Tell me about one time you used git rebase, see the guide."), s);
	assert.ok(s.includes("The code is on your screen."), s);
	assert.ok(!s.includes("https"), s);
});

test("snake_case survives, _emphasis_ doesn't", () => {
	assert.equal(speakable("Join on user_id, it is _important_."), "Join on user_id, it is important.");
});

test("a long question is cut at a sentence and points to the screen", () => {
	const long = Array.from({ length: 40 }, (_, i) => `Sentence number ${i} is here.`).join(" ");
	const s = speakable(long, 200);
	assert.ok(s.length < 260, s);
	assert.ok(s.endsWith("The rest is on your screen."), s);
	assert.ok(/here\. The rest/.test(s), s);
});

test("a question is put with thanks, the round and the lead-in; a follow-up on its own", () => {
	const a = { kind: "item" as const, round: "behavioural", lead_in: "Your resume says: “led a team”.", statement_md: "Tell me about a conflict.", following: false };
	assert.equal(askLine(a, { position: 2, previousRound: "pitch" }), "Got it, thank you. Next, some questions about things you've done. Your resume says: “led a team”. Tell me about a conflict.");
	assert.equal(askLine(a, { position: 3, previousRound: "behavioural" }), "Thanks for that. Your resume says: “led a team”. Tell me about a conflict.");
	assert.equal(askLine({ ...a, following: true, follow_up: "What did you do next?" }, { position: 3 }), "What did you do next?");
	assert.ok(askLine(a, { position: 4, previousRound: "behavioural", skipped: true }).startsWith("No problem, let's move on."));
});

test("the first question comes after the greeting", () => {
	const g = greeting("Asha", 6, "hr");
	const line = askLine({ kind: "item", round: "pitch", lead_in: null, statement_md: "Introduce yourself.", following: false }, { opening: g, position: 0, previousRound: null });
	assert.ok(line.startsWith("Hi Asha, I'm Russell."), line);
	assert.ok(line.includes("There are 6 questions."), line);
	assert.ok(line.endsWith("Let's begin. Let's start with you. Introduce yourself."), line);
});

test("a multiple-choice question doesn't read its options", () => {
	const line = askLine({ kind: "mcq", round: "rapid", lead_in: null, statement_md: "Which is O(1)?", following: false }, { position: 5, previousRound: "technical" });
	assert.ok(line.endsWith("Which is O(1)? Pick one of the answers on your screen."), line);
});

test("a request to hear the question again is told from an answer", () => {
	for (const s of ["Hi. Can you please repeat back the question?", "Sorry, could you say that again?", "I didn't catch that.", "Pardon?", "sorry", "Can you repeat?", "Could you repeat the question please"])
		assert.equal(asksToRepeat(s), true, s);
	for (const s of [
		"No, I didn't get any feedback from users.",
		"We had to repeat the whole sprint.",
		"I would say it again and again to my team until we all agreed on the plan, and then repeat it at stand-up",
		"",
	])
		assert.equal(asksToRepeat(s), false, s);
});

test("explaining a solution is asked once, without an intro that says the same", () => {
	const line = askLine({ kind: "item", round: "explain", lead_in: null, statement_md: "Walk me through your solution to **Projects**.", following: false }, { position: 1, previousRound: "dsa" });
	assert.equal(line.match(/walk me through/gi)?.length, 1, line);
});

test("the question is said again on its own, without the thanks or the round's intro", () => {
	const a = { kind: "item" as const, round: "behavioural", lead_in: "Think of a team project.", statement_md: "Tell me about a **conflict**.", following: false };
	assert.match(askLine(a, { position: 3, previousRound: "pitch" }), /^(Thank|Okay|Got|Alright)/);
	assert.equal(againLine(a), "Think of a team project. Tell me about a conflict.");
	assert.equal(againLine(a, true), "Sure. Think of a team project. Tell me about a conflict.");
	assert.equal(againLine({ ...a, following: true, follow_up: "Which part was yours?" }, true), "Sure. Which part was yours?");
});

test("a coding problem is named, not read out, with its time", () => {
	const p = { kind: "practical" as const, round: "dsa", lead_in: null, statement_md: "A long statement with **samples**.", following: false, title: "Weird Algorithm", software: "code", problem: 1, minutes: 25 };
	const line = askLine(p, { position: 0, previousRound: null });
	assert.ok(line.startsWith("Problem 1: Weird Algorithm. It's on your screen"), line);
	assert.ok(line.includes("You have 25 minutes."), line);
	assert.ok(!line.includes("samples**") && !line.includes("long statement"), line);
	assert.ok(askLine({ ...p, left_s: 25 * 60 - 10 }, { position: 0 }).includes("You have 25 minutes."));
	assert.ok(askLine({ ...p, left_s: 7 * 60 + 20 }, { position: 0 }).includes("You have about 7 minutes left."));
	assert.ok(askLine({ ...p, left_s: 18 }, { position: 0 }).includes("You have less than a minute left."));
	const jd = askLine({ ...p, problem: undefined, minutes: undefined }, { position: 3, previousRound: "jd" });
	assert.ok(jd.includes("This one is hands-on: Weird Algorithm.") && jd.endsWith("Press I'm done when you've finished."), jd);
	const tab = askLine({ ...p, software: "sql", problem: undefined, minutes: undefined }, { position: 3, previousRound: "jd" });
	assert.ok(tab.includes("Open the task"), tab);
});

test("a coding round is greeted with its problems and time", () => {
	const g = greeting("Asha", 4, "dsa", { problems: 2, minutes: 25, explain: true });
	assert.ok(g.includes("This is a coding round: 2 problems, 25 minutes each."), g);
	assert.ok(g.includes("After each one, I'll ask you to walk me through your solution"), g);
	const one = greeting("", 1, "dsa", { problems: 1, minutes: 15, explain: false });
	assert.ok(!one.includes("walk me through") && one.includes("one problem, 15 minutes.") && !one.includes("each"), one);
});

test("while coding, only a request does anything: a hint, the time, the question again", () => {
	for (const s of ["Can I get a hint?", "I'm stuck.", "Could you give me a clue", "I don't know how to do this one", "Can you help me out?", "Give me a nudge please"])
		assert.equal(codingRequest(s), "hint", s);
	for (const s of ["How much time do I have?", "How many minutes are left?", "time left?"]) assert.equal(codingRequest(s), "time", s);
	for (const s of ["Can you repeat the question?", "Sorry, could you say that again?"]) assert.equal(codingRequest(s), "repeat", s);
	for (const s of [
		"So I need a hash map here",
		"What?",
		"huh",
		"I don't need a hint",
		"no hints please",
		"okay let me think about the remainders of the prefix sums and whether a hint of a pattern shows up somewhere in the sample",
		"",
	])
		assert.equal(codingRequest(s), null, s);
});

test("a hint and the time, as Russell says them", () => {
	assert.equal(hintLine(1, "Look at remainders."), "Here's a hint. Look at remainders.");
	assert.ok(hintLine(3, "x").startsWith("Here's the last hint"));
	assert.equal(timeLeftLine(12 * 60 + 10, 0), "About 12 minutes left.");
	assert.equal(timeLeftLine(40, 0), "Less than a minute left.");
	assert.equal(timeLeftLine(0, 0), "Your time is up.");
	assert.ok(timeLeftLine(null, 8 * 60).includes("about 8 minutes"));
	assert.ok(greeting("", 2, "dsa", { problems: 2, minutes: 25, explain: false, hints: true }).includes("ask me for a hint"));
	assert.ok(!greeting("", 2, "dsa", { problems: 2, minutes: 25, explain: false }).includes("hint"));
});
