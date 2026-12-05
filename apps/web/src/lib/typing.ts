/**
 * How a written answer was entered (docs/assessment/mastery-checks.md, 2.7): the share of it that was pasted in, and the
 * steady typing speed. The server decides from these whether the answer counts (api/answers.py `pasted`); the
 * student is never blocked.
 */
import { useCallback, useRef } from "react";
import type { TypingSignals } from "@/lib/learn";

/** Gaps longer than this between keystrokes are pauses, not typing */
const PAUSE_MS = 2000;
/** Too little typing to judge a speed from */
const MIN_TYPED = 60;

export function useTypingSignals() {
	const pasted = useRef(0);
	const typed = useRef(0);
	const typingMs = useRef(0);
	const lastKey = useRef<number | null>(null);

	const onPaste = useCallback((e: React.ClipboardEvent) => {
		pasted.current += e.clipboardData.getData("text").length;
	}, []);
	/** Call from onChange with the length before and after: a one-character step is a keystroke */
	const onInput = useCallback((before: number, after: number) => {
		if (after - before !== 1) return;
		const now = performance.now();
		if (lastKey.current !== null && now - lastKey.current < PAUSE_MS) typingMs.current += now - lastKey.current;
		lastKey.current = now;
		typed.current += 1;
	}, []);
	const signals = useCallback((text: string): TypingSignals => {
		const length = Math.max(1, text.trim().length);
		const cps = typed.current >= MIN_TYPED && typingMs.current > 0 ? typed.current / (typingMs.current / 1000) : 0;
		return { paste_share: Math.min(1, pasted.current / length), cps: Math.round(cps * 10) / 10 };
	}, []);
	return { onPaste, onInput, signals };
}
