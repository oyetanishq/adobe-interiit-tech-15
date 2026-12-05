/**
 * The utterance cutter for Study Together captions (src/pages/call/segmenter.ts): pauses at commas don't end a
 * sentence, a real pause does, the first word isn't clipped, coughs are dropped, and a monologue is split at its
 * quietest moment.
 */
import assert from "node:assert/strict";
import test from "node:test";

import { cleanText } from "../src/pages/call/caption-text.ts";
import { FRAME, FRAME_MS, Segmenter, type Piece } from "../src/pages/call/segmenter.ts";

/** Feed a script of [speech probability, how many ms] and collect what comes out. Each frame's samples are its index. */
function run(script: [number, number][], options = {}) {
	const seg = new Segmenter(options);
	const out: Piece[] = [];
	let n = 0;
	for (const [p, ms] of script) {
		for (let i = 0; i < Math.round(ms / FRAME_MS); i++) {
			n += 1;
			out.push(...seg.push(new Float32Array(FRAME).fill(n), p, n * FRAME_MS));
		}
	}
	out.push(...seg.flush());
	return { finals: out.filter((p) => p.kind === "final"), partials: out.filter((p) => p.kind === "partial") };
}

const S = 0.9; // speech
const Q = 0.05; // quiet

test("a pause at a comma (half a second) doesn't end the sentence", () => {
	const { finals } = run([[Q, 1000], [S, 2000], [Q, 500], [S, 2000], [Q, 1500]]);
	assert.equal(finals.length, 1);
});

test("a real pause ends it, and the next sentence is its own line", () => {
	const { finals } = run([[Q, 1000], [S, 2000], [Q, 1200], [S, 2000], [Q, 1500]]);
	assert.equal(finals.length, 2);
	assert.ok(finals[0].end_ms < finals[1].start_ms);
});

test("a word that dips below the start threshold but stays above the stop threshold keeps going", () => {
	const { finals } = run([[Q, 1000], [S, 1000], [0.4, 1500], [S, 1000], [Q, 1500]]);
	assert.equal(finals.length, 1);
});

test("the audio from just before speech starts is kept, so the first word isn't clipped", () => {
	const { finals } = run([[Q, 1000], [S, 1000], [Q, 1500]]);
	const first = finals[0].audio[0]; // the index of the first frame in the utterance
	const speechStarts = Math.round(1000 / FRAME_MS) + 1;
	assert.ok(speechStarts - first >= 8, `starts ${speechStarts - first} frames before the speech`);
});

test("a cough is dropped", () => {
	const { finals } = run([[Q, 1000], [S, 150], [Q, 1500]]);
	assert.equal(finals.length, 0);
});

test("a monologue without pauses is split at its quietest moment, and nothing is lost", () => {
	const script: [number, number][] = [[Q, 500], [S, 9000], [0.35, 64], [S, 9000], [Q, 1500]];
	const { finals } = run(script, { maxMs: 12000 });
	assert.equal(finals.length, 2);
	// the cut is at the 0.35 frames (the dip), not at the 12 s mark
	const dip = Math.round(500 / FRAME_MS) + Math.round(9000 / FRAME_MS) + 1;
	const lastOfFirst = finals[0].audio[finals[0].audio.length - 1];
	assert.ok(Math.abs(lastOfFirst - dip) <= 2, `cut at frame ${lastOfFirst}, dip at ${dip}`);
	// no frame missing or repeated between the two pieces
	assert.equal(finals[1].audio[0], lastOfFirst + 1);
});

test("live captions come about once a second while someone talks, and cover only the last few seconds", () => {
	const { partials } = run([[Q, 500], [S, 10000], [Q, 1500]], { maxMs: 30000 });
	assert.ok(partials.length >= 8 && partials.length <= 11, `${partials.length} partials`);
	const longest = Math.max(...partials.map((p) => p.audio.length / FRAME)) * FRAME_MS;
	assert.ok(longest <= 6100, `a live caption covers ${longest} ms`);
});

test("the model looping on a phrase is collapsed to one", () => {
	assert.equal(cleanText("we visit every name, we visit every name, we visit every name, then stop"), "we visit every name, then stop");
	assert.equal(cleanText("in charge of the number of people who are in charge of the number of people who are in charge of the number of people who are"), "in charge of the number of people who are");
	assert.equal(cleanText("very very good"), "very very good"); // said twice on purpose: kept
	assert.equal(cleanText("on graphs by frost on graphs by frost on graphs by"), "on graphs by frost on graphs by");
	assert.equal(cleanText("I think, I think so"), "I think, I think so"); // two words twice: kept
	assert.equal(cleanText("the queue the queue the queue is empty"), "the queue is empty");
	assert.equal(cleanText("[BLANK_AUDIO]"), "");
	assert.equal(cleanText("(laughs) okay so"), "okay so");
});

test("muting mid-sentence (flush) still delivers what was said", () => {
	const seg = new Segmenter();
	for (let i = 1; i <= 60; i++) seg.push(new Float32Array(FRAME), i < 10 ? Q : S, i * FRAME_MS);
	const out = seg.flush();
	assert.equal(out.length, 1);
	assert.equal(out[0].kind, "final");
});

test("talking starts after a cough's length of speech and ends with the utterance", () => {
	const seg = new Segmenter();
	const states: boolean[] = [];
	let n = 0;
	for (const [p, ms] of [[Q, 500], [S, 100], [S, 400], [Q, 1200]] as [number, number][]) {
		for (let i = 0; i < Math.round(ms / FRAME_MS); i++) {
			n += 1;
			seg.push(new Float32Array(FRAME), p, n * FRAME_MS);
			states.push(seg.talking);
		}
	}
	const first = states.indexOf(true);
	assert.ok(first * FRAME_MS >= 500 + 200, "a burst shorter than minSpeechMs isn't talking");
	assert.equal(states.at(-1), false, "a real pause ends it");
});

test("reset drops what was being said without a final, and the next utterance is clean", () => {
	const seg = new Segmenter();
	let n = 0;
	const feed = (p: number, ms: number) => {
		const out: Piece[] = [];
		for (let i = 0; i < Math.round(ms / FRAME_MS); i++) {
			n += 1;
			out.push(...seg.push(new Float32Array(FRAME).fill(n), p, n * FRAME_MS));
		}
		return out;
	};
	feed(S, 1500); // the interviewer's voice from the speakers
	seg.reset();
	assert.equal(seg.talking, false);
	assert.deepEqual(seg.flush(), []);
	const finals = [...feed(Q, 400), ...feed(S, 1000), ...feed(Q, 1200)].filter((p) => p.kind === "final");
	assert.equal(finals.length, 1);
	const firstSample = finals[0].audio[0];
	assert.ok(firstSample > Math.round(1500 / FRAME_MS), "nothing from before the reset is in it");
});

test("a word stuck three times or more is said once; twice is left alone", () => {
	assert.equal(cleanText("I want to work on process process process process"), "I want to work on process");
	assert.equal(cleanText("into a mod mod mod mod"), "into a mod");
	assert.equal(cleanText("it was very very hard"), "it was very very hard");
});
