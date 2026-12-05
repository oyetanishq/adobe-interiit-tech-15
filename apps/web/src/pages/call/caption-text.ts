/**
 * Tidies what the speech model gives back before it becomes a caption or a transcript line (transcriber.ts).
 * No DOM or React, so tested on its own (tests/segmenter.test.ts).
 */

/** The model looping on long or noisy audio: a phrase of 3 to 12 words twice or more in a row, or of 2 words three
 * times. People do repeat a word ("very very"), hardly ever a whole phrase. */
const LOOP = /\b((?:[\w'-]+[\s,.;:!?]+){2,11}?[\w'-]+)(?:[\s,.;:!?]+\1\b)+|\b([\w'-]+[\s,.;:!?]+[\w'-]+)(?:[\s,.;:!?]+\2\b){2,}/gi;
/** One word three times or more in a row ("process process process"): the model stuck at the end of a live caption.
 * A word said twice ("very very") is left alone. */
const STUCK = /\b([\w'-]+)(?:[\s,]+\1\b){2,}/gi;

/** Drop sounds written as words ("(laughs)", "[music]", "♪", a lone "you"), and collapse loops to one. */
export function cleanText(raw: string): string {
	let t = raw
		.replace(/\[[^\]]*\]|\([^)]*\)|\*[^*]*\*|♪+/g, " ")
		.replace(/\s+/g, " ")
		.trim();
	for (let i = 0; i < 3 && LOOP.test(t); i++) t = t.replace(LOOP, (_m, a: string | undefined, b: string | undefined) => a ?? b ?? "");
	t = t.replace(STUCK, "$1");
	if (t.length < 2 || /^(you|uh|um|hmm|thank you\.?|thanks\.?|bye\.?|\.+)$/i.test(t)) return "";
	return t;
}
