/**
 * What the interviewer says, and when an answer is over, for the interview room (room.tsx, docs/assessment/ai-interviewer.md).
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
};

const MODE_LINE: Record<string, string> = {
	resume: "I've gone through your resume, and every question today comes from it.",
	hr: "This is an HR round.",
	jd: "I've read the job description, and we'll go through what it asks for.",
	opportunity: "We'll go through this opportunity's selection round.",
};

/** The DSA round as chosen: its problems, the minutes for each, and whether each is explained after */
export interface CodingRound {
	problems: number;
	minutes: number;
	explain: boolean;
	/** can hints be asked for (the model writes them) */
	hints?: boolean;
}

export interface Ask {
	kind: "item" | "mcq" | "written" | "practical";
	round: string;
	lead_in: string | null;
	statement_md: string;
	follow_up?: string | null;
	following: boolean;
	/** A hands-on task: its title, and `code` when it is answered in the room's own editor */
	title?: string;
	software?: string;
	/** A DSA problem: which one of the round, the minutes it has, and the seconds left of them (coming back to it) */
	problem?: number;
	minutes?: number;
	left_s?: number;
}

/** A timed problem's time, said when it is put: all of it, or what's left when the student comes back to it */
function timeLine(minutes: number, left_s?: number): string {
	if (left_s === undefined || left_s >= minutes * 60 - 30) return `You have ${minutes} minutes.`;
	if (left_s < 60) return "You have less than a minute left.";
	const m = Math.round(left_s / 60);
	return `You have about ${m} ${m === 1 ? "minute" : "minutes"} left.`;
}

/** The opening, said once before the first question. */
export function greeting(first: string, total: number, mode: string, coding?: CodingRound): string {
	const hi = first ? `Hi ${first}, I'm ${NAME}.` : `Hi, I'm ${NAME}.`;
	if (mode === "dsa" && coding) {
		const n = coding.problems === 1 ? "one problem" : `${coding.problems} problems`;
		const after = coding.explain ? ` After ${coding.problems === 1 ? "it" : "each one"}, I'll ask you to walk me through your solution, out loud.` : "";
		const stuck = coding.hints ? " If you get stuck, ask me for a hint, out loud or with the button. Each one costs a little of that problem's score." : "";
		const each = coding.problems === 1 ? `${coding.minutes} minutes` : `${coding.minutes} minutes each`;
		return `${hi} I'll be your interviewer today. This is a coding round: ${n}, ${each}. You'll write your code in the editor on your screen, in C++ or Python.${after}${stuck} Let's begin.`;
	}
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
	if (a.kind === "practical" && a.software === "code") {
		// the problem is long and has its samples: it is named, and read on screen
		const name = speakable(a.title ?? "");
		parts.push(a.problem ? `Problem ${a.problem}${name ? `: ${name}` : ""}.` : `This one is hands-on${name ? `: ${name}` : ""}.`);
		parts.push("It's on your screen, with an editor beside it.");
		if (a.minutes) parts.push(timeLine(a.minutes, a.left_s));
		parts.push("Run the samples as often as you like, and submit when you're ready: your best submission counts.");
		if (!a.minutes) parts.push("Press I'm done when you've finished.");
	} else if (a.kind === "practical") {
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

// ---------------------------------------------------------------- while the student codes
// The microphone stays open on a coding problem, but nothing said is an answer: only these requests do anything, so
// thinking aloud is never taken for one. Each is short (at most 14 words) and says what it wants.

const HINT =
	/\b(?:hints?|clues?|(?:i'?m|i am) stuck|stuck here|help me|(?:can|could) you help|a nudge|point me in the right direction|(?:don'?t|do not) know (?:how|what) to do|(?:no idea|not sure) (?:how|where) to (?:start|begin))\b/i;
const NO_HINT = /\b(?:no|don'?t|do not|without)\s+(?:need\s+|want\s+)?(?:a\s+|any\s+)?(?:hints?|help)\b/i;
const TIME = /\b(?:how much time|how many minutes|how long (?:do i have|have i got|is left)|time (?:is )?left|time remaining|minutes left|what'?s the time)\b/i;

export type CodingRequest = "hint" | "time" | "repeat";

/** A request said while coding, or null for anything else (thinking aloud, muttering). A bare "what?" isn't one. */
export function codingRequest(text: string): CodingRequest | null {
	const t = text.trim();
	if (!t || words(t) > 14) return null;
	if (REPEAT.test(t)) return "repeat";
	if (TIME.test(t)) return "time";
	if (HINT.test(t) && !NO_HINT.test(t)) return "hint";
	return null;
}

const HINT_OPENING = ["Here's a hint.", "Here's another hint.", "Here's the last hint I can give."];

/** A hint, as Russell says it */
export const hintLine = (n: number, text: string) => `${HINT_OPENING[Math.min(n, 3) - 1]} ${text}`;
export const NO_MORE_HINTS = "I've given you all three hints for this one. Try the idea step by step on the sample, by hand.";
export const NO_HINTS = "I can't give hints in this session, sorry.";

/** "How much time do I have?": what's left of a timed problem, or how long the student has been on an untimed one */
export function timeLeftLine(left_s: number | null, elapsed_s: number): string {
	if (left_s === null) {
		const m = Math.max(1, Math.round(elapsed_s / 60));
		return `There's no hard limit on this one. You've been on it for about ${m} ${m === 1 ? "minute" : "minutes"}.`;
	}
	if (left_s <= 0) return "Your time is up.";
	if (left_s < 60) return "Less than a minute left.";
	const m = Math.round(left_s / 60);
	return m === 1 ? "About a minute left." : `About ${m} minutes left.`;
}

export function closing(first: string): string {
	return `That's the end of the interview${first ? `, ${first}` : ""}. Thank you for your time. Your report is ready.`;
}
