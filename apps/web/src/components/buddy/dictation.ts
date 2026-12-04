/**
 * Speaking a message to the buddy: the microphone turned into text inside this browser, with the same speech
 * models as Study Together's captions (pages/call/transcriber.ts: Silero VAD + Moonshine, from our own server).
 * No audio leaves the page; the words go into the message box, for the student to check and send.
 *
 * `onText(spoken)` gets everything said since the microphone was turned on: the finished sentences, then the one
 * still being spoken. The sentence in progress when the microphone is turned off still arrives (it is finished
 * first), unless `stop(true)` drops it, as sending the message does.
 */
import { useEffect, useRef, useState } from "react";
import { useTranscriber } from "@/pages/call/transcriber";

const join = (...parts: string[]) => parts.filter((p) => p.trim()).join(" ");

export function useDictation(onText: (spoken: string) => void) {
	const [on, setOn] = useState(false);
	const [track, setTrack] = useState<MediaStreamTrack>();
	const [problem, setProblem] = useState<string | null>(null);
	const said = useRef("");
	const dropLate = useRef(false);
	const write = useRef(onText);
	useEffect(() => {
		write.current = onText;
	});

	const { state, progress } = useTranscriber({
		track,
		enabled: on,
		now: () => performance.now(),
		onPartial: (text) => !dropLate.current && write.current(join(said.current, text)),
		onLine: (line) => {
			if (dropLate.current) return;
			said.current = join(said.current, line.text);
			write.current(said.current);
		},
	});

	// The microphone itself: asked for when turned on, released when turned off
	useEffect(() => {
		if (!on) return;
		let live = true;
		let stream: MediaStream | null = null;
		navigator.mediaDevices
			.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } })
			.then(
				(s) => {
					if (!live) return s.getTracks().forEach((t) => t.stop());
					stream = s;
					setTrack(s.getAudioTracks()[0]);
				},
				(e: unknown) => {
					if (!live) return;
					const denied = e instanceof DOMException && (e.name === "NotAllowedError" || e.name === "SecurityError");
					setProblem(denied ? "Allow the microphone for this site to speak your message." : "No microphone was found.");
					setOn(false);
				},
			);
		return () => {
			live = false;
			stream?.getTracks().forEach((t) => t.stop());
			setTrack(undefined);
		};
	}, [on]);

	const supported = typeof navigator !== "undefined" && !!navigator.mediaDevices?.getUserMedia && typeof AudioWorkletNode !== "undefined";
	return {
		supported,
		on,
		/** "loading" while the speech models download (the first time only), with `progress` 0..1 */
		state: state === "error" ? "error" : on ? (state === "listening" || state === "slow" ? "listening" : "loading") : "off",
		progress,
		problem: problem ?? (state === "error" ? "Speech input couldn’t start: the speech model didn’t load. Try again in a moment." : null),
		start() {
			said.current = "";
			dropLate.current = false;
			setProblem(null);
			setOn(true);
		},
		/** Turn the microphone off; `drop` also discards the sentence still being finished (the message was sent) */
		stop(drop = false) {
			dropLate.current = drop;
			setOn(false);
		},
	};
}
