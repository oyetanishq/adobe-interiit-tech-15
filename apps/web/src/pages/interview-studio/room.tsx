/**
 * The interview room (docs/assessment/ai-interviewer.md): a full-window video call with the interviewer, Russell. Loaded only
 * when opened (React.lazy), so the rest of the app doesn't carry the speech models.
 *
 * 1. The lobby: camera and microphone, headphones or not, and the voice and speech models loading.
 * 2. The call. Russell says each question (Phonon, in this browser: voice.ts); the student answers out loud and the
 *    microphone is written down as they speak (Silero VAD + Moonshine, in this browser: ears.ts); a long enough
 *    pause sends the answer (talk.ts `patience`), which the server marks as before. Multiple-choice and hands-on
 *    questions are answered on screen. A coding problem (the DSA round, a JD's code task) is solved in an editor in
 *    the room (coding.tsx): the problem and the editor take the window, and the call shrinks to a strip beside them.
 *    A DSA problem is timed: the clock counts down, Russell says when five minutes and one minute are left, and
 *    at the end what was written is submitted and the problem closes. While the student codes the microphone stays
 *    open, but nothing said is an answer: only a request does anything (talk.ts `codingRequest`): a hint (written
 *    by the model for the code as it stands, and costing part of the problem's score), the time left, or the
 *    problem again.
 * 3. The end: Russell closes, and the report opens.
 *
 * Turns never overlap. While Russell speaks the microphone is closed, so his voice from the speakers is never heard
 * as an answer (with headphones, speaking interrupts him instead); while an answer is marked it is closed too. Only
 * one tab holds an interview's room: opening it in another moves it there.
 *
 * The camera is shown only to the student: nothing is recorded, and no audio or video leaves the page. The server
 * gets the written answer, as it did when typed.
 */
import { type CSSProperties, useCallback, useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router";
import { ArrowLeft, Headphones, Mic, MicOff, PhoneOff, RotateCcw, SkipForward, Video, VideoOff } from "lucide-react";
import { ThinkingOrb } from "thinking-orbs";
import { Markdown } from "@/components/markdown";
import { OptionText } from "@/components/option-text";
import { type AnswerSignals, type Current, interviewApi, type InterviewView } from "@/lib/interview";
import { useIsolatedDocument } from "@/lib/isolation";
import { useTypingSignals } from "@/lib/typing";
import { useAuthStore } from "@/store/auth";
import { CodingPad, type PadHandle, SubmittedCode } from "./coding";
import { useEars } from "./ears";
import {
	type Ask,
	againLine,
	askLine,
	asksToRepeat,
	closing,
	codingRequest,
	COUNTDOWN_MS,
	greeting,
	hintLine,
	MIN_WORDS,
	NAME,
	NO_HINTS,
	NO_MORE_HINTS,
	patience,
	TAIL_MS,
	timeLeftLine,
	words,
} from "./talk";
import { useInterviewerVoice } from "./voice";
import "./room.css";

type Phase = "speaking" | "listening" | "sending" | "waiting" | "closing";
type Hear = { onFinal: (t: string) => void; onPartial: (t: string) => void; onTalking: (v: boolean) => void };
const DEAF: Hear = { onFinal: () => {}, onPartial: () => {}, onTalking: () => {} };

const SAVED = "kibo.interview.room";
const two = (n: number) => String(n).padStart(2, "0");
const clock = (s: number) => `${two(Math.floor(s / 60))}:${two(s % 60)}`;
const reportUrl = (sid: number) => `/interview-studio/${sid}`;
const message = (e: unknown) => (e instanceof Error ? e.message : "Something went wrong");
const answeredOnScreen = (c: Current) => c.kind === "mcq" || c.kind === "practical";
/** A task solved in the room's own editor (C++ or Python); SQL and notebooks open in a tab */
const codedHere = (c: Current | undefined) => c?.kind === "practical" && c.shown.software === "code";
/** A timed problem's time limit in seconds, else null */
const limitOf = (c: Current | undefined) => (c?.kind === "practical" && c.shown.timed && c.shown.time_s ? c.shown.time_s : null);
/** The current question as talk.ts puts it into words */
const askOf = (c: Current): Ask => ({
	kind: c.kind,
	round: c.shown.round,
	lead_in: c.shown.lead_in,
	statement_md: c.shown.statement_md,
	follow_up: c.follow_up,
	following: c.status === "follow_up",
	title: c.shown.title,
	software: c.shown.software,
	problem: c.shown.problem,
	minutes: limitOf(c) ? Math.round((limitOf(c) ?? 0) / 60) : undefined,
	left_s: limitOf(c) ? (limitOf(c) ?? 0) - (Date.now() - new Date(c.opened_at).getTime()) / 1000 : undefined,
});
/** A problem's statement without its own first heading when that is the title (the room shows the title above it) */
const withoutTitle = (md: string, title: string) => md.replace(/^#{1,3}\s+(.+)\n+/, (all, h: string) => (h.trim() === title.trim() ? "" : all));

interface Prefs {
	camId: string;
	micId: string;
	headphones: boolean;
	camera: boolean;
}

function savedPrefs(): Prefs {
	const base = { camId: "", micId: "", headphones: false, camera: true };
	try {
		return { ...base, ...JSON.parse(localStorage.getItem(SAVED) ?? "{}") };
	} catch {
		return base;
	}
}

export default function InterviewRoom() {
	const { sessionId = "" } = useParams();
	const sid = Number(sessionId);
	useIsolatedDocument();
	const [view, setView] = useState<InterviewView | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [joined, setJoined] = useState(false);
	const [prefs, setPrefs] = useState<Prefs>(savedPrefs);
	const media = useLocalMedia(prefs.camId, prefs.micId, prefs.camera);
	const voice = useInterviewerVoice();
	// what the microphone hears goes to the call once it starts (the models load in the lobby)
	const hear = useRef<Hear>(DEAF);
	const ears = useEars(media.mic, {
		onFinal: (t) => hear.current.onFinal(t),
		onPartial: (t) => hear.current.onPartial(t),
		onTalking: (v) => hear.current.onTalking(v),
	});
	const bindEars = useCallback((h: Hear) => {
		hear.current = h;
	}, []);
	const tab = useOnlyTab(sid);

	useEffect(() => {
		interviewApi.get(sid).then(
			(v) => {
				// the room is for an interview in progress: anything else is the interview's own page
				if (v.status !== "running") window.location.replace(reportUrl(sid));
				else setView(v);
			},
			(e: unknown) => setError(message(e)),
		);
	}, [sid]);

	useEffect(() => {
		document.title = `Interview with ${NAME} · Interview Studio`;
	}, []);

	useEffect(() => {
		localStorage.setItem(SAVED, JSON.stringify(prefs));
	}, [prefs]);

	if (tab.elsewhere)
		return (
			<div className="iv-room iv-room-center">
				<section className="iv-left">
					<h1>This interview is open in another tab</h1>
					<p className="iv-muted">Only one tab can hold the call, so you never hear {NAME} twice.</p>
					<button type="button" className="iv-btn primary" onClick={() => tab.claim()}>
						Use it here
					</button>
				</section>
			</div>
		);

	if (joined && view)
		return <Call view={view} setView={setView} prefs={prefs} setPrefs={setPrefs} media={media} voice={voice} ears={ears} bindEars={bindEars} />;

	return (
		<div className="iv-room">
			<header className="iv-room-top">
				<Link to="/interview-studio" className="iv-back" reloadDocument>
					<ArrowLeft size={15} /> Interview Studio
				</Link>
			</header>
			<main className="iv-lobby">
				<Lobby
					view={view}
					error={error}
					prefs={prefs}
					setPrefs={setPrefs}
					media={media}
					voice={voice}
					ears={ears}
					onJoin={() => {
						voice.unlock(); // in the click: browsers play audio only after one
						setJoined(true);
					}}
				/>
			</main>
		</div>
	);
}

// ---------------------------------------------------------------- camera, microphone, one tab

type Media = ReturnType<typeof useLocalMedia>;

/** The camera and microphone, asked for once in the lobby and kept for the call. Never recorded or sent. */
function useLocalMedia(camId: string, micId: string, camera: boolean) {
	const [stream, setStream] = useState<MediaStream | null>(null);
	const [problem, setProblem] = useState<string | null>(null);
	const [devices, setDevices] = useState<MediaDeviceInfo[]>([]);
	const supported = typeof navigator !== "undefined" && Boolean(navigator.mediaDevices?.getUserMedia);

	useEffect(() => {
		if (!supported) return;
		let live = true;
		let got: MediaStream | null = null;
		const audio = { deviceId: micId ? { exact: micId } : undefined, echoCancellation: true, noiseSuppression: true, autoGainControl: true };
		const video = { deviceId: camId ? { exact: camId } : undefined, width: { ideal: 1280 }, height: { ideal: 720 } };
		const keep = (s: MediaStream) => {
			if (!live) return s.getTracks().forEach((t) => t.stop());
			got = s;
			setStream(s);
			void navigator.mediaDevices.enumerateDevices().then((d) => live && setDevices(d));
		};
		const why = (e: unknown) =>
			e instanceof DOMException && (e.name === "NotAllowedError" || e.name === "SecurityError")
				? "Your browser blocked the microphone. Allow it in the address bar to answer out loud, or type your answers."
				: e instanceof DOMException && e.name === "NotReadableError"
					? "Your microphone or camera is in use by another app. Close it there, then reload."
					: "No microphone was found. You can type your answers.";
		navigator.mediaDevices
			.getUserMedia({ audio, video })
			.then(keep)
			// no camera (or it was refused): the interview works without one
			.catch(() => navigator.mediaDevices.getUserMedia({ audio }).then(keep))
			.then(
				() => live && setProblem(null),
				(e: unknown) => live && setProblem(why(e)),
			);
		return () => {
			live = false;
			got?.getTracks().forEach((t) => t.stop());
			setStream(null);
		};
	}, [camId, micId, supported]);

	// camera off: the track goes dark (and the camera's light out) without asking for it again
	useEffect(() => {
		for (const t of stream?.getVideoTracks() ?? []) t.enabled = camera;
	}, [stream, camera]);

	return {
		stream,
		problem: supported ? problem : "This browser can't use a microphone here. You can type your answers.",
		mic: stream?.getAudioTracks()[0],
		cam: stream?.getVideoTracks()[0],
		cams: devices.filter((d) => d.kind === "videoinput" && d.deviceId),
		mics: devices.filter((d) => d.kind === "audioinput" && d.deviceId),
	};
}

/** The newest tab to open an interview's room holds it; the others step aside, so two Russells never talk at once */
function useOnlyTab(sid: number) {
	const [elsewhere, setElsewhere] = useState(false);
	const channel = useRef<BroadcastChannel | null>(null);
	useEffect(() => {
		if (typeof BroadcastChannel === "undefined") return;
		const c = new BroadcastChannel(`kibo.interview.room.${sid}`);
		channel.current = c;
		c.onmessage = (e) => {
			if (e.data === "here") setElsewhere(true);
		};
		c.postMessage("here");
		return () => c.close();
	}, [sid]);
	return {
		elsewhere,
		claim: () => {
			channel.current?.postMessage("here");
			window.location.reload(); // start clean: the call here was stopped when it moved
		},
	};
}

/** A microphone level meter: sets `--level` (0..1) on the element every frame, without re-rendering */
function useMeter(track: MediaStreamTrack | undefined) {
	const el = useRef<HTMLSpanElement>(null);
	useEffect(() => {
		if (!track) return;
		const ctx = new AudioContext();
		const src = ctx.createMediaStreamSource(new MediaStream([track]));
		const a = ctx.createAnalyser();
		a.fftSize = 512;
		src.connect(a);
		const buf = new Float32Array(a.fftSize);
		let raf = 0;
		const tick = () => {
			a.getFloatTimeDomainData(buf);
			let sum = 0;
			for (const v of buf) sum += v * v;
			el.current?.style.setProperty("--level", String(Math.min(1, Math.sqrt(sum / buf.length) * 6)));
			raf = requestAnimationFrame(tick);
		};
		tick();
		return () => {
			cancelAnimationFrame(raf);
			void ctx.close().catch(() => {});
		};
	}, [track]);
	return el;
}

function SelfVideo({ track, off }: { track: MediaStreamTrack | undefined; off: boolean }) {
	const el = useRef<HTMLVideoElement>(null);
	useEffect(() => {
		if (el.current) el.current.srcObject = track && !off ? new MediaStream([track]) : null;
	}, [track, off]);
	if (!track || off) return <div className="iv-video-off">{track ? "Camera is off" : "No camera"}</div>;
	return <video ref={el} autoPlay muted playsInline className="iv-video" />;
}

// ---------------------------------------------------------------- the lobby

function Lobby({
	view,
	error,
	prefs,
	setPrefs,
	media,
	voice,
	ears,
	onJoin,
}: {
	view: InterviewView | null;
	error: string | null;
	prefs: Prefs;
	setPrefs: (p: Prefs) => void;
	media: Media;
	voice: ReturnType<typeof useInterviewerVoice>;
	ears: ReturnType<typeof useEars>;
	onJoin: () => void;
}) {
	const meter = useMeter(media.mic);
	const loading = voice.state === "loading" || (media.mic && ears.state === "loading");
	const progress = Math.round(((voice.state === "loading" ? voice.progress : 1) + (ears.state === "loading" ? ears.progress : 1)) * 50);
	const started = view?.turns?.some((t) => t.status === "answered" || t.status === "skipped");
	return (
		<section className="iv-prejoin">
			<div className="iv-preview">
				<SelfVideo track={media.cam} off={!prefs.camera} />
				{media.mic && (
					<span className="iv-level" ref={meter} aria-hidden>
						{[0, 1, 2, 3, 4].map((i) => (
							<i key={i} style={{ "--i": i } as CSSProperties} />
						))}
					</span>
				)}
				<div className="iv-preview-bar">
					<button type="button" className={`iv-round ${prefs.camera ? "" : "off"}`} onClick={() => setPrefs({ ...prefs, camera: !prefs.camera })} aria-label={prefs.camera ? "Turn camera off" : "Turn camera on"}>
						{prefs.camera ? <Video size={18} /> : <VideoOff size={18} />}
					</button>
				</div>
			</div>

			<div className="iv-prejoin-side">
				<p className="iv-eyebrow">Interview Studio{view?.track_label ? ` · ${view.track_label}` : ""}</p>
				<h1>{started ? `Back to your interview with ${NAME}` : `Your interview with ${NAME}`}</h1>
				<p className="iv-muted">
					{view ? `${view.total} questions.` : "Loading…"} {NAME} asks out loud; you answer out loud. When you’ve finished an answer, just pause: after a few seconds of quiet it is sent. Keep talking and
					it waits.
				</p>

				<div className="iv-devices">
					<label>
						<span>Camera</span>
						<select value={prefs.camId} onChange={(e) => setPrefs({ ...prefs, camId: e.target.value })}>
							<option value="">Default</option>
							{media.cams.map((d) => (
								<option key={d.deviceId} value={d.deviceId}>
									{d.label || "Camera"}
								</option>
							))}
						</select>
					</label>
					<label>
						<span>Microphone</span>
						<select value={prefs.micId} onChange={(e) => setPrefs({ ...prefs, micId: e.target.value })}>
							<option value="">Default</option>
							{media.mics.map((d) => (
								<option key={d.deviceId} value={d.deviceId}>
									{d.label || "Microphone"}
								</option>
							))}
						</select>
					</label>
				</div>

				<label className="iv-consent">
					<input type="checkbox" checked={prefs.headphones} onChange={(e) => setPrefs({ ...prefs, headphones: e.target.checked })} />
					<span>
						<b>
							<Headphones size={14} /> I’m wearing headphones
						</b>
						Then you can interrupt {NAME} by speaking. On speakers your microphone pauses while he talks, so his voice is never taken for yours; press Space to interrupt.
					</span>
				</label>

				<p className="iv-note">Your camera is shown only to you. Nothing is recorded: {NAME}’s voice and the speech to text run in this browser, and only your words are sent, as text.</p>

				{media.problem && <p className="iv-error">{media.problem}</p>}
				{voice.state === "error" && <p className="iv-error">{NAME}’s voice couldn’t load in this browser. The questions will be shown as text.</p>}
				{ears.state === "error" && <p className="iv-error">Speech to text couldn’t load in this browser. You can type your answers.</p>}
				{error && <p className="iv-error">{error}</p>}

				<div className="iv-prejoin-actions">
					<button type="button" className="iv-btn primary" disabled={!view || Boolean(loading)} onClick={onJoin}>
						{loading ? `Getting ready… ${progress}%` : started ? "Rejoin the interview" : "Join the interview"}
					</button>
					<Link className="iv-btn" to="/interview-studio" reloadDocument>
						Not now
					</Link>
				</div>
				{loading && <p className="iv-muted iv-small">The first time, the voice and speech models download (about 130 MB). After that they load from this browser.</p>}
			</div>
		</section>
	);
}

// ---------------------------------------------------------------- the call

function useElapsed(since: string | undefined) {
	const [s, setS] = useState(0);
	useEffect(() => {
		if (!since) return;
		const t0 = new Date(since).getTime();
		const tick = () => setS(Math.max(0, Math.floor((Date.now() - t0) / 1000)));
		tick();
		const id = setInterval(tick, 1000);
		return () => clearInterval(id);
	}, [since]);
	return s;
}

function Call({
	view,
	setView,
	prefs,
	setPrefs,
	media,
	voice,
	ears,
	bindEars,
}: {
	view: InterviewView;
	setView: (v: InterviewView) => void;
	prefs: Prefs;
	setPrefs: (p: Prefs) => void;
	media: Media;
	voice: ReturnType<typeof useInterviewerVoice>;
	ears: ReturnType<typeof useEars>;
	bindEars: (h: Hear) => void;
}) {
	const sid = view.id;
	const first = (useAuthStore((s) => s.user?.name) ?? "").split(" ")[0];
	const cur = view.current;
	const [phase, setPhaseState] = useState<Phase>("speaking");
	const [line, setLine] = useState(""); // what Russell says (or said) for this question
	const [answer, setAnswerState] = useState("");
	const [partial, setPartial] = useState("");
	const [talking, setTalking] = useState(false);
	const [countdown, setCountdown] = useState<number | null>(null);
	const [held, setHeld] = useState(false); // "wait, I'm not done": this answer is sent only by the button
	const [typedInto, setTypedInto] = useState(false); // shown; `edited` is the same, for the timer
	const [muted, setMuted] = useState(false);
	const [notice, setNotice] = useState<string | null>(null);
	const [hinting, setHinting] = useState(false); // a hint is being written
	const typing = useTypingSignals();
	const elapsed = useElapsed(cur?.opened_at);
	const pad = useRef<PadHandle | null>(null); // the coding pad's code, for a hint asked for out loud
	const hintingRef = useRef(false);
	const asideId = useRef(0);

	// read by the microphone's events and timers, which outlive a render
	const phaseRef = useRef<Phase>("speaking");
	const answerRef = useRef("");
	const run = useRef(0); // each question (or interruption) takes a new number; older async work stops
	const accepting = useRef(false); // words heard now belong to this answer
	const edited = useRef(false);
	const talkingRef = useRef(false);
	const silentSince = useRef<number | null>(null);
	const firstInput = useRef<number | null>(null);
	const shownAt = useRef(0);
	const spokenChars = useRef(0);
	const previousRound = useRef<string | null>(null);
	const viewRef = useRef(view);
	const mutedRef = useRef(false);
	const headphones = useRef(prefs.headphones);
	useEffect(() => {
		viewRef.current = view;
		headphones.current = prefs.headphones;
		mutedRef.current = muted;
	});

	const setPhase = (p: Phase) => {
		phaseRef.current = p;
		setPhaseState(p);
	};
	const setAnswer = (t: string) => {
		answerRef.current = t;
		setAnswerState(t);
	};
	const freshAnswer = () => {
		accepting.current = false;
		edited.current = false;
		setTypedInto(false);
		talkingRef.current = false;
		silentSince.current = null;
		firstInput.current = null;
		spokenChars.current = 0;
		setAnswer("");
		setPartial("");
		setTalking(false);
		setHeld(false);
		setCountdown(null);
	};

	/** Hear the student, once the echo of Russell's voice has died away (unless the microphone is open already) */
	const listen = async (token: number, delay: number) => {
		if (mutedRef.current || ears.state !== "ready") return;
		if (delay) await new Promise((r) => setTimeout(r, delay));
		if (token !== run.current) return;
		await ears.open();
		if (token === run.current) accepting.current = true;
	};

	/** After Russell has spoken: the student's turn, out loud or on screen */
	const yourTurn = (c: Current, token: number, keepAnswer = false) => {
		if (token !== run.current) return;
		if (answeredOnScreen(c)) {
			setPhase("waiting");
			// a coding problem: the microphone stays open, for requests only (a hint, the time, the problem again)
			if (codedHere(c)) void listen(token, ears.isOpen() ? 0 : TAIL_MS);
			return;
		}
		if (!keepAnswer) shownAt.current = performance.now();
		setPhase("listening");
		void listen(token, ears.isOpen() ? 0 : TAIL_MS);
	};

	/** Put the interview's current question (or finish), in Russell's voice */
	const present = async (v: InterviewView, how: { opening?: string; skipped?: boolean } = {}) => {
		const token = ++run.current;
		ears.close();
		freshAnswer();
		setNotice(null);
		if (v.status === "finished" || !v.current) {
			setPhase("closing");
			const bye = closing(first);
			setLine(bye);
			await voice.speak(bye);
			if (token === run.current) window.location.assign(reportUrl(sid));
			return;
		}
		const c = v.current;
		const say = askLine(askOf(c), { opening: how.opening, position: c.position, previousRound: previousRound.current, skipped: how.skipped });
		previousRound.current = c.shown.round;
		setLine(say);
		setPhase("speaking");
		// with headphones there is no echo: the microphone stays open, and speaking interrupts
		if (headphones.current && !answeredOnScreen(c)) void listen(token, 0);
		await voice.speak(say);
		yourTurn(c, token);
	};

	/**
	 * Say the question again (on its own, without the thanks before it). From the button, what was answered so far
	 * stays; when the student asked for it out loud ("can you repeat the question?"), the request is dropped and
	 * the answer starts again.
	 */
	const sayAgain = async (c: Current, asked: boolean) => {
		const token = ++run.current;
		setCountdown(null);
		setNotice(null);
		setPhase("speaking");
		await ears.settle(); // the sentence in progress is written into the answer first
		accepting.current = false;
		if (token !== run.current) return;
		if (asked) freshAnswer();
		const say = againLine(askOf(c), asked);
		setLine(say);
		await voice.speak(say);
		yourTurn(c, token, !asked);
	};
	const repeat = () => (cur ? sayAgain(cur, false) : undefined);

	/**
	 * Russell says something while the student works on screen (a hint, the time, a warning). The microphone closes
	 * while he speaks, as always, and opens again after if the student is still on the same problem; a newer aside
	 * cuts this one off and opens it itself.
	 */
	const aside = async (text: string) => {
		const token = run.current;
		const me = ++asideId.current;
		accepting.current = false;
		ears.close();
		setLine(text);
		await voice.speak(text);
		if (me !== asideId.current || token !== run.current || phaseRef.current !== "waiting") return;
		const c = viewRef.current.current;
		if (c && codedHere(c)) void listen(token, TAIL_MS);
	};

	/** A hint on the coding problem, for the code as it stands: written by the model, said by Russell, kept on screen */
	const askHint = async () => {
		const c = viewRef.current.current;
		if (!c || c.kind !== "practical" || hintingRef.current) return;
		if (!viewRef.current.llm) return void aside(NO_HINTS);
		if ((c.hints?.length ?? 0) >= (c.hint_costs?.length ?? 3)) return void aside(NO_MORE_HINTS);
		hintingRef.current = true;
		setHinting(true);
		setNotice(null);
		try {
			const v = await interviewApi.hint(sid, c.position, pad.current?.code() ?? "", pad.current?.language());
			if (viewRef.current.current?.position !== c.position) return; // the problem closed meanwhile
			setView(v);
			if (v.hint) void aside(hintLine(v.hint.n, v.hint.text));
		} catch (e) {
			if (viewRef.current.current?.position === c.position) setNotice(message(e));
		} finally {
			hintingRef.current = false;
			setHinting(false);
		}
	};

	/** Something said while coding: a request does what it asks; anything else (thinking aloud) is let go */
	const onRequest = (text: string) => {
		const c = viewRef.current.current;
		if (!c) return;
		const r = codingRequest(text);
		if (r === "hint") void askHint();
		else if (r === "repeat") void sayAgain(c, true);
		else if (r === "time") {
			const lim = limitOf(c);
			const el = (Date.now() - new Date(c.opened_at).getTime()) / 1000;
			void aside(timeLeftLine(lim !== null ? lim - el : null, el));
		}
	};

	/** Stop Russell mid-sentence: the student's turn starts now */
	const interrupt = () => {
		if (phaseRef.current === "speaking") voice.stop();
	};

	const signals = (): AnswerSignals => ({
		...typing.signals(answerRef.current),
		...(firstInput.current !== null ? { first_input_ms: Math.round(firstInput.current) } : {}),
		spoken_share: Math.min(1, spokenChars.current / Math.max(1, answerRef.current.length)),
	});

	/** Send the answer: wait for its last words to be written, then the server marks it */
	const send = async () => {
		const c = viewRef.current.current;
		if (!c || phaseRef.current !== "listening") return;
		const token = run.current;
		setPhase("sending");
		setCountdown(null);
		await ears.settle();
		if (token !== run.current) return;
		accepting.current = false;
		setPartial("");
		const text = answerRef.current.trim();
		if (asksToRepeat(text)) return void sayAgain(c, true);
		if (words(text) < MIN_WORDS) {
			setNotice("I didn’t catch enough of that. Say a little more, or type it.");
			return yourTurn(c, token, true);
		}
		try {
			const v = c.status === "follow_up" ? await interviewApi.followUp(sid, c.position, text) : await interviewApi.answer(sid, c.position, text, signals());
			setView(v);
			void present(v);
		} catch (e) {
			if (token !== run.current) return;
			setNotice(message(e));
			yourTurn(c, token, true);
		}
	};

	/** Pass a follow-up, or skip a question */
	const pass = async () => {
		const c = viewRef.current.current;
		if (!c) return;
		const token = ++run.current;
		voice.stop();
		ears.close();
		accepting.current = false;
		setPhase("sending");
		try {
			const v = c.status === "follow_up" ? await interviewApi.followUp(sid, c.position, null) : await interviewApi.skip(sid, c.position);
			setView(v);
			void present(v, { skipped: true });
		} catch (e) {
			if (token !== run.current) return;
			setNotice(message(e));
			yourTurn(c, token, true);
		}
	};

	const onScreen = async (fn: () => Promise<InterviewView>) => {
		const token = run.current;
		setPhase("sending");
		try {
			const v = await fn();
			if (token !== run.current) return;
			if (v.current?.position === viewRef.current.current?.position && v.status === "running" && v.task?.state !== "graded") {
				setView(v);
				setPhase("waiting");
				return v;
			}
			setView(v);
			void present(v);
			return v;
		} catch (e) {
			setNotice(message(e));
			setPhase("waiting");
		}
	};

	const leave = async () => {
		// what ending now costs (report.py `zero`, run.py `finish`): a coding task open now closes with its best
		// submission so far; a DSA round is scored out of every problem, so one not reached scores 0
		const v = viewRef.current;
		const onTask = codedHere(v.current) ? "The problem you’re on counts with its best submission so far. " : "";
		const rest = v.mode === "dsa" ? "Problems you haven’t reached score 0." : "Questions not reached are left out of your score.";
		if (!window.confirm(`End the interview now? ${onTask}${rest}`)) return;
		run.current++;
		voice.stop();
		ears.close();
		setPhase("sending");
		try {
			await interviewApi.finish(sid);
		} finally {
			window.location.assign(reportUrl(sid));
		}
	};

	// The microphone's events, for this call
	useEffect(() => {
		bindEars({
			onTalking: (v) => {
				talkingRef.current = v;
				setTalking(v);
				if (v) {
					silentSince.current = null;
					if (firstInput.current === null && accepting.current) firstInput.current = phaseRef.current === "speaking" ? 0 : performance.now() - shownAt.current;
					// with headphones, speaking over Russell interrupts him; the microphone is already open
					if (phaseRef.current === "speaking" && headphones.current && accepting.current) voice.stop();
				} else silentSince.current = performance.now();
			},
			onPartial: (t) => {
				if (accepting.current && phaseRef.current !== "waiting") setPartial(t);
			},
			onFinal: (t) => {
				if (!accepting.current) return;
				if (phaseRef.current === "waiting") {
					// working on screen: nothing said is an answer, but a coding problem takes requests
					const c = viewRef.current.current;
					if (c && codedHere(c)) onRequest(t);
					return;
				}
				spokenChars.current += t.length + 1;
				setAnswer([answerRef.current.trim(), t].filter(Boolean).join(" "));
				setPartial("");
			},
		});
	});

	// The end of an answer: a long enough pause after speech (talk.ts `patience`), shown as a countdown at the end
	useEffect(() => {
		if (phase !== "listening") return;
		const id = setInterval(() => {
			const since = silentSince.current;
			const need = patience(words(answerRef.current), edited.current || held || mutedRef.current);
			if (talkingRef.current || since === null || need === null) return setCountdown(null);
			const left = need - (performance.now() - since);
			if (left <= 0) {
				setCountdown(null);
				void send();
			} else setCountdown(left <= COUNTDOWN_MS ? left : null);
		}, 150);
		return () => clearInterval(id);
		// send reads refs only; restarting the timer on its identity would reset nothing useful
		// eslint-disable-next-line react-hooks/exhaustive-deps
	}, [phase, held]);

	// Start: the greeting and the first question (or, coming back, the question where it stopped). Leaving the page
	// stops everything; under StrictMode's second mount the first start is cancelled and the second goes on.
	const { stop: stopVoice } = voice;
	const { close: closeEars } = ears;
	useEffect(() => {
		const fresh = !view.turns?.some((t) => t.status === "answered" || t.status === "skipped") && view.current?.status === "open";
		const o = view.options;
		const coding = view.mode === "dsa" && o ? { problems: o.count, minutes: o.minutes, explain: o.explain, hints: Boolean(view.llm) } : undefined;
		const start = setTimeout(() => void present(view, { opening: fresh ? greeting(first, view.total ?? 0, view.mode, coding) : "Welcome back. Let's pick up where we left off." }), 0);
		const tokens = run;
		return () => {
			clearTimeout(start);
			tokens.current++;
			stopVoice();
			closeEars();
		};
		// once, on joining
		// eslint-disable-next-line react-hooks/exhaustive-deps
	}, []);

	// Space interrupts Russell (outside the answer box)
	useEffect(() => {
		const onKey = (e: KeyboardEvent) => {
			const el = e.target as HTMLElement | null;
			if (e.code !== "Space" || el?.closest("textarea, input, select, button")) return;
			if (phaseRef.current === "speaking") {
				e.preventDefault();
				interrupt();
			}
		};
		window.addEventListener("keydown", onKey);
		return () => window.removeEventListener("keydown", onKey);
	});

	// A timed problem: Russell says when five minutes and one minute are left, and when the time is up (the pad
	// submits and closes the problem). Each is said once, and only while the student is working on screen.
	const limit = limitOf(cur);
	const left = limit !== null ? limit - elapsed : null;
	const warned = useRef(new Set<string>());
	useEffect(() => {
		if (left === null || !cur) return;
		const say = (key: string, text: string, when: boolean) => {
			const k = `${cur.position}:${key}`;
			if (!when || warned.current.has(k)) return;
			warned.current.add(k);
			if (phaseRef.current !== "waiting") return;
			void aside(text);
		};
		say("up", "Time's up. I'll take what you've written.", left <= 0);
		say("1", "One minute left.", left <= 60 && left > 50);
		say("5", "Five minutes left.", left <= 300 && left > 290 && (limit ?? 0) >= 600);
		// on the second's tick only
		// eslint-disable-next-line react-hooks/exhaustive-deps
	}, [left]);

	// A new hint: brought into view under the problem
	const hintCount = cur?.hints?.length ?? 0;
	const hintsEnd = useRef<HTMLDivElement>(null);
	useEffect(() => {
		if (hintCount) hintsEnd.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
	}, [hintCount]);

	const toggleMute = () => {
		const m = !muted;
		setMuted(m);
		mutedRef.current = m;
		if (m) {
			ears.close();
			accepting.current = false;
		} else if (phaseRef.current === "listening" || (phaseRef.current === "waiting" && codedHere(viewRef.current.current))) void listen(run.current, 0);
	};

	const toggleCamera = () => setPrefs({ ...prefs, camera: !prefs.camera });

	if (!cur && phase !== "closing") return <div className="iv-room iv-room-center">Finishing…</div>;
	const kind = cur?.kind;
	const coding = codedHere(cur);
	const deadline = cur && limit !== null ? new Date(cur.opened_at).getTime() + limit * 1000 : null;
	const following = cur?.status === "follow_up";
	const spoken = kind === "item" || kind === "written";
	const wordCount = words(answer);
	const canSend = phase === "listening" && (wordCount + words(partial) >= MIN_WORDS || talking);
	const orb = phase === "speaking" || phase === "closing" ? "composing" : phase === "listening" ? "listening" : phase === "sending" || hinting ? "working" : "breathing";
	const micReady = Boolean(media.mic) && ears.state === "ready";

	return (
		<div className="iv-room">
			<header className="iv-room-top">
				<div className="iv-room-title">
					<b>Interview with {NAME}</b>
					{cur && (
						<span className="iv-muted">
							Question {two(cur.position + 1)} of {two(view.total ?? 0)} · {cur.shown.round_label}
						</span>
					)}
				</div>
				{cur && left !== null ? (
					<span className={`iv-clock is-timer ${left <= 60 ? "is-over" : left <= 300 ? "is-low" : ""}`} role="timer" aria-label={`${Math.max(0, Math.ceil(left / 60))} minutes left`}>
						{clock(Math.max(0, left))} left
					</span>
				) : (
					cur && (
						<span className={`iv-clock ${cur.shown.time_s && elapsed > cur.shown.time_s ? "is-over" : ""}`}>
							{clock(elapsed)}
							{cur.shown.time_s ? ` / about ${Math.max(1, Math.round(cur.shown.time_s / 60))} min` : ""}
						</span>
					)
				)}
			</header>

			<div className={`iv-room-body ${coding ? "is-coding" : ""}`}>
				{coding && cur && (
					<section className="iv-problem" aria-label="The problem">
						<div className="iv-card">
							<span className="iv-pill">{cur.shown.problem ? `PROBLEM ${cur.shown.problem}${cur.shown.level ? ` · ${cur.shown.level.toUpperCase()}` : ""}` : cur.shown.round_label.toUpperCase()}</span>
							<h2 className="iv-problem-title">{cur.shown.title}</h2>
							<div className="iv-question">
								<Markdown>{withoutTitle(cur.shown.statement_md, cur.shown.title)}</Markdown>
							</div>
						</div>
						{(cur.hints?.length ?? 0) > 0 && (
							<div className="iv-card iv-hints" ref={hintsEnd}>
								<div className="iv-answer-head">
									<span className="iv-pill">
										HINTS · {cur.hints?.length} OF {cur.hint_costs?.length ?? 3}
									</span>
									<span className="iv-muted iv-small">−{Math.round((cur.hints ?? []).reduce((s, h) => s + h.cost, 0) * 100)}% on this problem</span>
								</div>
								<ol>
									{cur.hints?.map((h) => (
										<li key={h.n}>{h.text}</li>
									))}
								</ol>
							</div>
						)}
						{notice && (
							<p className="iv-error" role="alert">
								{notice}
							</p>
						)}
					</section>
				)}
				{coding && cur && (
					<CodingPad
						handle={pad}
						hint={{ used: cur.hints?.length ?? 0, costs: cur.hint_costs ?? [0.1, 0.15, 0.25], busy: hinting, available: Boolean(view.llm), onHint: () => void askHint() }}
						key={cur.position}
						sid={sid}
						cur={cur}
						deadline={deadline}
						disabled={phase === "sending" || phase === "closing"}
						onDone={() => onScreen(() => interviewApi.task(sid, cur.position))}
						onFinal={() => onScreen(() => interviewApi.task(sid, cur.position, true))}
						onSkip={() => void pass()}
					/>
				)}

				<section className={`iv-stage ${coding ? "is-strip" : ""}`}>
					<div className="iv-tiles">
						<Interviewer phase={phase} orb={orb} level={voice.level} speaking={voice.speaking} silent={voice.state !== "ready"} />
						<SelfTile media={media} cameraOn={prefs.camera} muted={muted} name={first || "You"} talking={talking && (phase === "listening" || (phase === "waiting" && coding))} />
					</div>
					<Captions phase={phase} line={line} partial={partial} talking={talking} answer={answer} silent={voice.state !== "ready"} speaking={voice.speaking} coding={coding} hinting={hinting} />
				</section>

				{!coding && (
				<aside className="iv-side">
					{cur && (
						<div className="iv-card">
							<span className="iv-pill">{following ? "FOLLOW-UP" : cur.shown.round_label.toUpperCase()}</span>
							{following ? (
								<p className="iv-follow">{cur.follow_up}</p>
							) : (
								<>
									{cur.shown.lead_in && <p className="iv-lead">{cur.shown.lead_in}</p>}
									<div className="iv-question">
										<Markdown>{cur.shown.statement_md}</Markdown>
									</div>
								</>
							)}
						</div>
					)}

					{cur && spoken && (
						<div className="iv-card iv-answer">
							<div className="iv-answer-head">
								<span className="iv-pill">YOUR ANSWER</span>
								<span className="iv-muted iv-small">{wordCount} words</span>
							</div>
							<textarea
								value={answer}
								maxLength={6000}
								rows={7}
								placeholder={ears.state === "ready" && !muted ? "What you say appears here. You can also type, or fix a word." : "Type your answer here."}
								onPaste={typing.onPaste}
								onChange={(e) => {
									typing.onInput(answer.length, e.target.value.length);
									edited.current = true; // typed into: sent only by the button
								setTypedInto(true);
									if (firstInput.current === null) firstInput.current = performance.now() - shownAt.current;
									setAnswer(e.target.value);
								}}
								disabled={phase === "sending" || phase === "closing"}
							/>
							{typedInto && phase === "listening" && <p className="iv-muted iv-small">You edited this answer, so it’s sent only when you press Send.</p>}
							<div className="iv-answer-actions">
								<button type="button" className="iv-btn sm" onClick={() => void pass()} disabled={phase === "sending" || phase === "closing"}>
									<SkipForward size={14} /> {following ? "Pass" : "Skip"}
								</button>
								<button type="button" className="iv-btn sm primary" onClick={() => void send()} disabled={!canSend}>
									{phase === "sending" ? "Sending…" : "Send answer"}
								</button>
							</div>
						</div>
					)}

					{cur && kind === "mcq" && cur.shown.options && <Choice key={cur.position} cur={cur} disabled={phase !== "waiting"} onSave={(id, ms) => void onScreen(() => interviewApi.choose(sid, cur.position, id, ms))} onSkip={() => void pass()} />}
					{cur && kind === "practical" && <Task key={cur.position} cur={cur} disabled={phase === "sending" || phase === "speaking"} onCheck={() => onScreen(() => interviewApi.task(sid, cur.position))} onSkip={() => void pass()} />}

					{notice && (
						<p className="iv-error" role="alert">
							{notice}
						</p>
					)}
					{ears.slow && <p className="iv-muted iv-small">Speech to text is behind on this device: your last words may take a moment to appear.</p>}
					{cur?.shown.explains && cur.shown.code && <SubmittedCode code={cur.shown.code} language={cur.shown.language} />}
				</aside>
				)}
			</div>

			<footer className="iv-controls">
				<TurnState
					phase={phase}
					talking={talking}
					muted={muted}
					countdown={countdown}
					wordCount={wordCount}
					headphones={prefs.headphones}
					held={held}
					spoken={spoken}
					coding={coding}
					micReady={micReady}
					onHold={() => setHeld(true)}
				/>
				<div className="iv-buttons">
					<button type="button" className={`iv-round ${muted ? "off" : ""}`} onClick={toggleMute} disabled={!media.mic || ears.state !== "ready"} aria-label={muted ? "Unmute" : "Mute"} title={muted ? "Unmute" : "Mute"}>
						{muted ? <MicOff size={18} /> : <Mic size={18} />}
					</button>
					<button type="button" className={`iv-round ${prefs.camera ? "" : "off"}`} onClick={toggleCamera} disabled={!media.cam} aria-label={prefs.camera ? "Turn camera off" : "Turn camera on"} title="Camera">
						{prefs.camera ? <Video size={18} /> : <VideoOff size={18} />}
					</button>
					<button type="button" className="iv-round" onClick={() => void repeat()} disabled={phase !== "listening" && phase !== "waiting"} aria-label="Ask again" title="Ask the question again">
						<RotateCcw size={18} />
					</button>
					{phase === "speaking" ? (
						<button type="button" className="iv-btn" onClick={interrupt}>
							Interrupt <kbd>Space</kbd>
						</button>
					) : (
						<button type="button" className="iv-btn" onClick={() => void send()} disabled={!canSend}>
							I’m done answering
						</button>
					)}
					<button type="button" className="iv-round leave" onClick={() => void leave()} aria-label="End the interview" title="End the interview">
						<PhoneOff size={18} />
					</button>
				</div>
			</footer>
		</div>
	);
}

function Interviewer({ phase, orb, level, speaking, silent }: { phase: Phase; orb: "composing" | "listening" | "working" | "breathing"; level: () => number; speaking: boolean; silent: boolean }) {
	const ring = useRef<HTMLDivElement>(null);
	useEffect(() => {
		if (!speaking) {
			ring.current?.style.setProperty("--level", "0");
			return;
		}
		let raf = 0;
		const tick = () => {
			ring.current?.style.setProperty("--level", level().toFixed(3));
			raf = requestAnimationFrame(tick);
		};
		tick();
		return () => cancelAnimationFrame(raf);
	}, [speaking, level]);
	return (
		<div className={`iv-tile iv-ai ${speaking ? "is-speaking" : ""}`}>
			<div className="iv-avatar" ref={ring}>
				<ThinkingOrb state={orb} size={64} theme="dark" aria-label={phase === "speaking" ? `${NAME} is speaking` : phase === "sending" ? `${NAME} is thinking` : `${NAME} is listening`} />
			</div>
			<span className="iv-name">
				{NAME} · Interviewer{silent ? " (text only)" : ""}
			</span>
		</div>
	);
}

function SelfTile({ media, cameraOn, muted, name, talking }: { media: Media; cameraOn: boolean; muted: boolean; name: string; talking: boolean }) {
	const meter = useMeter(muted ? undefined : media.mic);
	return (
		<div className={`iv-tile iv-me ${talking ? "is-speaking" : ""}`}>
			<SelfVideo track={media.cam} off={!cameraOn} />
			<span className="iv-name">
				{muted ? <MicOff size={13} /> : <span className="iv-dot" ref={meter} />} {name}
			</span>
		</div>
	);
}

function Captions({
	phase,
	line,
	partial,
	talking,
	answer,
	silent,
	speaking,
	coding,
	hinting,
}: {
	phase: Phase;
	line: string;
	partial: string;
	talking: boolean;
	answer: string;
	silent: boolean;
	speaking: boolean;
	coding: boolean;
	hinting: boolean;
}) {
	if (hinting && !speaking)
		return (
			<div className="iv-captions">
				<span className="iv-faint">{NAME} is thinking of a hint…</span>
			</div>
		);
	if (phase === "speaking" || phase === "closing" || (phase === "waiting" && speaking))
		return (
			<div className="iv-captions">
				<span className="iv-who">{NAME}</span> {line}
			</div>
		);
	if (phase === "listening") {
		const tail = answer.split(/\s+/).slice(-24).join(" ");
		return (
			<div className="iv-captions is-you">
				<span className="iv-who">You</span> {partial ? <>{tail && <span className="iv-faint">{tail.length < answer.length ? "…" : ""}{tail} </span>}{partial}</> : tail || (talking ? "…" : <span className="iv-faint">{silent ? "Read the question on the right, then answer out loud." : "Your turn. Take a moment if you need it."}</span>)}
			</div>
		);
	}
	if (phase === "sending")
		return (
			<div className="iv-captions">
				<span className="iv-faint">{NAME} is going over your answer…</span>
			</div>
		);
	return (
		<div className="iv-captions">
			<span className="iv-faint">{coding ? "Solve it in the editor. Stuck? Ask for a hint, out loud or with the button." : "Answer on the right."}</span>
		</div>
	);
}

function TurnState({
	phase,
	talking,
	muted,
	countdown,
	wordCount,
	headphones,
	held,
	spoken,
	coding,
	micReady,
	onHold,
}: {
	phase: Phase;
	talking: boolean;
	muted: boolean;
	countdown: number | null;
	wordCount: number;
	headphones: boolean;
	held: boolean;
	spoken: boolean;
	coding: boolean;
	micReady: boolean;
	onHold: () => void;
}) {
	let text: React.ReactNode;
	let tone = "";
	if (phase === "speaking") text = headphones ? `${NAME} is speaking. Speak to interrupt.` : `Your microphone is paused while ${NAME} speaks.`;
	else if (phase === "sending") text = "Sending…";
	else if (phase === "closing") text = "That’s the end.";
	else if (phase === "waiting" && coding)
		text = !micReady ? "Working on the problem." : muted ? "You’re muted. Use the Hint button, or unmute to ask out loud." : talking ? "Listening for a request…" : "Say “hint”, “repeat the question” or “how much time is left” if you need to.";
	else if (phase === "waiting" || !spoken) text = "Answer on screen.";
	else if (muted) {
		text = "You’re muted. Unmute to answer, or type.";
		tone = "is-warn";
	} else if (countdown !== null) {
		tone = "is-count";
		text = (
			<>
				<span className="iv-ring" style={{ "--p": String(countdown / COUNTDOWN_MS) } as CSSProperties} /> Sending your answer in {Math.ceil(countdown / 1000)}… keep talking to go on
				<button type="button" className="iv-link" onClick={onHold}>
					Wait, I’m not done
				</button>
			</>
		);
	} else if (talking) {
		text = "Listening…";
		tone = "is-live";
	} else if (held) text = "Take your time. Press “I’m done answering” when you’ve finished.";
	else if (wordCount === 0) text = "Your turn. Answer out loud.";
	else text = "Listening… pause when you’ve finished.";
	return <div className={`iv-turn-state ${tone}`}>{text}</div>;
}

function Choice({ cur, disabled, onSave, onSkip }: { cur: Current; disabled: boolean; onSave: (id: string, ms: number) => void; onSkip: () => void }) {
	const [picked, setPicked] = useState<string | null>(null);
	const shownAt = useRef(0);
	useEffect(() => {
		shownAt.current = performance.now();
	}, []);
	return (
		<div className="iv-card">
			<span className="iv-pill">PICK ONE</span>
			<div role="radiogroup" aria-label="Answers" className="iv-options">
				{(cur.shown.options ?? []).map((o) => (
					<button key={o.id} type="button" role="radio" aria-checked={picked === o.id} className={`iv-option ${picked === o.id ? "is-on" : ""}`} onClick={() => setPicked(o.id)}>
						<span className="iv-letter">{o.id}</span>
						<OptionText text={o.text} />
					</button>
				))}
			</div>
			<div className="iv-answer-actions">
				<button type="button" className="iv-btn sm" disabled={disabled} onClick={onSkip}>
					Skip
				</button>
				<button type="button" className="iv-btn sm primary" disabled={!picked || disabled} onClick={() => picked && onSave(picked, Math.round(performance.now() - shownAt.current))}>
					Answer
				</button>
			</div>
		</div>
	);
}

function Task({ cur, disabled, onCheck, onSkip }: { cur: Current; disabled: boolean; onCheck: () => Promise<InterviewView | undefined>; onSkip: () => void }) {
	const [state, setState] = useState<string | null>(null);
	const [checking, setChecking] = useState(false);
	const check = useCallback(async () => {
		setChecking(true);
		const v = await onCheck();
		setChecking(false);
		setState(v?.task?.state ?? null);
	}, [onCheck]);
	// while a submission is being graded, ask again every few seconds
	useEffect(() => {
		if (state !== "grading") return;
		const id = setTimeout(() => void check(), 4000);
		return () => clearTimeout(id);
	}, [state, check]);
	return (
		<div className="iv-card">
			<span className="iv-pill">HANDS-ON</span>
			<p className="iv-muted iv-small">The task opens in a new tab. Solve it in the editor and submit it, then come back to this tab. A “Run” is not a submission; your best submission counts.</p>
			{state === "not_submitted" && <p className="iv-error">Nothing has been submitted since this question opened.</p>}
			{state === "grading" && <p className="iv-muted">Your submission is being graded…</p>}
			<div className="iv-answer-actions">
				<a href={cur.shown.link ?? "#"} target="_blank" rel="noopener" className="iv-btn sm">
					Open the task ↗
				</a>
				<button type="button" className="iv-btn sm" disabled={disabled || checking} onClick={onSkip}>
					Skip
				</button>
				<button type="button" className="iv-btn sm primary" disabled={disabled || checking} onClick={() => void check()}>
					{checking ? "Checking…" : "I’ve submitted it"}
				</button>
			</div>
		</div>
	);
}
