/**
 * The interviewer's voice in the interview room (room.tsx): Phonon 31m (phonon-tts, Gradium, Apache 2.0) speaking as
 * Russell, generated inside this browser in a worker. The model and the voice come from our own server
 * (public/models, fetched at build time by scripts/fetch-speech-models.mjs), never from Hugging Face: no text or
 * audio leaves the page.
 *
 * `speak` streams the audio as it is generated (80 ms pieces) into Web Audio and resolves when the last piece has
 * finished playing, not when generation ends, so the room opens the microphone only once the voice has really
 * stopped. `stop` silences it at once (an interruption).
 */
import { useCallback, useEffect, useRef, useState } from "react";
import type { LoadProgress, ModelSpec, PhononTTS } from "phonon-tts";
import { NAME } from "./talk";

const MODEL: ModelSpec = {
	weights: { q8: "/models/phonon-31m-en/model.q8.gguf" },
	tokenizer: "/models/phonon-31m-en/tokenizer.json",
	config: "/models/phonon-31m-en/config.json",
	voices: { [NAME]: "/models/phonon-voices/russell.safetensors" },
	defaultVoice: NAME,
};
/** Audio collected before playback starts, so a device generating near real time doesn't stutter at the start */
const LEAD_S = 0.32;

export type VoiceState = "loading" | "ready" | "error";
export type Spoken = "done" | "stopped" | "silent";

let shared: Promise<PhononTTS> | null = null; // one model per page, whatever remounts

export function useInterviewerVoice() {
	const [state, setState] = useState<VoiceState>("loading");
	const [progress, setProgress] = useState(0);
	const [speaking, setSpeaking] = useState(false);
	const tts = useRef<PhononTTS | null>(null);
	const ctx = useRef<AudioContext | null>(null);
	const out = useRef<AnalyserNode | null>(null);
	const current = useRef<{ abort: AbortController; sources: AudioBufferSourceNode[]; finish: (r: Spoken) => void } | null>(null);

	// Load as soon as the room opens (the lobby shows the progress); the file sizes come with the first bytes
	useEffect(() => {
		let live = true;
		const sizes = new Map<string, [number, number]>();
		const onProgress = (p: LoadProgress) => {
			sizes.set(p.file, [p.loaded, p.total ?? p.loaded]);
			const [got, all] = [...sizes.values()].reduce(([a, b], [x, y]) => [a + x, b + y], [0, 0]);
			if (live) setProgress(all ? got / all : 0);
		};
		shared ??= import("phonon-tts").then(({ PhononTTS }) => PhononTTS.load({ lang: "en", model: MODEL, voices: [NAME], onProgress }));
		shared.then(
			(t) => {
				tts.current = t;
				if (live) {
					setProgress(1);
					setState("ready");
				}
			},
			() => {
				shared = null;
				if (live) setState("error");
			},
		);
		return () => {
			live = false;
			current.current?.abort.abort();
			void ctx.current?.close().catch(() => {});
			ctx.current = null;
		};
	}, []);

	/** Call from a click: browsers start audio only after the person has done something on the page */
	const unlock = useCallback(() => {
		if (!ctx.current) {
			const c = new AudioContext();
			const a = c.createAnalyser();
			a.fftSize = 512;
			a.connect(c.destination);
			ctx.current = c;
			out.current = a;
		}
		if (ctx.current.state === "suspended") void ctx.current.resume().catch(() => {});
	}, []);

	const stop = useCallback(() => {
		const c = current.current;
		if (!c) return;
		c.abort.abort();
		for (const s of c.sources) {
			try {
				s.stop();
			} catch {
				/* not started yet */
			}
		}
		c.finish("stopped");
	}, []);

	const speak = useCallback(
		(text: string): Promise<Spoken> => {
			stop();
			const model = tts.current;
			const c = ctx.current;
			const analyser = out.current;
			if (!model || !c || !analyser || !text.trim()) return Promise.resolve("silent");
			return new Promise<Spoken>((resolve) => {
				const abort = new AbortController();
				const sources: AudioBufferSourceNode[] = [];
				let settled = false;
				const finish = (r: Spoken) => {
					if (settled) return;
					settled = true;
					if (current.current?.abort === abort) current.current = null;
					setSpeaking(false);
					resolve(r);
				};
				current.current = { abort, sources, finish };
				setSpeaking(true);
				(async () => {
					let t = 0; // when the next piece starts, on the context's clock (0: not started)
					let done = false; // everything has been generated
					let pending: Float32Array[] = [];
					let pendingS = 0;
					const play = (pcm: Float32Array) => {
						const buffer = c.createBuffer(1, pcm.length, model.sampleRate); // played at the context's rate
						buffer.getChannelData(0).set(pcm);
						const src = c.createBufferSource();
						src.buffer = buffer;
						src.connect(analyser);
						t = Math.max(t, c.currentTime + 0.02);
						src.start(t);
						t += buffer.duration;
						sources.push(src);
						src.onended = () => {
							sources.splice(sources.indexOf(src), 1);
							// the last piece ended and nothing more is coming
							if (!sources.length && done) finish("done");
						};
					};
					try {
						for await (const pcm of model.stream(text, { voice: NAME, signal: abort.signal })) {
							if (abort.signal.aborted) return;
							if (t === 0) {
								pending.push(pcm);
								pendingS += pcm.length / model.sampleRate;
								if (pendingS < LEAD_S) continue;
								pending.forEach(play);
								pending = [];
							} else play(pcm);
						}
						pending.forEach(play);
					} catch {
						if (abort.signal.aborted) return;
					}
					done = true;
					if (!sources.length) finish(abort.signal.aborted ? "stopped" : t === 0 ? "silent" : "done");
				})();
			});
		},
		[stop],
	);

	/** How loud the voice is right now, 0..1, for the speaking ring (read every animation frame) */
	const level = useCallback(() => {
		const a = out.current;
		if (!a) return 0;
		const buf = new Float32Array(a.fftSize);
		a.getFloatTimeDomainData(buf);
		let sum = 0;
		for (const v of buf) sum += v * v;
		return Math.min(1, Math.sqrt(sum / buf.length) * 4);
	}, []);

	return { state, progress, speaking, unlock, speak, stop, level };
}
