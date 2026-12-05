/**
 * Captions and the transcript for Study Together (docs/community/circle-video-calls.md): this browser turns its own
 * microphone into text, and nothing else. No audio leaves the page; only the text does.
 *
 * mic track → AudioContext at 16 kHz (the browser resamples) → AudioWorklet (public/audio/pcm-capture.js, 32 ms
 * frames) → speech.worker.ts (Silero VAD + segmenter.ts + Moonshine) → onPartial (live caption while someone talks)
 * and onLine (a finished utterance, for the transcript).
 */
import { useEffect, useRef, useState } from "react";
import { cleanText } from "./caption-text";

export type TranscriberState = "off" | "loading" | "listening" | "slow" | "error";

export interface Line {
	start_ms: number; // on the session's clock: ms since the call started
	end_ms: number;
	text: string;
}

const RATE = 16000;

/** A 16 kHz context, where the browser does the resampling properly. Firefox can't feed a microphone at another
 * rate into one ("different sample-rate"), so there it's the device's rate, and the worklet resamples. */
export async function captureGraph(track: MediaStreamTrack) {
	let ctx = new AudioContext({ sampleRate: RATE });
	let source: MediaStreamAudioSourceNode;
	try {
		source = ctx.createMediaStreamSource(new MediaStream([track]));
	} catch {
		void ctx.close();
		ctx = new AudioContext();
		source = ctx.createMediaStreamSource(new MediaStream([track]));
	}
	await ctx.audioWorklet.addModule("/audio/pcm-capture.js");
	const node = new AudioWorkletNode(ctx, "pcm-capture", { processorOptions: { targetRate: RATE } });
	const sink = ctx.createGain();
	sink.gain.value = 0; // keeps the graph running without playing your own voice back
	source.connect(node);
	node.connect(sink).connect(ctx.destination);
	if (ctx.state === "suspended") await ctx.resume().catch(() => {});
	return { ctx, node };
}

/**
 * Transcribe `track` while `enabled`. `now()` gives the session clock in ms (server time minus the call's start), so
 * lines from different people line up.
 */
export function useTranscriber({ track, enabled, now, onLine, onPartial }: { track: MediaStreamTrack | undefined; enabled: boolean; now: () => number; onLine: (l: Line) => void; onPartial: (text: string) => void }) {
	const [state, setState] = useState<TranscriberState>("off");
	const [progress, setProgress] = useState(0);
	const worker = useRef<Worker | null>(null);
	const ready = useRef<Promise<void> | null>(null);
	const handlers = useRef({ onLine, onPartial, now });
	useEffect(() => {
		handlers.current = { onLine, onPartial, now };
	});

	// The worker and the models: loaded once, the first time captions are wanted
	useEffect(() => {
		if (!enabled || worker.current) return;
		const w = new Worker(new URL("./speech.worker.ts", import.meta.url), { type: "module" });
		worker.current = w;
		setState("loading");
		let behindSince = 0;
		ready.current = new Promise((resolve, reject) => {
			w.onmessage = (e: MessageEvent) => {
				const m = e.data as { type: string; value?: number; text?: string; start_ms?: number; end_ms?: number; ms?: number; message?: string };
				if (m.type === "progress") setProgress(m.value ?? 0);
				else if (m.type === "ready") resolve();
				else if (m.type === "partial") {
					const text = cleanText(m.text ?? "");
					if (text) handlers.current.onPartial(text);
				} else if (m.type === "final") {
					const text = cleanText(m.text ?? "");
					if (text) handlers.current.onLine({ start_ms: m.start_ms ?? 0, end_ms: Math.max(m.end_ms ?? 0, m.start_ms ?? 0), text });
					if (behindSince && Date.now() - behindSince > 3000) {
						behindSince = 0;
						setState((s) => (s === "slow" ? "listening" : s));
					}
				} else if (m.type === "behind") {
					behindSince = Date.now();
					if ((m.ms ?? 0) > 8000) setState("slow");
				} else if (m.type === "error") {
					reject(new Error(m.message));
					setState("error");
				}
			};
		});
		w.postMessage({ type: "load" });
		ready.current.catch(() => setState("error"));
	}, [enabled]);

	useEffect(
		() => () => {
			worker.current?.terminate();
			worker.current = null;
		},
		[],
	);

	// The microphone: captured only while enabled and there is a track
	useEffect(() => {
		if (!enabled || !track || !ready.current) return;
		let stopped = false;
		let ctx: AudioContext | null = null;
		(async () => {
			try {
				await ready.current;
				if (stopped) return;
				const graph = await captureGraph(track);
				ctx = graph.ctx;
				if (stopped) return void ctx.close();
				graph.node.port.onmessage = (e: MessageEvent<Float32Array>) => worker.current?.postMessage({ type: "audio", frame: e.data, at: handlers.current.now() }, [e.data.buffer]);
				setState("listening");
			} catch {
				if (!stopped) setState("error");
			}
		})();
		return () => {
			stopped = true;
			worker.current?.postMessage({ type: "flush" }); // finish the sentence in progress (mute, captions off)
			void ctx?.close().catch(() => {});
		};
	}, [enabled, track]);

	// Off while not wanted (a failure to load stays visible)
	return { state: enabled || state === "error" ? state : "off", progress };
}
