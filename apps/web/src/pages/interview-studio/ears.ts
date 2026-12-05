/**
 * The student's side of the interview room (room.tsx): the microphone turned into text inside this browser, with the
 * same models as Study Together's captions (pages/call/speech.worker.ts: Silero VAD finds the speech, Moonshine
 * writes it). No audio leaves the page.
 *
 * Unlike a call, the room decides when the microphone is heard at all: `open` (the student's turn) and `close` (the
 * interviewer speaks, an answer is being marked). While closed, no audio reaches the speech detector, so the
 * interviewer's voice coming back through the speakers can't become part of an answer; opening starts from a clean
 * slate (`reset`), so nothing heard before counts either.
 *
 * `talking` (a person started or stopped talking) comes as soon as the detector knows, before the words are
 * written; `settle` waits until every word said so far is written, so an answer is sent whole.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { cleanText } from "@/pages/call/caption-text";
import { captureGraph } from "@/pages/call/transcriber";

export type EarsState = "loading" | "ready" | "error";

interface Handlers {
	onFinal: (text: string) => void;
	onPartial: (text: string) => void;
	onTalking: (talking: boolean) => void;
}

export function useEars(track: MediaStreamTrack | undefined, handlers: Handlers) {
	const [state, setState] = useState<EarsState>("loading");
	const [progress, setProgress] = useState(0);
	const [slow, setSlow] = useState(false);
	const worker = useRef<Worker | null>(null);
	const gate = useRef(false);
	const ready = useRef(false);
	const marks = useRef(new Map<number, () => void>());
	const nextMark = useRef(1);
	const on = useRef(handlers);
	useEffect(() => {
		on.current = handlers;
	});

	// The worker and its models: loaded as soon as the room opens, while the student sets up
	useEffect(() => {
		const w = new Worker(new URL("../call/speech.worker.ts", import.meta.url), { type: "module" });
		worker.current = w;
		w.onmessage = (e: MessageEvent) => {
			const m = e.data as { type: string; value?: number | boolean; text?: string; id?: number; ms?: number };
			if (m.type === "progress") setProgress(Number(m.value ?? 0));
			else if (m.type === "ready") {
				ready.current = true;
				setProgress(1);
				setState("ready");
			} else if (m.type === "error") setState("error");
			else if (m.type === "talking") on.current.onTalking(Boolean(m.value));
			else if (m.type === "partial") {
				const text = cleanText(m.text ?? "");
				if (text && gate.current) on.current.onPartial(text);
			} else if (m.type === "final") {
				const text = cleanText(m.text ?? "");
				if (text) on.current.onFinal(text);
				setSlow(false);
			} else if (m.type === "behind") setSlow((m.ms ?? 0) > 4000);
			else if (m.type === "marked") {
				marks.current.get(m.id ?? 0)?.();
				marks.current.delete(m.id ?? 0);
			}
		};
		w.postMessage({ type: "load" });
		const pending = marks.current;
		return () => {
			w.terminate();
			worker.current = null;
			for (const done of pending.values()) done();
			pending.clear();
		};
	}, []);

	// The microphone, captured once the models are ready; frames go to the worker only while the gate is open
	useEffect(() => {
		if (state !== "ready" || !track) return;
		let stopped = false;
		let ctx: AudioContext | null = null;
		void (async () => {
			try {
				const graph = await captureGraph(track);
				ctx = graph.ctx;
				if (stopped) return void ctx.close();
				graph.node.port.onmessage = (e: MessageEvent<Float32Array>) => {
					if (gate.current) worker.current?.postMessage({ type: "audio", frame: e.data, at: performance.now() }, [e.data.buffer]);
				};
			} catch {
				if (!stopped) setState("error");
			}
		})();
		return () => {
			stopped = true;
			void ctx?.close().catch(() => {});
		};
	}, [state, track]);

	/** Resolves once everything posted before it has been dealt with (or the worker can't answer) */
	const mark = useCallback((before?: unknown) => {
		const w = worker.current;
		if (!w || !ready.current) return Promise.resolve();
		const id = nextMark.current++;
		return new Promise<void>((resolve) => {
			// a worker that failed mid-way never answers: go on with what was written by then
			const give = setTimeout(() => {
				marks.current.delete(id);
				resolve();
			}, 12000);
			marks.current.set(id, () => {
				clearTimeout(give);
				resolve();
			});
			if (before) w.postMessage(before);
			w.postMessage({ type: "mark", id });
		});
	}, []);

	/**
	 * The student's turn: hear the microphone, starting from nothing. Resolves once the worker has dropped what came
	 * before, so a sentence from an earlier answer still being written can be told from this one's: everything
	 * written after it is new.
	 */
	const open = useCallback(() => {
		if (gate.current) return Promise.resolve();
		gate.current = true;
		return mark({ type: "reset" });
	}, [mark]);

	/** Stop hearing it. What was already heard is still written (see `settle`). */
	const close = useCallback(() => {
		gate.current = false;
	}, []);

	/** Close, finish the sentence in progress, and resolve once every word heard is written */
	const settle = useCallback(() => {
		gate.current = false;
		return mark({ type: "flush" });
	}, [mark]);

	return { state, progress, slow, open, close, settle, isOpen: () => gate.current };
}
