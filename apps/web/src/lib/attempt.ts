/**
 * Work sent to the grader and followed until it is graded: shared by the task page (pages/practice/question.tsx)
 * and the SQL case room (pages/case-room), so both grade the same way.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { learnApi, type AttemptView } from "@/lib/learn";

/** Asks for an attempt every 1.2 s until the grader has graded it. */
export function pollAttempt(id: number, timer: { current: number | null }, onUpdate: (a: AttemptView) => void, onError: (msg: string) => void) {
	learnApi
		.attempt(id)
		.then((a) => {
			onUpdate(a);
			if (a.status === "pending") timer.current = window.setTimeout(() => pollAttempt(id, timer, onUpdate, onError), 1200);
		})
		.catch((e: Error) => onError(e.message));
}

/**
 * `start(send, run)` sends work (a run on the samples or a full submit) and follows it. `afterSend` runs once the
 * grader has taken it (a check records its answer); `onGraded` once it is graded.
 */
export function useGraderAttempt({ afterSend, onGraded }: { afterSend?: (attemptId: number, run: boolean) => Promise<unknown>; onGraded?: (a: AttemptView, run: boolean) => void } = {}) {
	const [attempt, setAttempt] = useState<AttemptView | null>(null);
	const [error, setError] = useState<string | null>(null);
	const timer = useRef<number | null>(null);
	const hooks = useRef({ afterSend, onGraded });
	useEffect(() => {
		hooks.current = { afterSend, onGraded };
	});

	useEffect(
		() => () => {
			if (timer.current) window.clearTimeout(timer.current);
		},
		[],
	);

	const start = useCallback(async (send: () => Promise<{ attempt_id: number }>, run: boolean) => {
		if (timer.current) window.clearTimeout(timer.current);
		setError(null);
		setAttempt({ id: 0, status: "pending", stage: "sending", run });
		try {
			const { attempt_id } = await send();
			if (hooks.current.afterSend) await hooks.current.afterSend(attempt_id, run).catch(() => undefined); // the result still shows
			pollAttempt(
				attempt_id,
				timer,
				(a) => {
					setAttempt({ ...a, run: a.run ?? run }); // a run stays a run while it waits (the button that is busy, the words)
					if (a.status === "graded") hooks.current.onGraded?.(a, run);
				},
				setError,
			);
		} catch (e) {
			setAttempt(null);
			setError(e instanceof Error ? e.message : "Could not send it to the grader");
		}
	}, []);

	const clear = useCallback(() => {
		if (timer.current) window.clearTimeout(timer.current);
		setAttempt(null);
		setError(null);
	}, []);

	return { attempt, error, start, clear, busy: attempt?.status === "pending" };
}
