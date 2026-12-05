/**
 * Study Together (docs/community/circle-video-calls.md): the circle's planned video calls. Live and joinable ones on top,
 * then what's coming up, then past calls with their summary. Any member plans a session; its creator or the circle's
 * owner changes or cancels it. Join turns on 10 minutes before the start. Changes arrive over the circle's live socket.
 */
import { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router";
import { CalendarClock, CalendarPlus, Captions, Check, Clock, FileText, Pencil, Plus, RotateCw, Sparkles, Trash2, Users, Video, X } from "lucide-react";
import { Button, Dialog, ErrorNote, Field, Input, Loading, Select, TextArea } from "@/components/fork/ui";
import { Markdown } from "@/components/markdown";
import { toast } from "@/lib/toast";
import { firstName, message, tone, type CircleDetail } from "@/lib/circles";
import { callPath, callsApi, fromLocalInput, toLocalInput, untilText, whenText, type CallSession, type SessionDetail, type SessionDraft, type SessionStatus } from "@/lib/calls";
import { Face, type Bus } from "./parts";

const LENGTHS = [15, 30, 45, 60, 90, 120, 180];

/** The status as of now, worked out on this page so countdowns and Join turn on without a refetch. */
function phaseAt(s: CallSession, now: number): SessionStatus {
	if (s.status === "cancelled" || s.status === "ended") return s.status;
	if (now > +new Date(s.closes_at)) return "ended";
	if (s.status === "live") return "live";
	return now >= +new Date(s.opens_at) ? "open" : "upcoming";
}

function useNow(every = 15_000, offset = 0) {
	const [now, setNow] = useState(() => Date.now() + offset);
	useEffect(() => {
		const h = setInterval(() => setNow(Date.now() + offset), every);
		return () => clearInterval(h);
	}, [every, offset]);
	return now;
}

export default function Together({ circle, bus, resync }: { circle: CircleDetail; bus: Bus; resync: number }) {
	const [sessions, setSessions] = useState<CallSession[] | null>(null);
	const [enabled, setEnabled] = useState(true);
	const [offset, setOffset] = useState(0);
	const [error, setError] = useState("");
	const [editing, setEditing] = useState<CallSession | "new" | null>(null);
	const [open, setOpen] = useState<number | null>(null);
	const now = useNow(15_000, offset);
	const navigate = useNavigate();
	const t = tone(circle.color);

	const load = useCallback(
		() =>
			callsApi
				.list(circle.id)
				.then((r) => {
					setSessions(r.sessions);
					setEnabled(r.calls_enabled);
					setOffset(+new Date(r.server_time) - Date.now());
					setError("");
				})
				.catch((e) => setError(message(e))),
		[circle.id],
	);
	useEffect(() => void load(), [load, resync]);
	useEffect(() => bus.on((e) => e.type === "session" && void load()), [bus, load]);

	const groups = useMemo(() => {
		const all = (sessions ?? []).map((s) => ({ ...s, phase: phaseAt(s, now) }));
		return {
			now: all.filter((s) => s.phase === "live" || s.phase === "open"),
			next: all.filter((s) => s.phase === "upcoming"),
			past: all.filter((s) => s.phase === "ended" || s.phase === "cancelled"),
		};
	}, [sessions, now]);

	if (!sessions && !error) return <Loading />;

	return (
		<section className="flex flex-col gap-7">
			<div className="flex flex-wrap items-end justify-between gap-4">
				<div>
					<h2 className="fork-display text-[26px]">Study together, face to face</h2>
					<p className="mt-1 max-w-[560px] text-[13px] leading-[1.7] text-fork-muted">
						Plan a call for the circle. It shows up in everyone's calendar, and you can join from 10 minutes before the start: video, screen share and chat, on the app's own server.
					</p>
				</div>
				<Button onClick={() => setEditing("new")}>
					<Plus size={14} /> Plan a session
				</Button>
			</div>

			{error && <ErrorNote>{error}</ErrorNote>}
			{!enabled && (
				<p className="rounded-[14px] border border-dashed border-fork-line px-4 py-3 text-[12.5px] text-fork-muted">
					Video calls aren't set up on this server yet, so Join stays off. You can still plan sessions; they go in everyone's calendar.
				</p>
			)}

			{groups.now.map((s) => (
				<LiveCard key={s.id} s={s} phase={s.phase} now={now} accent={t} enabled={enabled} onJoin={() => navigate(callPath(circle.id, s.id))} onOpen={() => setOpen(s.id)} />
			))}

			<div>
				<h3 className="text-[11px] font-bold tracking-[0.08em] text-fork-muted uppercase">Coming up</h3>
				{groups.next.length === 0 ? (
					<button
						type="button"
						onClick={() => setEditing("new")}
						className="mt-2 flex w-full cursor-pointer items-center gap-4 rounded-[18px] border border-dashed border-fork-line px-5 py-5 text-left hover:bg-fork-soft"
					>
						<span className="grid size-11 place-items-center rounded-[14px] bg-fork-soft text-fork-muted">
							<CalendarPlus size={20} strokeWidth={1.6} />
						</span>
						<span>
							<b className="block text-[13.5px] font-semibold">Nothing planned yet</b>
							<span className="text-[12.5px] text-fork-muted">Pick a time that suits the group. Everyone gets it in their calendar.</span>
						</span>
					</button>
				) : (
					<ul className="mt-2 flex flex-col gap-2.5">
						{groups.next.map((s) => (
							<UpcomingRow key={s.id} s={s} now={now} accent={t} onEdit={() => setEditing(s)} onOpen={() => setOpen(s.id)} />
						))}
					</ul>
				)}
			</div>

			{groups.past.length > 0 && (
				<div>
					<h3 className="text-[11px] font-bold tracking-[0.08em] text-fork-muted uppercase">Past sessions</h3>
					<ul className="mt-2 flex flex-col">
						{groups.past.map((s) => (
							<PastRow key={s.id} s={s} phase={s.phase} onOpen={() => setOpen(s.id)} />
						))}
					</ul>
				</div>
			)}

			<Dialog open={editing !== null} onClose={() => setEditing(null)} title={editing === "new" ? "Plan a session" : "Change the session"}>
				{editing !== null && (
					<SessionForm
						key={editing === "new" ? "new" : editing.id}
						initial={editing === "new" ? undefined : editing}
						onSubmit={async (d) => {
							if (editing === "new") await callsApi.create(circle.id, d);
							else await callsApi.edit(circle.id, editing.id, d);
							toast(editing === "new" ? "Planned. It's in everyone's calendar." : "Saved");
							setEditing(null);
							void load();
						}}
						onCancelSession={
							editing !== "new"
								? async () => {
										if (!window.confirm(`Cancel “${editing.title}” for everyone?`)) return;
										await callsApi.cancel(circle.id, editing.id);
										toast("Cancelled");
										setEditing(null);
										void load();
									}
								: undefined
						}
					/>
				)}
			</Dialog>

			<SessionDialog circle={circle} sessionId={open} bus={bus} onClose={() => setOpen(null)} onJoin={(id) => navigate(callPath(circle.id, id))} enabled={enabled} />
		</section>
	);
}

type Accent = ReturnType<typeof tone>;

function Faces({ people, max = 5, size = 28 }: { people: CallSession["in_call"]; max?: number; size?: number }) {
	return (
		<span className="flex items-center">
			{people.slice(0, max).map((p, i) => (
				<span key={p.id} style={{ marginLeft: i ? -8 : 0 }}>
					<Face person={p} size={size} ring="light-dark(#fff, #161616)" />
				</span>
			))}
			{people.length > max && <span className="ml-1.5 text-[11px] font-semibold text-fork-muted">+{people.length - max}</span>}
		</span>
	);
}

function LiveCard({ s, phase, now, accent, enabled, onJoin, onOpen }: { s: CallSession; phase: SessionStatus; now: number; accent: Accent; enabled: boolean; onJoin: () => void; onOpen: () => void }) {
	const live = phase === "live" && s.in_call.length > 0;
	const startsIn = +new Date(s.starts_at) - now;
	return (
		<article className="relative overflow-hidden rounded-[24px] border px-6 py-5" style={{ borderColor: accent.line, background: `linear-gradient(115deg, light-dark(#fff,#161616) 25%, ${accent.wash})` }}>
			<div className="flex flex-wrap items-center gap-5">
				<span className="relative grid size-14 flex-none place-items-center rounded-[18px] text-white" style={{ background: accent.ink }}>
					<Video size={24} strokeWidth={1.7} />
					{live && <span className="absolute -top-1 -right-1 size-3.5 animate-pulse rounded-full border-2 border-white bg-[#e5484d]" />}
				</span>
				<button type="button" onClick={onOpen} className="min-w-0 flex-1 cursor-pointer text-left">
					<p className="flex items-center gap-2 text-[11px] font-bold tracking-[0.08em] uppercase" style={{ color: accent.ink }}>
						{live ? (
							<>
								<span className="size-1.5 rounded-full bg-[#e5484d]" /> Live now
							</>
						) : startsIn > 0 ? (
							`Starts ${untilText(startsIn)} · join now`
						) : (
							"On now · nobody in yet"
						)}
					</p>
					<h3 className="mt-1 truncate text-[19px] font-semibold">{s.title}</h3>
					<p className="mt-0.5 text-[12.5px] text-fork-muted">
						{whenText(s)}
						{s.transcript_on && " · transcripts allowed"}
					</p>
				</button>
				<div className="flex items-center gap-4">
					{s.in_call.length > 0 && (
						<span className="flex items-center gap-2">
							<Faces people={s.in_call} />
							<span className="text-[12px] text-fork-muted">{s.in_call.length} in call</span>
						</span>
					)}
					<Button onClick={onJoin} disabled={!enabled} title={enabled ? undefined : "Video calls aren't set up on this server"}>
						<Video size={14} /> Join
					</Button>
				</div>
			</div>
		</article>
	);
}

function DateBlock({ iso, accent }: { iso: string; accent: Accent }) {
	const d = new Date(iso);
	return (
		<span className="flex w-14 flex-none flex-col items-center rounded-[14px] py-2 leading-none" style={{ background: accent.wash, color: accent.ink }}>
			<span className="text-[10px] font-bold tracking-[0.08em] uppercase">{d.toLocaleDateString(undefined, { month: "short" })}</span>
			<span className="mt-1 text-[22px] font-semibold">{d.getDate()}</span>
			<span className="mt-1 text-[10px] font-medium">{d.toLocaleDateString(undefined, { weekday: "short" })}</span>
		</span>
	);
}

function UpcomingRow({ s, now, accent, onEdit, onOpen }: { s: CallSession; now: number; accent: Accent; onEdit: () => void; onOpen: () => void }) {
	const opensIn = +new Date(s.opens_at) - now;
	return (
		<li className="flex items-center gap-4 rounded-[18px] border border-fork-line px-4 py-3.5">
			<DateBlock iso={s.starts_at} accent={accent} />
			<button type="button" onClick={onOpen} className="min-w-0 flex-1 cursor-pointer text-left">
				<h4 className="truncate text-[14.5px] font-semibold">{s.title}</h4>
				<p className="mt-0.5 flex flex-wrap items-center gap-x-2 text-[12px] text-fork-muted">
					<span className="inline-flex items-center gap-1">
						<Clock size={12} /> {whenText(s).split(" · ")[1]} · {s.minutes} min
					</span>
					{s.created_by && <span>· planned by {firstName(s.created_by.name)}</span>}
					{s.transcript_on && (
						<span className="inline-flex items-center gap-1">
							· <Captions size={12} /> transcripts allowed
						</span>
					)}
				</p>
				{s.agenda && <p className="mt-1 line-clamp-1 text-[12.5px]">{s.agenda}</p>}
			</button>
			<span className="hidden rounded-full border border-fork-line px-2.5 py-1 text-[11px] font-semibold text-fork-muted sm:inline">Join opens {untilText(opensIn)}</span>
			{s.can_edit && (
				<Button size="sm" variant="ghost" onClick={onEdit} aria-label={`Change ${s.title}`}>
					<Pencil size={13} />
				</Button>
			)}
		</li>
	);
}

function PastRow({ s, phase, onOpen }: { s: CallSession; phase: SessionStatus; onOpen: () => void }) {
	const cancelled = phase === "cancelled";
	const note = cancelled
		? "Cancelled"
		: s.summary_state === "done"
			? "Summary ready"
			: s.summary_state === "running"
				? "Writing the summary…"
				: s.started_at
					? "No summary"
					: "Nobody joined";
	return (
		<li className="border-b border-fork-line last:border-0">
			<button type="button" onClick={onOpen} disabled={cancelled} className="flex w-full cursor-pointer items-center gap-3 py-3 text-left disabled:cursor-default">
				<span className={`grid size-9 flex-none place-items-center rounded-[12px] ${cancelled ? "bg-fork-soft text-fork-muted" : "bg-fork-soft text-fork-ink"}`}>
					{cancelled ? <X size={15} /> : s.summary_state === "done" ? <Sparkles size={15} /> : <FileText size={15} />}
				</span>
				<span className="min-w-0 flex-1">
					<b className={`block truncate text-[13.5px] font-semibold ${cancelled ? "text-fork-muted line-through" : ""}`}>{s.title}</b>
					<span className="text-[12px] text-fork-muted">{whenText(s)}</span>
				</span>
				<span className={`text-[11.5px] font-semibold ${s.summary_state === "done" ? "text-[color:light-dark(#2f6b4b,#76b390)]" : "text-fork-muted"}`}>{note}</span>
			</button>
		</li>
	);
}

/** The next half hour, an hour from now: a sensible default start */
function soonSlot() {
	const d = new Date(Date.now() + 60 * 60_000);
	d.setMinutes(d.getMinutes() < 30 ? 30 : 60, 0, 0);
	return d;
}

function SessionForm({ initial, onSubmit, onCancelSession }: { initial?: CallSession; onSubmit: (d: SessionDraft) => Promise<void>; onCancelSession?: () => Promise<void> }) {
	const [title, setTitle] = useState(initial?.title ?? "");
	const [agenda, setAgenda] = useState(initial?.agenda ?? "");
	const [when, setWhen] = useState(() => toLocalInput(initial ? new Date(initial.starts_at) : soonSlot()));
	const [minutes, setMinutes] = useState(initial?.minutes ?? 60);
	const [transcripts, setTranscripts] = useState(initial?.transcript_on ?? true);
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState("");

	return (
		<form
			className="flex flex-col gap-4"
			onSubmit={async (e) => {
				e.preventDefault();
				setBusy(true);
				setError("");
				try {
					await onSubmit({ title: title.trim(), agenda: agenda.trim(), starts_at: fromLocalInput(when), minutes, transcript_on: transcripts });
				} catch (err) {
					setError(message(err));
				} finally {
					setBusy(false);
				}
			}}
		>
			<Field label="What's it about">
				<Input value={title} onChange={(e) => setTitle(e.target.value)} maxLength={100} placeholder="Graphs: BFS and DFS" required autoFocus />
			</Field>
			<div className="grid grid-cols-[1fr_auto] gap-3">
				<Field label="Starts" hint={`Your time (${Intl.DateTimeFormat().resolvedOptions().timeZone})`}>
					<Input type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)} required />
				</Field>
				<Field label="Length">
					<Select value={minutes} onChange={(e) => setMinutes(Number(e.target.value))}>
						{LENGTHS.map((m) => (
							<option key={m} value={m}>
								{m < 60 ? `${m} min` : `${m / 60} h${m % 60 ? " 30" : ""}`}
							</option>
						))}
					</Select>
				</Field>
			</div>
			<Field label="Agenda" hint="Optional. It also helps the summary afterwards.">
				<TextArea rows={3} value={agenda} onChange={(e) => setAgenda(e.target.value)} maxLength={1000} placeholder="1. Go through last week's doubts  2. Solve two problems together" />
			</Field>
			<label className="flex cursor-pointer items-start gap-3 rounded-[14px] bg-fork-soft px-3.5 py-3">
				<input type="checkbox" checked={transcripts} onChange={(e) => setTranscripts(e.target.checked)} className="mt-0.5 size-4 accent-fork-ink" />
				<span>
					<b className="block text-[12.5px] font-semibold">Allow transcripts and a summary</b>
					<span className="text-[11.5px] leading-[1.6] text-fork-muted">
						Each person still decides for themselves when they join. Speech is turned into text in their own browser; no audio is recorded or uploaded.
					</span>
				</span>
			</label>
			{error && <ErrorNote>{error}</ErrorNote>}
			<div className="flex items-center justify-between gap-3 pt-1">
				{onCancelSession ? (
					<Button variant="ghost" size="sm" onClick={() => void onCancelSession().catch((e) => setError(message(e)))}>
						<Trash2 size={13} /> Cancel session
					</Button>
				) : (
					<span />
				)}
				<Button type="submit" disabled={busy || !title.trim()}>
					{busy ? "Saving…" : initial ? "Save" : "Plan it"}
				</Button>
			</div>
		</form>
	);
}

function minutesText(seconds: number) {
	const m = Math.round(seconds / 60);
	return m < 1 ? "under a minute" : m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${m % 60} min`;
}

function SessionDialog({ circle, sessionId, bus, onClose, onJoin, enabled }: { circle: CircleDetail; sessionId: number | null; bus: Bus; onClose: () => void; onJoin: (id: number) => void; enabled: boolean }) {
	const [title, setTitle] = useState("Session");
	return (
		<Dialog open={sessionId !== null} onClose={onClose} title={title} wide>
			{sessionId !== null && <SessionBody key={sessionId} circle={circle} sessionId={sessionId} bus={bus} onJoin={onJoin} enabled={enabled} onTitle={setTitle} />}
		</Dialog>
	);
}

function SessionBody({ circle, sessionId, bus, onJoin, enabled, onTitle }: { circle: CircleDetail; sessionId: number; bus: Bus; onJoin: (id: number) => void; enabled: boolean; onTitle: (t: string) => void }) {
	const [d, setD] = useState<SessionDetail | null>(null);
	const [error, setError] = useState("");
	const [showTranscript, setShowTranscript] = useState(false);
	const owner = circle.my_role === "owner";

	const load = useCallback(
		() =>
			callsApi
				.get(circle.id, sessionId)
				.then((r) => {
					setD(r);
					onTitle(r.title);
					setError("");
				})
				.catch((e) => setError(message(e))),
		[circle.id, sessionId, onTitle],
	);
	useEffect(() => void load(), [load]);
	useEffect(() => bus.on((e) => e.type === "session" && e.id === sessionId && void load()), [bus, load, sessionId]);

	const act = async (fn: () => Promise<unknown>, done: string) => {
		try {
			await fn();
			toast(done);
			load();
		} catch (e) {
			toast(message(e));
		}
	};

	const y = d?.summary;
	return (
		<>
			{error && <ErrorNote>{error}</ErrorNote>}
			{!d && !error && <Loading />}
			{d && (
				<div className="flex flex-col gap-5">
					<p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[12.5px] text-fork-muted">
						<span className="inline-flex items-center gap-1.5">
							<CalendarClock size={13} /> {whenText(d)}
						</span>
						{d.created_by && <span>Planned by {d.created_by.name}</span>}
						{d.status === "cancelled" && <b className="text-[color:light-dark(#a4442f,#e07a63)]">Cancelled</b>}
					</p>
					{d.agenda && <p className="rounded-[14px] bg-fork-soft px-4 py-3 text-[13px] whitespace-pre-wrap">{d.agenda}</p>}

					{(d.status === "open" || d.status === "live") && (
						<div className="flex items-center justify-between gap-3 rounded-[14px] border border-fork-line px-4 py-3">
							<span className="text-[13px]">{d.in_call.length ? `${d.in_call.map((p) => firstName(p.name)).join(", ")} ${d.in_call.length === 1 ? "is" : "are"} in the call.` : "The call is open."}</span>
							<Button size="sm" onClick={() => onJoin(d.id)} disabled={!enabled}>
								<Video size={13} /> Join
							</Button>
						</div>
					)}

					{d.status === "ended" && (
						<>
							{d.people.length > 0 && (
								<section>
									<h3 className="flex items-center gap-1.5 text-[11px] font-bold tracking-[0.08em] text-fork-muted uppercase">
										<Users size={12} /> Who came · {d.people.length}
									</h3>
									<ul className="mt-2 flex flex-wrap gap-2">
										{d.people.map((p) => (
											<li key={p.id} className="flex items-center gap-2 rounded-full bg-fork-soft py-1 pr-3 pl-1 text-[12px]">
												<Face person={p} size={22} /> {firstName(p.name)} <span className="text-fork-muted">· {minutesText(p.seconds)}</span>
											</li>
										))}
									</ul>
								</section>
							)}

							<section className="rounded-[18px] border border-fork-line px-5 py-4">
								<h3 className="flex items-center gap-1.5 text-[11px] font-bold tracking-[0.08em] text-fork-muted uppercase">
									<Sparkles size={12} /> Summary
								</h3>
								{!y || y.state === "running" ? (
									<p className="mt-2 text-[13px] text-fork-muted">{d.started_at ? "Writing the summary… it appears here in a moment." : "Nobody joined this session."}</p>
								) : y.state !== "done" ? (
									<div className="mt-2 flex flex-wrap items-center justify-between gap-3">
										<p className="text-[13px] text-fork-muted">{y.note || "No summary was written."}</p>
										{d.can_edit && (y.state === "failed" || y.state === "skipped") && (
											<Button size="sm" variant="secondary" onClick={() => act(() => callsApi.retrySummary(circle.id, d.id), "Writing it again…")}>
												<RotateCw size={13} /> Try again
											</Button>
										)}
									</div>
								) : (
									<div className="mt-2 flex flex-col gap-4">
										<Markdown className="text-[13.5px] leading-[1.7]">{y.summary_md}</Markdown>
										{y.decisions.length > 0 && (
											<div>
												<h4 className="text-[12px] font-semibold">Agreed</h4>
												<ul className="mt-1 list-disc pl-5 text-[13px]">
													{y.decisions.map((x, i) => (
														<li key={i}>{x}</li>
													))}
												</ul>
											</div>
										)}
										{y.action_items.length > 0 && (
											<div>
												<h4 className="text-[12px] font-semibold">To do</h4>
												<ul className="mt-1.5 flex flex-col gap-1.5">
													{y.action_items.map((a) => {
														const mine = a.who === circle.me || a.who === null;
														return (
															<li key={a.index} className="flex items-center gap-3 rounded-[12px] bg-fork-soft px-3 py-2 text-[13px]">
																<span className="min-w-0 flex-1">
																	{a.what}
																	<span className="text-fork-muted">
																		{" "}
																		· {a.who === circle.me ? "you" : (a.who_name ?? "anyone")}
																		{a.due && ` · by ${new Date(`${a.due}T00:00:00`).toLocaleDateString(undefined, { day: "numeric", month: "short" })}`}
																	</span>
																</span>
																{mine &&
																	(a.added ? (
																		<span className="inline-flex items-center gap-1 text-[11.5px] font-semibold text-[color:light-dark(#2f6b4b,#76b390)]">
																			<Check size={13} /> In your calendar
																		</span>
																	) : (
																		<Button size="sm" variant="secondary" onClick={() => act(() => callsApi.addAction(circle.id, d.id, a.index), "Added to your calendar")}>
																			<CalendarPlus size={13} /> Add to my calendar
																		</Button>
																	))}
															</li>
														);
													})}
												</ul>
											</div>
										)}
										{y.topics.length > 0 && (
											<p className="flex flex-wrap gap-1.5">
												{y.topics.map((x) => (
													<span key={x.key} className="rounded-full border border-fork-line px-2.5 py-0.5 text-[11px] font-semibold text-fork-muted">
														{x.label}
													</span>
												))}
											</p>
										)}
										<p className="text-[11px] text-fork-muted">
											Written by the assistant from what {y.transcribed} of {y.attended} {y.attended === 1 ? "person" : "people"} said (only those who turned on transcription) and the chat. Check it against your own notes.
										</p>
									</div>
								)}
							</section>

							<section>
								<div className="flex items-center justify-between gap-3">
									<button type="button" onClick={() => setShowTranscript((v) => !v)} className="flex cursor-pointer items-center gap-1.5 text-[12.5px] font-semibold">
										<FileText size={13} /> {showTranscript ? "Hide" : "Show"} transcript and chat · {d.transcript.length} {d.transcript.length === 1 ? "line" : "lines"}
									</button>
									{owner && d.transcript.length > 0 && (
										<Button
											size="sm"
											variant="ghost"
											onClick={() => window.confirm("Delete this call's transcript and chat for everyone? The summary stays.") && act(() => callsApi.deleteTranscript(circle.id, d.id), "Transcript deleted")}
										>
											<Trash2 size={13} /> Delete
										</Button>
									)}
								</div>
								{showTranscript && (
									<ol className="mt-2 max-h-80 overflow-y-auto rounded-[14px] border border-fork-line px-4 py-2 text-[13px]">
										{d.transcript.length === 0 && <li className="py-2 text-fork-muted">Nothing was transcribed.</li>}
										{d.transcript.map((line, i) => (
											<li key={i} className="flex gap-3 border-b border-fork-line py-1.5 last:border-0">
												<span className="w-12 flex-none font-mono text-[11px] text-fork-muted tabular-nums">{line.at}</span>
												<span className="min-w-0">
													<b className="font-semibold">{line.who}</b>
													{line.chat && <span className="text-[11px] text-fork-muted"> · chat</span>}: {line.text}
												</span>
											</li>
										))}
									</ol>
								)}
							</section>
						</>
					)}
				</div>
			)}
		</>
	);
}
