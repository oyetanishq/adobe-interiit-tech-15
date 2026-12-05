/**
 * What the interviewer says, and when an answer is over, for the interview room (room.tsx, docs/ai-interviewer.md).
 * No DOM or React here, so it is tested on its own (tests/interview-talk.test.ts).
 *
 * Everything spoken is written by code: fixed sentences around the question's own text, as the questions themselves
 * are (the model never writes what the interviewer says).
 *
 * Turn-taking is half duplex. While the interviewer speaks the microphone is deaf, so its own voice coming back from
 * the speakers is never taken for an answer; only with headphones, where there is no echo, does speaking over it
 * interrupt it. An answer is over after a pause long enough not to be a breath or a thought: `patience`.
 */

export const NAME = "Russell";

/** Fewer words than this are not an answer yet: the room never sends them by itself (the server wants 3) */
export const MIN_WORDS = 3;
/** Under this many words an answer is probably still starting ("let me think…"), so the room waits longer */
export const SHORT_WORDS = 15;
/** Silence, after the speech detector has ended the sentence (~0.9 s), before the answer is sent by itself */
export const PATIENCE_SHORT_MS = 7000;
export const PATIENCE_MS = 3500;
/** The last part of that wait is shown as a countdown, with a way to keep going */
export const COUNTDOWN_MS = 2500;
/** After the interviewer stops, the room's echo dies away before the microphone opens */
export const TAIL_MS = 300;

export const words = (text: string) => (text.trim() ? text.trim().split(/\s+/).length : 0);

/** How long a pause ends this answer, or null when it never ends by itself (too short yet, or typed into). */
export function patience(wordCount: number, edited: boolean): number | null {
	if (edited || wordCount < MIN_WORDS) return null;
	return wordCount < SHORT_WORDS ? PATIENCE_SHORT_MS : PATIENCE_MS;
}

/** Markdown as it would be read out: code, tables and formulas stay on screen, emphasis and links lose their marks. */
export function speakable(md: string, max = 520): string {
	let t = md
		.replace(/```[\s\S]*?```/g, " The code is on your screen. ")
		.replace(/\$\$[\s\S]*?\$\$/g, " The formula is on your screen. ")
		.replace(/^\s*\|.*\|\s*$/gm, " ")
		.replace(/!\[[^\]]*\]\([^)]*\)/g, " ")
		.replace(/\[([^\]]+)\]\([^)]*\)/g, "$1")
		.replace(/`([^`]+)`/g, "$1")
		.replace(/^\s{0,3}#{1,6}\s+/gm, "")
		.replace(/^\s*>\s?/gm, "")
		.replace(/^\s*[-*+]\s+/gm, "")
		.replace(/\*\*([^*]+)\*\*|\*([^*]+)\*/g, (_m, a: string | undefined, b: string | undefined) => a ?? b ?? "")
		.replace(/(^|[\s(])_{1,2}([^_\n]+)_{1,2}(?=[\s).,;:!?]|$)/g, "$1$2")
		.replace(/\s+/g, " ")
		.trim();
	// one line, ending as a sentence, so the voice doesn't trail off
	t = t.replace(/\s+([.,;:!?])/g, "$1");
	if (t.length > max) {
		const cut = t.slice(0, max);
		const end = Math.max(cut.lastIndexOf(". "), cut.lastIndexOf("? "), cut.lastIndexOf("! "));
		t = `${end > max / 3 ? cut.slice(0, end + 1) : `${cut.slice(0, cut.lastIndexOf(" "))}…`} The rest is on your screen.`;
	}
	return t;
}

const ACKS = ["Thank you.", "Okay, thanks.", "Got it, thank you.", "Thanks for that.", "Alright."];

/** A different thanks each question, the same one for the same question every time */
export const ack = (position: number) => ACKS[position % ACKS.length];

const ROUND_INTRO: Record<string, string> = {
	pitch: "Let's start with you.",
	motivation: "Now, a little about why.",
	behavioural: "Next, some questions about things you've done.",
	situational: "Let me give you a situation.",
	format: "Now, the selection round itself.",
	resume: "Let's talk about your resume.",
	jd: "Now, about the role.",
	technical: "Now a technical question.",
	rapid: "Now a few rapid-fire questions.",
	explain: "Now walk me through your solution.",
};

const MODE_LINE: Record<string, string> = {
	resume: "I've gone through your resume, and every question today comes from it.",
	hr: "This is an HR round.",
	jd: "I've read the job description, and we'll go through what it asks for.",
	opportunity: "We'll go through this opportunity's selection round.",
};

export interface Ask {
	kind: "item" | "mcq" | "written" | "practical";
	round: string;
	lead_in: string | null;
	statement_md: string;
	follow_up?: string | null;
	following: boolean;
}

/** The opening, said once before the first question. */
export function greeting(first: string, total: number, mode: string): string {
	const hi = first ? `Hi ${first}, I'm ${NAME}.` : `Hi, I'm ${NAME}.`;
	return `${hi} I'll be your interviewer today. ${MODE_LINE[mode] ?? ""} There are ${total} questions. Answer out loud, as you would in a real interview. When you've finished an answer, just pause, and I'll move on. Let's begin.`.replace(/\s+/g, " ");
}

/**
 * What the interviewer says to put a question: the thanks for the last answer (or the greeting), a word when the
 * round changes, the lead-in and the question. A follow-up is said on its own, straight after the answer.
 */
export function askLine(a: Ask, opts: { opening?: string; position: number; previousRound?: string | null; skipped?: boolean }): string {
	if (a.following) return a.follow_up ?? "";
	const parts: string[] = [];
	if (opts.opening) parts.push(opts.opening);
	else if (opts.position > 0) parts.push(opts.skipped ? "No problem, let's move on." : ack(opts.position));
	if (a.round !== opts.previousRound && ROUND_INTRO[a.round]) parts.push(ROUND_INTRO[a.round]);
	if (a.lead_in) parts.push(a.lead_in);
	if (a.kind === "practical") {
		parts.push(`This one is hands-on. ${speakable(a.statement_md, 200)}`);
		parts.push("Open the task, solve it in the editor and submit it. Then come back here and tell me you've submitted it.");
	} else if (a.kind === "mcq") {
		parts.push(speakable(a.statement_md, 300));
		parts.push("Pick one of the answers on your screen.");
	} else parts.push(speakable(a.statement_md));
	return parts.join(" ").replace(/\s+/g, " ").trim();
}

/** The question said again: on its own, without the thanks or the round's intro; "Sure." first when it was asked for */
export function againLine(a: Ask, asked = false): string {
	const q = askLine(a, { position: 0, previousRound: a.round });
	return asked ? `Sure. ${q}` : q;
}

// "Can you repeat the question?", "Sorry, could you say that again?", "I didn't catch that": never "I didn't get any
// feedback" or "we had to repeat the sprint", which are answers
const REPEAT =
	/\b(?:(?:can|could|would) you (?:please )?(?:repeat|say (?:that|it) again|ask (?:that|it) again)|repeat (?:the question|that|it|again|please|back|once)|say (?:that|it) again|come again|pardon|one more time|(?:didn'?t|did not|couldn'?t|could not) (?:catch|hear|get|understand) (?:that|it|you|the question|what you))\b/i;
const ONLY = /^(?:sorry|pardon|what|huh|come again|repeat)\W*$/i;

/** An "answer" that only asks to hear the question again: the room says the question again instead of sending it */
export function asksToRepeat(text: string): boolean {
	const t = text.trim();
	return Boolean(t) && words(t) <= 12 && (REPEAT.test(t) || ONLY.test(t));
}

export function closing(first: string): string {
	return `That's the end of the interview${first ? `, ${first}` : ""}. Thank you for your time. Your report is ready.`;
}
