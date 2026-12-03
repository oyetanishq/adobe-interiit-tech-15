/**
 * Inside a Study Together call: the video grid (or, while someone shares a screen, the screen large with people in a
 * strip), the control bar, chat and people panels, captions, and the transcript upload.
 *
 * - Chat is sent through the api (stored, checked) and passed to the others on the room's data channel ("chat").
 * - Captions: each browser transcribes only its own mic (transcriber.ts); the lines go to the api in batches and to
 *   the others on the data channel ("caption"), so everyone sees who said what.
 * - Raise hand is a participant attribute.
 */
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import {
	RoomAudioRenderer,
	VideoTrack,
	isTrackReference,
	useConnectionQualityIndicator,
	useConnectionState,
	useDataChannel,
	useIsSpeaking,
	useLocalParticipant,
	useParticipantAttributes,
	useParticipants,
	useRoomContext,
	useStartAudio,
	useTrackToggle,
	useTracks,
	type TrackReferenceOrPlaceholder,
} from "@livekit/components-react";
import { ConnectionQuality, ConnectionState, Track, type Participant } from "livekit-client";
import { Captions, CaptionsOff, Hand, Maximize2, MessageSquare, Mic, MicOff, MonitorUp, PhoneOff, Send, Users, Video, VideoOff, Volume2, WifiOff, X } from "lucide-react";
import Avatar from "@/components/avatar";
import { callsApi, clockText, sendSegmentsOnExit, type ChatMessage, type JoinInfo, type Segment } from "@/lib/calls";
import { message, tone, type CircleDetail } from "@/lib/circles";
import { toast } from "@/lib/toast";
import { useTranscriber, type Line } from "./transcriber";

const enc = new TextEncoder();
const dec = new TextDecoder();
const CAPTION_MS = 7000;
const FLUSH_MS = 5000;

type Panel = "chat" | "people" | null;
type Caption = { identity: string; name: string; text: string; at: number; live: boolean }; // live: still being said

export default function Stage({ info, circle, initialTranscribe, onLeave, onEnded }: { info: JoinInfo; circle: CircleDetail; initialTranscribe: boolean; onLeave: () => void; onEnded: () => void }) {
	const room = useRoomContext();
	const cid = circle.id;
	const sid = info.session.id;
	const accent = tone(circle.color);
	const [offset] = useState(() => +new Date(info.server_time) - Date.now()); // server clock minus ours
	const startedAt = +new Date(info.started_at);
	const sessionNow = useCallback(() => Date.now() + offset - startedAt, [offset, startedAt]);
	const blocked = useMemo(() => new Set(info.blocked.map(String)), [info.blocked]);

	const [panel, setPanel] = useState<Panel>(null);
	const [showCaptions, setShowCaptions] = useState(true);
	const [transcribe, setTranscribe] = useState(initialTranscribe);
	const [chat, setChat] = useState<ChatMessage[]>([]);
	const [unread, setUnread] = useState(0);
	const [captions, setCaptions] = useState<Caption[]>([]);
	const [tick, setTick] = useState(() => Date.now());
	const panelRef = useRef<Panel>(null);
	useEffect(() => {
		panelRef.current = panel;
	}, [panel]);

	useEffect(() => {
		const h = setInterval(() => setTick(Date.now()), 1000);
		return () => clearInterval(h);
	}, []);

	// ── chat ──
	useEffect(() => {
		callsApi.messages(cid, sid).then(setChat).catch(() => {});
	}, [cid, sid]);
	const addChat = useCallback((m: ChatMessage) => {
		setChat((all) => (all.some((x) => x.id === m.id) ? all : [...all, m]));
	}, []);
	const { send: sendChat } = useDataChannel("chat", (msg) => {
		if (msg.from && blocked.has(msg.from.identity)) return;
		try {
			addChat(JSON.parse(dec.decode(msg.payload)) as ChatMessage);
			if (panelRef.current !== "chat") setUnread((n) => n + 1);
		} catch {
			/* not a chat message */
		}
	});
	const postChat = async (body: string) => {
		const m = await callsApi.send(cid, sid, body);
		addChat(m);
		await sendChat(enc.encode(JSON.stringify(m)), { reliable: true });
	};

	// ── captions in ──
	// One line per speaker while they talk (updated about once a second), replaced by the final text when they pause
	const pushCaption = useCallback((c: Caption) => setCaptions((all) => [...all.filter((x) => tick - x.at < CAPTION_MS && !(x.live && x.identity === c.identity)), c].slice(-4)), [tick]);
	const { send: sendCaption } = useDataChannel("caption", (msg) => {
		if (!msg.from || blocked.has(msg.from.identity)) return;
		try {
			const { text, partial } = JSON.parse(dec.decode(msg.payload)) as { text: string; partial?: boolean };
			pushCaption({ identity: msg.from.identity, name: msg.from.name || "Someone", text, at: Date.now(), live: !!partial });
		} catch {
			/* not a caption */
		}
	});

	// ── my transcript out ──
	const { localParticipant, microphoneTrack, isMicrophoneEnabled } = useLocalParticipant();
	const micTrack = microphoneTrack?.track?.mediaStreamTrack;
	const queue = useRef<Segment[]>([]);
	const seqKey = `kibo.call.seq.${sid}.${info.me.id}`;
	const nextSeq = () => {
		const n = Number(localStorage.getItem(seqKey) ?? "0");
		localStorage.setItem(seqKey, String(n + 1));
		return n;
	};
	const onLine = useCallback(
		(l: Line) => {
			queue.current.push({ seq: nextSeq(), ...l });
			pushCaption({ identity: String(info.me.id), name: info.me.name, text: l.text, at: Date.now(), live: false });
			void sendCaption(enc.encode(JSON.stringify({ text: l.text, ms: l.start_ms })), { reliable: true }).catch(() => {});
		},
		// eslint-disable-next-line react-hooks/exhaustive-deps
		[pushCaption, sendCaption],
	);
	// What I'm saying right now: a caption only, never the transcript (the final line replaces it)
	const onPartial = useCallback(
		(text: string) => {
			pushCaption({ identity: String(info.me.id), name: info.me.name, text, at: Date.now(), live: true });
			void sendCaption(enc.encode(JSON.stringify({ text, partial: true })), { reliable: false }).catch(() => {});
		},
		[pushCaption, sendCaption, info.me.id, info.me.name],
	);
	const transcriber = useTranscriber({ track: micTrack, enabled: transcribe && isMicrophoneEnabled, now: sessionNow, onLine, onPartial });

	useEffect(() => {
		const flush = () => {
			const batch = queue.current.splice(0, 50);
			if (!batch.length) return;
			callsApi.segments(cid, sid, batch).catch(() => queue.current.unshift(...batch));
		};
		const h = setInterval(flush, FLUSH_MS);
		const exit = () => sendSegmentsOnExit(cid, sid, queue.current.splice(0));
		window.addEventListener("pagehide", exit);
		return () => {
			clearInterval(h);
			window.removeEventListener("pagehide", exit);
			exit();
		};
	}, [cid, sid]);

	const toggleTranscribe = async () => {
		try {
			const r = await callsApi.consent(cid, sid, !transcribe);
			setTranscribe(r.transcribe);
			toast(r.transcribe ? "Transcribing your voice, in this browser only" : "Stopped transcribing your voice");
		} catch (e) {
			toast(message(e));
		}
	};

	// ── raise hand ──
	const { attributes } = useParticipantAttributes({ participant: localParticipant });
	const handUp = attributes?.hand === "up";
	const toggleHand = () => void localParticipant.setAttributes({ hand: handUp ? "" : "up" }).catch(() => toast("Couldn't raise your hand"));

	// ── time ──
	const endsAt = +new Date(info.ends_at);
	const left = endsAt - (tick + offset);
	const warned = useRef(false);
	useEffect(() => {
		if (!warned.current && left > 0 && left < 5 * 60_000) {
			warned.current = true;
			toast("5 minutes left in the planned time");
		}
	}, [left]);

	// ── tracks and layout ──
	const tracks = useTracks(
		[
			{ source: Track.Source.Camera, withPlaceholder: true },
			{ source: Track.Source.ScreenShare, withPlaceholder: false },
		],
		{ onlySubscribed: false },
	);
	const screens = tracks.filter((t) => t.source === Track.Source.ScreenShare && isTrackReference(t));
	const cameras = tracks.filter((t) => t.source === Track.Source.Camera);
	const participants = useParticipants();
	const state = useConnectionState();

	const leave = async () => {
		await room.disconnect();
		onLeave();
	};
	const endForAll = async () => {
		if (!window.confirm("End the call for everyone? The summary is written afterwards.")) return;
		try {
			await callsApi.end(cid, sid);
			await room.disconnect();
			onEnded();
		} catch (e) {
			toast(message(e));
		}
	};

	return (
		<div className="call-stage" style={{ ["--accent" as string]: accent.line }}>
			<RoomAudioRenderer />
			<header className="call-top">
				<div className="call-top-title">
					<span className="call-live-dot" aria-hidden />
					<b>{info.session.title}</b>
					<span className="call-muted"> · {circle.name}</span>
				</div>
				<div className="call-top-right">
					{transcribe && <TranscribePill state={transcriber.state} progress={transcriber.progress} />}
					<span className="call-pill" title="Time in the call">
						{clockText(tick + offset - startedAt)}
					</span>
					<span className={`call-pill ${left < 5 * 60_000 ? "warn" : ""}`}>{left > 0 ? `${Math.ceil(left / 60_000)} min left` : "Over time"}</span>
				</div>
			</header>

			{state === ConnectionState.Reconnecting && (
				<div className="call-banner">
					<WifiOff size={14} /> Reconnecting…
				</div>
			)}
			<AudioUnlock />

			<div className="call-body">
				<main className="call-main">
					{screens.length > 0 ? (
						<div className="call-focus">
							<div className="call-focus-main">
								<Tile t={screens[0]} me={info.me.id} />
							</div>
							<div className="call-strip">
								{cameras.map((t) => (
									<Tile key={`${t.participant.identity}-cam`} t={t} me={info.me.id} small />
								))}
							</div>
						</div>
					) : (
						<Grid tracks={cameras} me={info.me.id} />
					)}
					{showCaptions && <CaptionBar captions={captions.filter((c) => tick - c.at < CAPTION_MS)} />}
				</main>
				{panel && (
					<aside className="call-panel">
						<div className="call-panel-head">
							<b>{panel === "chat" ? "Chat" : `People · ${participants.length}`}</b>
							<button type="button" className="call-icon" onClick={() => setPanel(null)} aria-label="Close panel">
								<X size={16} />
							</button>
						</div>
						{panel === "chat" ? <ChatPanel messages={chat} me={info.me.id} onSend={postChat} /> : <PeoplePanel participants={participants} me={info.me.id} />}
					</aside>
				)}
			</div>

			<footer className="call-controls">
				<div className="call-controls-group">
					<MediaToggle source={Track.Source.Microphone} on={<Mic size={19} />} off={<MicOff size={19} />} label="microphone" />
					<MediaToggle source={Track.Source.Camera} on={<Video size={19} />} off={<VideoOff size={19} />} label="camera" />
					{typeof navigator.mediaDevices?.getDisplayMedia === "function" && <MediaToggle source={Track.Source.ScreenShare} on={<MonitorUp size={19} />} off={<MonitorUp size={19} />} label="screen share" invert />}
					<button type="button" className={`call-round ${handUp ? "active" : ""}`} onClick={toggleHand} aria-pressed={handUp} title={handUp ? "Lower hand" : "Raise hand"}>
						<Hand size={19} />
					</button>
					<button type="button" className={`call-round ${showCaptions ? "" : "off"}`} onClick={() => setShowCaptions((v) => !v)} aria-pressed={showCaptions} title={showCaptions ? "Hide captions" : "Show captions"}>
						{showCaptions ? <Captions size={19} /> : <CaptionsOff size={19} />}
					</button>
				</div>
				<div className="call-controls-group">
					{info.transcript_on && (
						<button type="button" className={`call-chip ${transcribe ? "active" : ""}`} onClick={() => void toggleTranscribe()} aria-pressed={transcribe}>
							<Captions size={15} /> {transcribe ? "Transcribing me" : "Transcribe me"}
						</button>
					)}
					<button
						type="button"
						className={`call-round ${panel === "chat" ? "active" : ""}`}
						onClick={() => {
							setPanel(panel === "chat" ? null : "chat");
							setUnread(0);
						}}
						title="Chat"
					>
						<MessageSquare size={19} />
						{unread > 0 && panel !== "chat" && <span className="call-badge">{unread}</span>}
					</button>
					<button type="button" className={`call-round ${panel === "people" ? "active" : ""}`} onClick={() => setPanel(panel === "people" ? null : "people")} title="People">
						<Users size={19} />
						<span className="call-count">{participants.length}</span>
					</button>
					<button type="button" className="call-leave" onClick={() => void leave()} title="Leave the call">
						<PhoneOff size={18} /> Leave
					</button>
					{info.can_end && (
						<button type="button" className="call-chip danger" onClick={() => void endForAll()}>
							End for everyone
						</button>
					)}
				</div>
			</footer>
		</div>
	);
}

function TranscribePill({ state, progress }: { state: string; progress: number }) {
	const text =
		state === "loading"
			? `Getting captions ready ${Math.round(progress * 100)}%`
			: state === "listening"
				? "Transcribing you"
				: state === "slow"
					? "Captions falling behind"
					: state === "error"
						? "Captions unavailable on this device"
						: "Mic off";
	return <span className={`call-pill ${state === "error" || state === "slow" ? "warn" : "rec"}`}>{text}</span>;
}

function AudioUnlock() {
	const room = useRoomContext();
	const { mergedProps } = useStartAudio({ room, props: {} });
	if ((mergedProps.style as { display?: string } | undefined)?.display === "none") return null;
	return (
		<button type="button" {...mergedProps} className="call-banner call-banner-button">
			<Volume2 size={14} /> Click to hear the others
		</button>
	);
}

function MediaToggle({ source, on, off, label, invert = false }: { source: Track.Source.Microphone | Track.Source.Camera | Track.Source.ScreenShare; on: ReactNode; off: ReactNode; label: string; invert?: boolean }) {
	const { toggle, enabled, pending } = useTrackToggle({ source, onDeviceError: (e) => toast(e.name === "NotAllowedError" ? `Your browser blocked the ${label}.` : e.message) });
	// mic and camera look "off" (red) when disabled; screen share looks "active" when sharing
	const cls = invert ? (enabled ? "active" : "") : enabled ? "" : "off";
	return (
		<button type="button" className={`call-round ${cls}`} disabled={pending} onClick={() => void toggle()} aria-pressed={enabled} title={`${enabled ? (invert ? "Stop" : "Turn off") : invert ? "Start" : "Turn on"} ${label}`}>
			{enabled || invert ? on : off}
		</button>
	);
}

/** Tiles laid out to fill the space: the column count that makes the biggest 16:9 tiles. */
function Grid({ tracks, me }: { tracks: TrackReferenceOrPlaceholder[]; me: number }) {
	const ref = useRef<HTMLDivElement>(null);
	const [box, setBox] = useState({ w: 800, h: 450 });
	useEffect(() => {
		const el = ref.current;
		if (!el) return;
		const ro = new ResizeObserver(([e]) => setBox({ w: e.contentRect.width, h: e.contentRect.height }));
		ro.observe(el);
		return () => ro.disconnect();
	}, []);
	const n = Math.max(tracks.length, 1);
	const gap = 12;
	let best = { cols: 1, w: 0 };
	for (let cols = 1; cols <= n; cols++) {
		const rows = Math.ceil(n / cols);
		const w = Math.min((box.w - gap * (cols - 1)) / cols, ((box.h - gap * (rows - 1)) / rows) * (16 / 9));
		if (w > best.w) best = { cols, w };
	}
	return (
		<div ref={ref} className="call-grid">
			<div className="call-grid-inner" style={{ gridTemplateColumns: `repeat(${best.cols}, ${Math.floor(best.w)}px)`, gap }}>
				{tracks.map((t) => (
					<Tile key={`${t.participant.identity}-${t.source}`} t={t} me={me} />
				))}
			</div>
		</div>
	);
}

function Tile({ t, me, small = false }: { t: TrackReferenceOrPlaceholder; me: number; small?: boolean }) {
	const p = t.participant;
	const speaking = useIsSpeaking(p);
	const { quality } = useConnectionQualityIndicator({ participant: p });
	const { attributes } = useParticipantAttributes({ participant: p });
	const screen = t.source === Track.Source.ScreenShare;
	const hasVideo = isTrackReference(t) && !t.publication.isMuted && t.publication.track;
	const micOff = !p.isMicrophoneEnabled;
	const mine = p.identity === String(me);
	const name = `${p.name || "Someone"}${mine ? " (you)" : ""}`;
	const avatar = (() => {
		try {
			return (JSON.parse(p.metadata || "{}") as { avatar?: number | null }).avatar ?? null;
		} catch {
			return null;
		}
	})();
	const ref = useRef<HTMLDivElement>(null);

	return (
		<div ref={ref} className={`call-tile ${speaking && !screen ? "speaking" : ""} ${small ? "small" : ""} ${screen ? "screen" : ""}`}>
			{hasVideo ? (
				<VideoTrack trackRef={t} className={`call-video ${screen ? "contain" : ""} ${mine && !screen ? "mirror" : ""}`} />
			) : (
				<div className="call-tile-empty">
					<span className="call-avatar">
						<Avatar user={{ id: Number(p.identity) || 0, name: p.name || "?", avatar }} className="grid size-full place-items-center [&>img]:size-full [&>img]:object-cover" />
					</span>
				</div>
			)}
			<div className="call-tile-label">
				{micOff && !screen && <MicOff size={12} className="call-mic-off" />}
				<span>{screen ? `${p.name || "Someone"}'s screen` : name}</span>
				{quality === ConnectionQuality.Poor && <WifiOff size={12} className="call-weak" />}
			</div>
			{attributes?.hand === "up" && !screen && (
				<span className="call-hand" title="Hand raised">
					<Hand size={14} />
				</span>
			)}
			{screen && (
				<button type="button" className="call-icon call-fullscreen" onClick={() => void ref.current?.requestFullscreen?.()} aria-label="Full screen">
					<Maximize2 size={15} />
				</button>
			)}
		</div>
	);
}

function CaptionBar({ captions }: { captions: Caption[] }) {
	if (!captions.length) return null;
	return (
		<div className="call-captions" aria-live="polite">
			{captions.slice(-2).map((c, i) => (
				<p key={`${c.identity}-${c.at}-${i}`} className={c.live ? "live" : undefined}>
					<b>{c.name.split(" ")[0]}:</b> {c.text}
				</p>
			))}
		</div>
	);
}

function ChatPanel({ messages, me, onSend }: { messages: ChatMessage[]; me: number; onSend: (body: string) => Promise<void> }) {
	const [text, setText] = useState("");
	const [busy, setBusy] = useState(false);
	const list = useRef<HTMLOListElement>(null);
	useEffect(() => {
		list.current?.scrollTo({ top: list.current.scrollHeight, behavior: "smooth" });
	}, [messages.length]);
	return (
		<div className="call-chat">
			<ol ref={list} className="call-chat-list">
				{messages.length === 0 && <li className="call-muted call-chat-empty">Messages are seen by everyone in the call and kept with the session. Text only.</li>}
				{messages.map((m, i) => {
					const mine = m.author?.id === me;
					const same = i > 0 && messages[i - 1].author?.id === m.author?.id;
					return (
						<li key={m.id} className={`call-msg ${mine ? "mine" : ""}`}>
							{!same && (
								<p className="call-msg-head">
									<b>{mine ? "You" : (m.author?.name ?? "Former member")}</b> <span>{new Date(m.sent_at).toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" })}</span>
								</p>
							)}
							<p className="call-msg-body">{m.body}</p>
						</li>
					);
				})}
			</ol>
			<form
				className="call-chat-form"
				onSubmit={async (e) => {
					e.preventDefault();
					const body = text.trim();
					if (!body || busy) return;
					setBusy(true);
					try {
						await onSend(body);
						setText("");
					} catch (err) {
						toast(message(err));
					} finally {
						setBusy(false);
					}
				}}
			>
				<input value={text} onChange={(e) => setText(e.target.value)} maxLength={1000} placeholder="Send a message" aria-label="Message" />
				<button type="submit" className="call-icon" disabled={!text.trim() || busy} aria-label="Send">
					<Send size={16} />
				</button>
			</form>
		</div>
	);
}

function PersonRow({ p, me }: { p: Participant; me: number }) {
	const { attributes } = useParticipantAttributes({ participant: p });
	const speaking = useIsSpeaking(p);
	return (
		<li className="call-person">
			<span className={`call-avatar sm ${speaking ? "speaking" : ""}`}>
				<Avatar user={{ id: Number(p.identity) || 0, name: p.name || "?", avatar: null }} className="grid size-full place-items-center" />
			</span>
			<span className="call-person-name">
				{p.name || "Someone"}
				{p.identity === String(me) && <span className="call-muted"> (you)</span>}
			</span>
			{attributes?.hand === "up" && <Hand size={14} className="call-hand-inline" />}
			{p.isScreenShareEnabled && <MonitorUp size={14} className="call-muted" />}
			{p.isMicrophoneEnabled ? <Mic size={14} className="call-muted" /> : <MicOff size={14} className="call-mic-off" />}
		</li>
	);
}

function PeoplePanel({ participants, me }: { participants: Participant[]; me: number }) {
	const sorted = [...participants].sort((a, b) => Number(b.identity === String(me)) - Number(a.identity === String(me)));
	return (
		<ul className="call-people">
			{sorted.map((p) => (
				<PersonRow key={p.identity} p={p} me={me} />
			))}
		</ul>
	);
}
