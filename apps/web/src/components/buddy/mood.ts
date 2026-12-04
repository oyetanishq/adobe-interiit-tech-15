/**
 * The buddy's liveness: which pose it shows, worked out from what is happening in the chat, plus short
 * reactions to a click or to a decision on a plan change. Calm on purpose: a pose only changes when
 * something happens, and a reaction lasts a moment before the buddy goes back to what it was doing.
 * Shared by the My Buddy page and the floating buddy (./drawer). The motion itself is CSS (styles/buddy.css).
 */
import { useCallback, useEffect, useRef, useState } from "react";
import type { Pose } from "@/lib/buddy";
import type { Feeling } from "@/lib/learn";
import type { BuddyChat } from "./use-chat";

/** How long a reaction stays before the buddy goes back to its pose. */
const REACTION_MS = 2600;
/** A reply longer than this, still arriving, gets the explaining pose. */
const LONG_REPLY = 280;

/** What a click gets, in turn, so two clicks in a row never give the same one. */
const POKES: { pose: Pose; line: string }[] = [
	{ pose: "curious", line: "Hi! Anything on your mind?" },
	{ pose: "welcoming", line: "I’m here when you need me." },
	{ pose: "encouraging", line: "One step at a time. You’ve got this." },
	{ pose: "explaining", line: "Ask me about your plan, a topic or your week." },
];

/**
 * How the buddy answers a feeling (api/feelings.py): with care rather than a copy of it, from the watercolour
 * poses every animal has. Sad gets the gentle, hand-on-heart one; stressed and tired, eyes closed and calm.
 */
const FEELING: Record<Exclude<Feeling, "neutral">, { pose: Pose; line: string }> = {
	sad: { pose: "calm-reflective", line: "I’m here with you." },
	stressed: { pose: "calm-resting", line: "Let’s take a breath. One step at a time." },
	tired: { pose: "calm-resting", line: "Rest counts too." },
	frustrated: { pose: "calm-determined", line: "We’ll figure this out together." },
	confused: { pose: "thinking", line: "Let’s untangle it together." },
	happy: { pose: "calm-pleased", line: "That’s great to hear!" },
};

/** Sent on window when the student accepts or turns down a change the buddy prepared (./chat Decision). */
export const DECIDED = "buddy-decided";

type Reaction = { pose: Pose; line: string };

/**
 * The pose to show and the line to say. `base` is the pose when nothing is happening; `line` its words.
 * Order: a reaction, the student typing, waiting for the reply, how the student feels (until their next message),
 * a long reply arriving, then `base`.
 */
export function useBuddyMood(chat: BuddyChat, base: Pose, line: string) {
	const [reaction, setReaction] = useState<Reaction | null>(null);
	const timer = useRef<number | undefined>(undefined);
	const next = useRef(0);

	const react = useCallback((value: Reaction) => {
		window.clearTimeout(timer.current);
		setReaction(value);
		timer.current = window.setTimeout(() => setReaction(null), REACTION_MS);
	}, []);
	useEffect(() => () => window.clearTimeout(timer.current), []);

	useEffect(() => {
		const onDecided = (e: Event) => {
			const accepted = (e as CustomEvent<{ accepted: boolean }>).detail.accepted;
			react(accepted ? { pose: "celebrating", line: "Done! Your plan is updated." } : { pose: "encouraging", line: "No problem, we’ll keep your plan as it is." });
		};
		window.addEventListener(DECIDED, onDecided);
		return () => window.removeEventListener(DECIDED, onDecided);
	}, [react]);

	const poke = useCallback(() => {
		react(POKES[next.current % POKES.length]);
		next.current += 1;
	}, [react]);

	const last = chat.items[chat.items.length - 1];
	const arriving = last?.role === "assistant" && last.streaming;
	let pose: Pose = base;
	let said = line;
	const waiting = chat.busy && !(arriving && last.content.trim());
	const felt = chat.feeling ? FEELING[chat.feeling] : null;
	if (reaction) [pose, said] = [reaction.pose, reaction.line];
	else if (chat.typing) [pose, said] = ["curious", "I’m listening…"];
	else if (waiting && !felt) [pose, said] = ["thinking", "Let’s check the details."];
	else if (felt) [pose, said] = [felt.pose, felt.line];
	else if (arriving && last.content.length > LONG_REPLY) [pose, said] = ["explaining", "Here’s what I found."];
	else if (chat.busy) [pose, said] = ["thinking", "Let’s check the details."];
	return { pose, line: said, poke, reacting: reaction !== null };
}
