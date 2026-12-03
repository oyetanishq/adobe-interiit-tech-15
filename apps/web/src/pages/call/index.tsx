/**
 * A Study Together call (docs/circle-video-calls/README.md), full window. Loaded only when opened (React.lazy), so
 * the rest of the app doesn't carry LiveKit or speech to text.
 *
 * 1. Before joining: camera preview, devices, mic level, and "Transcribe my voice" (off until the person turns it on).
 * 2. Join asks the api for a token (it checks membership and the join window) and connects to our LiveKit server.
 * 3. After leaving: rejoin, or back to the circle.
 */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { LiveKitRoom, useMediaDevices, usePreviewTracks, useTrackVolume } from "@livekit/components-react";
import { LocalAudioTrack, LocalVideoTrack, Track, VideoPresets, type RoomOptions } from "livekit-client";
import { ArrowLeft, Captions, Mic, MicOff, Video, VideoOff } from "lucide-react";
import { callsApi, whenText, type JoinInfo, type SessionDetail } from "@/lib/calls";
import { circlesApi, message, tone, type CircleDetail } from "@/lib/circles";
import { useAuthStore } from "@/store/auth";
import Stage from "./stage";
import "./call.css";

export interface Choices {
	video: boolean;
	audio: boolean;
	videoDeviceId: string;
	audioDeviceId: string;
	transcribe: boolean;
}

const SAVED = "kibo.call.choices";
const ISOLATION = "kibo.call.isolation";
let reloading = false;

/**
 * Speech to text runs on several CPU threads only in a cross-origin isolated page, which the server makes the call
 * page (vite.config.ts, nginx). Arriving here by an in-app link keeps the document of the page before, which isn't,
 * so load this one fresh, once. If it still isn't (a server without the headers), carry on with one thread.
 */
function useIsolatedDocument() {
	useEffect(() => {
		if (self.crossOriginIsolated) return void sessionStorage.removeItem(ISOLATION);
		if (reloading) return;
		if (sessionStorage.getItem(ISOLATION) === location.pathname) return void sessionStorage.removeItem(ISOLATION);
		sessionStorage.setItem(ISOLATION, location.pathname);
		reloading = true;
		location.reload();
	}, []);
}

function savedChoices(): Choices {
	try {
		return { video: true, audio: true, videoDeviceId: "", audioDeviceId: "", transcribe: false, ...JSON.parse(localStorage.getItem(SAVED) ?? "{}"), };
	} catch {
		return { video: true, audio: true, videoDeviceId: "", audioDeviceId: "", transcribe: false };
	}
}

export default function CallPage() {
	const params = useParams();
	const cid = Number(params.id);
	const sid = Number(params.sid);
	const [session, setSession] = useState<SessionDetail | null>(null);
	const [circle, setCircle] = useState<CircleDetail | null>(null);
	const [error, setError] = useState("");
	const [info, setInfo] = useState<JoinInfo | null>(null);
	const [stage, setStage] = useState<"prejoin" | "joining" | "in" | "left">("prejoin");
	const [choices, setChoices] = useState<Choices>(savedChoices);
	const [ended, setEnded] = useState(false);
	const userName = useAuthStore((s) => s.user?.name ?? "You");
	useIsolatedDocument();

	useEffect(() => {
		Promise.all([callsApi.get(cid, sid), circlesApi.get(cid)])
			.then(([s, c]) => {
				setSession(s);
				setCircle(c);
			})
			.catch((e) => setError(message(e)));
	}, [cid, sid]);

	useEffect(() => {
		document.title = session ? `${session.title} · Study Together` : "Study Together";
	}, [session]);

	const join = async (c: Choices) => {
		setChoices(c);
		localStorage.setItem(SAVED, JSON.stringify({ ...c, transcribe: false }));
		setStage("joining");
		setError("");
		try {
			setInfo(await callsApi.token(cid, sid, c.transcribe));
			setStage("in");
		} catch (e) {
			setError(message(e));
			setStage("prejoin");
		}
	};

	const options = useMemo<RoomOptions>(
		() => ({
			adaptiveStream: true,
			dynacast: true,
			videoCaptureDefaults: { resolution: VideoPresets.h720.resolution, deviceId: choices.videoDeviceId || undefined },
			audioCaptureDefaults: { deviceId: choices.audioDeviceId || undefined, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
			publishDefaults: { simulcast: true, videoCodec: "vp8" },
		}),
		[choices.videoDeviceId, choices.audioDeviceId],
	);

	const accent = tone(circle?.color ?? 0);

	if (stage === "in" && info && circle && session)
		return (
			<LiveKitRoom
				className="call-root"
				serverUrl={info.url}
				token={info.token}
				connect
				options={options}
				video={choices.video}
				audio={choices.audio}
				onDisconnected={() => setStage("left")}
				onError={(e) => setError(e.message)}
			>
				<Stage
					info={info}
					circle={circle}
					initialTranscribe={info.transcribe}
					onLeave={() => setStage("left")}
					onEnded={() => {
						setEnded(true);
						setStage("left");
					}}
				/>
			</LiveKitRoom>
		);

	return (
		<div className="call-root call-lobby">
			<header className="call-lobby-top">
				<Link to={`/study-circles/${cid}?tab=together`} className="call-back" reloadDocument>
					<ArrowLeft size={15} /> {circle?.name ?? "Study circle"}
				</Link>
			</header>
			<main className="call-lobby-main">
				{stage === "left" ? (
					<section className="call-left">
						<h1>{ended ? "The call has ended" : "You left the call"}</h1>
						<p>{ended ? "The summary is being written. You'll find it under Study Together." : session?.title}</p>
						{error && <p className="call-error">{error}</p>}
						<div className="call-left-actions">
							{!ended && (
								<button type="button" className="call-btn primary" onClick={() => void join(choices)}>
									Rejoin
								</button>
							)}
							<Link className="call-btn" to={`/study-circles/${cid}?tab=together`} reloadDocument>
								Back to the circle
							</Link>
						</div>
					</section>
				) : (
					<PreJoin
						session={session}
						circleName={circle?.name ?? ""}
						accent={accent.line}
						name={userName}
						initial={choices}
						busy={stage === "joining"}
						error={error}
						onJoin={(c) => void join(c)}
					/>
				)}
			</main>
		</div>
	);
}

function PreJoin({ session, circleName, accent, name, initial, busy, error, onJoin }: { session: SessionDetail | null; circleName: string; accent: string; name: string; initial: Choices; busy: boolean; error: string; onJoin: (c: Choices) => void }) {
	const [c, setC] = useState(initial);
	const [denied, setDenied] = useState("");
	// usePreviewTracks stops and reopens the camera whenever its options or this callback change. An inline arrow is new
	// on every render (the mic meter re-renders many times a second), which kept restarting the camera: keep it stable.
	const onPreviewError = useCallback((e: Error) => setDenied(e.name === "NotAllowedError" ? "Your browser blocked the camera or microphone. Allow them in the address bar, or join without." : e.name === "NotReadableError" ? "Your camera or microphone is in use by another app or tab. Close it there, then pick it again." : e.message), []);
	const tracks = usePreviewTracks(
		{
			audio: c.audio ? { deviceId: c.audioDeviceId || undefined } : false,
			video: c.video ? { deviceId: c.videoDeviceId || undefined, resolution: VideoPresets.h720.resolution } : false,
		},
		onPreviewError,
	);
	const videoTrack = tracks?.find((t) => t.kind === Track.Kind.Video) as LocalVideoTrack | undefined;
	const audioTrack = tracks?.find((t) => t.kind === Track.Kind.Audio) as LocalAudioTrack | undefined;
	const cams = useMediaDevices({ kind: "videoinput" });
	const mics = useMediaDevices({ kind: "audioinput" });
	const level = useTrackVolume(audioTrack);
	const videoEl = useRef<HTMLVideoElement>(null);
	const navigate = useNavigate();

	useEffect(() => {
		const el = videoEl.current;
		if (!el || !videoTrack) return;
		videoTrack.attach(el);
		return () => void videoTrack.detach(el);
	}, [videoTrack]);

	const canJoin = session && (session.status === "open" || session.status === "live");
	const closed = session && (session.status === "ended" || session.status === "cancelled");

	return (
		<section className="call-prejoin">
			<div className="call-preview" style={{ borderColor: accent }}>
				{c.video && videoTrack ? <video ref={videoEl} autoPlay muted playsInline className="call-preview-video" /> : <div className="call-preview-off">{c.video ? "Starting camera…" : "Camera is off"}</div>}
				<div className="call-preview-bar">
					<button type="button" className={`call-round ${c.audio ? "" : "off"}`} onClick={() => setC({ ...c, audio: !c.audio })} aria-label={c.audio ? "Turn microphone off" : "Turn microphone on"}>
						{c.audio ? <Mic size={18} /> : <MicOff size={18} />}
					</button>
					<button type="button" className={`call-round ${c.video ? "" : "off"}`} onClick={() => setC({ ...c, video: !c.video })} aria-label={c.video ? "Turn camera off" : "Turn camera on"}>
						{c.video ? <Video size={18} /> : <VideoOff size={18} />}
					</button>
				</div>
				{c.audio && (
					<span className="call-level" aria-hidden>
						{[0, 1, 2, 3, 4].map((i) => (
							<i key={i} style={{ opacity: level * 6 > i * 0.18 ? 1 : 0.25 }} />
						))}
					</span>
				)}
			</div>

			<div className="call-prejoin-side">
				<p className="call-eyebrow">{circleName} · Study Together</p>
				<h1>{session?.title ?? "Loading…"}</h1>
				{session && <p className="call-muted">{whenText(session)}</p>}
				{session?.agenda && <p className="call-agenda">{session.agenda}</p>}

				<div className="call-devices">
					<label>
						<span>Camera</span>
						<select value={c.videoDeviceId} onChange={(e) => setC({ ...c, videoDeviceId: e.target.value })} disabled={!c.video}>
							<option value="">Default</option>
							{cams.filter((d) => d.deviceId).map((d) => (
								<option key={d.deviceId} value={d.deviceId}>
									{d.label || "Camera"}
								</option>
							))}
						</select>
					</label>
					<label>
						<span>Microphone</span>
						<select value={c.audioDeviceId} onChange={(e) => setC({ ...c, audioDeviceId: e.target.value })} disabled={!c.audio}>
							<option value="">Default</option>
							{mics.filter((d) => d.deviceId).map((d) => (
								<option key={d.deviceId} value={d.deviceId}>
									{d.label || "Microphone"}
								</option>
							))}
						</select>
					</label>
				</div>

				{session?.transcript_on && (
					<label className="call-consent">
						<input type="checkbox" checked={c.transcribe} onChange={(e) => setC({ ...c, transcribe: e.target.checked })} />
						<span>
							<b>
								<Captions size={14} /> Transcribe my voice
							</b>
							Your browser turns what you say into text for captions and the call's summary. Audio is never recorded or uploaded, only the text. You can turn it off during the call.
						</span>
					</label>
				)}

				{denied && <p className="call-error">{denied}</p>}
				{error && <p className="call-error">{error}</p>}
				{closed && <p className="call-error">This session has {session.status === "cancelled" ? "been cancelled" : "ended"}.</p>}
				{session && session.status === "upcoming" && <p className="call-muted">You can join from {new Date(session.opens_at).toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" })}, 10 minutes before it starts.</p>}

				<div className="call-prejoin-actions">
					<button type="button" className="call-btn primary" disabled={!canJoin || busy} onClick={() => onJoin(c)}>
						{busy ? "Joining…" : `Join as ${name.split(" ")[0]}`}
					</button>
					<button type="button" className="call-btn" onClick={() => navigate(-1)}>
						Not now
					</button>
				</div>
				{session && session.in_call.length > 0 && <p className="call-muted">{session.in_call.map((p) => p.name.split(" ")[0]).join(", ")} {session.in_call.length === 1 ? "is" : "are"} already in.</p>}
			</div>
		</section>
	);
}
