/**
 * One study circle (docs/study-circles.md): the header with its seat ring, and four tabs: Feed (messages and doubts,
 * live), Skill Exchange, Library, and Study Together (coming soon). People (members, requests, invites, block,
 * report, leave) and Settings (owner) open in dialogs. The live socket's events are handed to the open tab.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router";
import { ArrowLeft, CalendarClock, Settings2, Users, Video } from "lucide-react";
import { Button, Dialog, ErrorNote, Field, Input, Loading } from "@/components/fork/ui";
import { toast } from "@/lib/toast";
import { circlesApi, firstName, message, tone, useCircleLive, type CircleDetail, type LiveEvent, type LiveState, type Person } from "@/lib/circles";
import Feed from "./feed";
import Library from "./library";
import SkillExchange from "./skills";
import { CircleForm, Face, GoalTag, ReportDialog, SeatRing, VisibilityTag, type Bus } from "./parts";

const TABS = [
	["feed", "Feed"],
	["skills", "Skill Exchange"],
	["library", "Library"],
	["together", "Study Together"],
] as const;
type Tab = (typeof TABS)[number][0];

export default function CircleRoom() {
	const id = Number(useParams().id);
	const [params, setParams] = useSearchParams();
	const tab = (TABS.find(([k]) => k === params.get("tab"))?.[0] ?? "feed") as Tab;
	const [circle, setCircle] = useState<CircleDetail | null>(null);
	const [error, setError] = useState("");
	const [people, setPeople] = useState(false);
	const [settings, setSettings] = useState(false);
	const [resync, setResync] = useState(0);
	const listeners = useRef(new Set<(e: LiveEvent) => void>());
	const [bus] = useState<Bus>(() => ({ on: (fn) => (listeners.current.add(fn), () => void listeners.current.delete(fn)) }));
	const navigate = useNavigate();

	const load = useCallback(
		() =>
			circlesApi
				.get(id)
				.then((c) => {
					setCircle(c);
					setError("");
				})
				.catch((e) => setError(message(e))),
		[id],
	);
	useEffect(() => void load(), [load]);

	const live = useCircleLive(
		id,
		(e) => {
			if (e.type === "removed") {
				toast("You're no longer in this circle.");
				navigate("/study-circles");
				return;
			}
			if (e.type === "members" || e.type === "requests" || e.type === "circle") void load();
			listeners.current.forEach((fn) => fn(e));
		},
		() => {
			void load();
			setResync((n) => n + 1);
		},
	);

	if (error && (!circle || circle.id !== id))
		return (
			<div className="fork-container w-full min-w-0 font-fork">
				<BackLink />
				<div className="mt-6">
					<ErrorNote>{error}</ErrorNote>
				</div>
			</div>
		);
	if (!circle || circle.id !== id)
		return (
			<div className="fork-container w-full min-w-0 font-fork">
				<Loading />
			</div>
		);

	const t = tone(circle.color);
	const owner = circle.my_role === "owner";
	const waiting = circle.requests?.length ?? 0;

	return (
		<div className="fork-container w-full min-w-0">
			<div className="flex flex-col gap-6 font-fork text-fork-ink">
				<BackLink />
				<header className="flex flex-col gap-6 rounded-[26px] border px-6 py-6 sm:flex-row sm:items-center sm:px-8" style={{ borderColor: t.line, background: `linear-gradient(110deg, #fff 30%, ${t.wash})` }}>
					<button type="button" onClick={() => setPeople(true)} className="cursor-pointer self-start rounded-full focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-fork-deep sm:self-center" aria-label="See who's in this circle">
						<SeatRing members={circle.members} size={circle.size} color={circle.color} diameter={128} held={circle.invites?.length ?? 0} />
					</button>
					<div className="min-w-0 flex-1">
						<div className="flex flex-wrap items-center gap-2.5">
							<GoalTag goal={circle.goal} color={circle.color} />
							<VisibilityTag visibility={circle.visibility} />
							<LiveDot state={live} />
						</div>
						<h1 className="fork-display mt-2.5 text-[34px] sm:text-[42px]">{circle.name}</h1>
						{circle.about && <p className="mt-2 max-w-[620px] text-[13.5px] leading-[1.7] text-fork-muted">{circle.about}</p>}
					</div>
					<div className="flex flex-wrap gap-2 sm:flex-col sm:items-stretch">
						<Button variant="secondary" size="sm" onClick={() => setPeople(true)}>
							<Users size={13} /> People
							{waiting > 0 && <span className="ml-0.5 rounded-full bg-fork-ink px-1.5 text-[10px] text-white">{waiting}</span>}
						</Button>
						{owner && (
							<Button variant="ghost" size="sm" onClick={() => setSettings(true)}>
								<Settings2 size={13} /> Settings
							</Button>
						)}
					</div>
				</header>

				<nav className="-mb-2 flex gap-1 overflow-x-auto border-b border-fork-line" aria-label="Circle sections">
					{TABS.map(([k, label]) => (
						<button
							key={k}
							type="button"
							aria-current={tab === k ? "page" : undefined}
							onClick={() => setParams(k === "feed" ? {} : { tab: k }, { replace: true })}
							className={`-mb-px flex cursor-pointer items-center gap-1.5 border-b-2 px-3.5 py-2.5 text-[13px] font-semibold whitespace-nowrap transition-colors ${tab === k ? "border-fork-ink text-fork-ink" : "border-transparent text-fork-muted hover:text-fork-ink"}`}
						>
							{label}
							{k === "feed" && circle.open_doubts > 0 && <span className="rounded-full bg-[color:light-dark(#f6e7c8,#2e250f)] px-1.5 text-[10px] text-[color:light-dark(#8a5a14,#c49051)]">{circle.open_doubts}</span>}
							{k === "library" && circle.links > 0 && <span className="text-[11px] font-medium text-fork-muted">{circle.links}</span>}
							{k === "together" && <span className="rounded-full border border-fork-line px-1.5 text-[9.5px] text-fork-muted">Soon</span>}
						</button>
					))}
				</nav>

				{tab === "feed" && <Feed circle={circle} bus={bus} resync={resync} onChange={load} />}
				{tab === "skills" && <SkillExchange circle={circle} onChange={load} />}
				{tab === "library" && <Library circle={circle} bus={bus} resync={resync} onChange={load} />}
				{tab === "together" && <Together />}
			</div>

			<PeopleDialog open={people} onClose={() => setPeople(false)} circle={circle} reload={load} />
			{owner && (
				<Dialog open={settings} onClose={() => setSettings(false)} title="Circle settings">
					<CircleForm
						key={`${circle.id}-${settings}`}
						initial={{ name: circle.name, about: circle.about, goal: circle.goal, size: circle.size, visibility: circle.visibility }}
						minSize={Math.max(3, circle.members.length + (circle.invites?.length ?? 0))}
						submitLabel="Save"
						onSubmit={async (d) => {
							await circlesApi.edit(circle.id, d);
							setSettings(false);
							toast("Saved");
							void load();
						}}
					/>
					<div className="mt-6 flex items-center justify-between gap-3 border-t border-fork-line pt-4">
						<p className="text-[12px] text-fork-muted">Deleting removes the feed and library for everyone.</p>
						<Button
							variant="secondary"
							size="sm"
							className="!border-[color:light-dark(#f0d3cc,#3e2b27)] !text-[color:light-dark(#a4442f,#e07a63)]"
							onClick={async () => {
								if (!window.confirm(`Delete “${circle.name}” for everyone? This can't be undone.`)) return;
								await circlesApi.remove(circle.id).catch((e) => toast(message(e)));
								navigate("/study-circles");
							}}
						>
							Delete circle
						</Button>
					</div>
				</Dialog>
			)}
		</div>
	);
}

function BackLink() {
	return (
		<Link to="/study-circles" className="inline-flex w-fit items-center gap-1.5 text-[12px] font-semibold text-fork-muted hover:text-fork-ink">
			<ArrowLeft size={13} /> Study Circles
		</Link>
	);
}

function LiveDot({ state }: { state: LiveState }) {
	const on = state === "live";
	return (
		<span className="inline-flex items-center gap-1.5 text-[11px] font-medium text-fork-muted" title={on ? "New messages appear as they're sent" : "Trying to reconnect"}>
			<span className={`size-1.5 rounded-full ${on ? "bg-[color:light-dark(#3a9a62,#2f9159)]" : "bg-[color:light-dark(#d1a14b,#755100)]"}`} />
			{on ? "Live" : state === "closed" ? "Disconnected" : "Reconnecting…"}
		</span>
	);
}

function Together() {
	return (
		<section className="grid grid-cols-1 gap-6 rounded-[22px] border border-dashed border-fork-line px-7 py-9 sm:grid-cols-[1fr_auto] sm:items-center">
			<div>
				<span className="rounded-full border border-fork-line px-2 py-0.5 text-[10px] font-semibold text-fork-muted">Coming soon</span>
				<h2 className="fork-display mt-3 text-[26px]">Study together, face to face</h2>
				<p className="mt-2 max-w-[520px] text-[13px] leading-[1.7] text-fork-muted">
					Plan a session for the circle and join a video call right here when it starts. Until then, agree on a time in the feed.
				</p>
			</div>
			<div className="flex gap-3 text-fork-muted" aria-hidden>
				<span className="grid size-16 place-items-center rounded-[18px] bg-fork-soft">
					<CalendarClock size={26} strokeWidth={1.5} />
				</span>
				<span className="grid size-16 place-items-center rounded-[18px] bg-fork-soft">
					<Video size={26} strokeWidth={1.5} />
				</span>
			</div>
		</section>
	);
}

function PeopleDialog({ open, onClose, circle, reload }: { open: boolean; onClose: () => void; circle: CircleDetail; reload: () => void }) {
	const owner = circle.my_role === "owner";
	const [q, setQ] = useState("");
	const [found, setFound] = useState<Person[]>([]);
	const [reporting, setReporting] = useState<Person | null>(null);
	const navigate = useNavigate();
	const full = circle.open_seats <= 0;

	useEffect(() => {
		if (!open || !owner) return;
		const h = setTimeout(() => circlesApi.people(circle.id, q).then(setFound).catch(() => setFound([])), 200);
		return () => clearTimeout(h);
	}, [open, owner, q, circle.id, circle.members.length, circle.invites?.length]);

	const act = async (fn: () => Promise<unknown>, done?: string) => {
		try {
			await fn();
			if (done) toast(done);
			reload();
		} catch (e) {
			toast(message(e));
		}
	};

	return (
		<>
			<Dialog open={open} onClose={onClose} title="People">
				<div className="flex flex-col gap-6">
					{owner && (circle.requests?.length ?? 0) > 0 && (
						<section>
							<h3 className="text-[11px] font-bold tracking-[0.08em] text-fork-muted uppercase">Asking to join</h3>
							<ul className="mt-2 flex flex-col gap-2">
								{circle.requests!.map((r) => (
									<li key={r.id} className="rounded-[14px] bg-fork-soft px-3.5 py-3">
										<div className="flex items-center gap-3">
											<Face person={r} size={32} />
											<div className="min-w-0 flex-1">
												<p className="text-[13px] font-semibold">{r.name}</p>
												{r.semester && <p className="text-[11px] text-fork-muted">Semester {r.semester}</p>}
											</div>
											<Button size="sm" variant="ghost" onClick={() => act(() => circlesApi.answerRequest(circle.id, r.id, false))}>
												Decline
											</Button>
											<Button size="sm" disabled={full} title={full ? "Every seat is taken" : undefined} onClick={() => act(() => circlesApi.answerRequest(circle.id, r.id, true), `${firstName(r.name)} joined`)}>
												Accept
											</Button>
										</div>
										{r.note && <p className="mt-2 pl-11 text-[12.5px] text-fork-muted">“{r.note}”</p>}
									</li>
								))}
							</ul>
						</section>
					)}

					<section>
						<h3 className="text-[11px] font-bold tracking-[0.08em] text-fork-muted uppercase">
							Members · {circle.members.length} of {circle.size}
						</h3>
						<ul className="mt-2 flex flex-col">
							{circle.members.map((m) => {
								const me = m.id === circle.me;
								const blocked = circle.blocked.includes(m.id);
								return (
									<li key={m.id} className="flex items-center gap-3 border-b border-fork-line py-2.5 last:border-0">
										<Face person={m} size={32} />
										<div className="min-w-0 flex-1">
											<p className="text-[13px] font-semibold">
												{m.name} {me && <span className="font-normal text-fork-muted">(you)</span>}
											</p>
											<p className="text-[11px] text-fork-muted">
												{m.role === "owner" ? "Owner" : "Member"}
												{m.semester ? ` · Semester ${m.semester}` : ""}
												{blocked ? " · Hidden by you" : ""}
											</p>
										</div>
										{!me && (
											<div className="flex gap-1">
												<Button size="sm" variant="ghost" onClick={() => act(() => circlesApi.block(circle.id, m.id), blocked ? "Showing their posts again" : "Their posts are hidden for you")}>
													{blocked ? "Unhide" : "Hide"}
												</Button>
												<Button size="sm" variant="ghost" onClick={() => setReporting(m)}>
													Report
												</Button>
												{owner && (
													<Button
														size="sm"
														variant="ghost"
														onClick={() => window.confirm(`Remove ${m.name} from the circle?`) && act(() => circlesApi.removeMember(circle.id, m.id), `${firstName(m.name)} was removed`)}
													>
														Remove
													</Button>
												)}
											</div>
										)}
									</li>
								);
							})}
						</ul>
					</section>

					{owner && (
						<section>
							<h3 className="text-[11px] font-bold tracking-[0.08em] text-fork-muted uppercase">Invite someone</h3>
							{(circle.invites?.length ?? 0) > 0 && (
								<ul className="mt-2 flex flex-col gap-1.5">
									{circle.invites!.map((i) => (
										<li key={i.id} className="flex items-center gap-3 text-[12.5px]">
											<Face person={i} size={26} />
											<span className="flex-1">
												<b>{i.name}</b> <span className="text-fork-muted">· invited, holds a seat until {new Date(i.expires_at).toLocaleDateString(undefined, { day: "numeric", month: "short" })}</span>
											</span>
											<Button size="sm" variant="ghost" onClick={() => act(() => circlesApi.cancelInvite(circle.id, i.id))}>
												Cancel
											</Button>
										</li>
									))}
								</ul>
							)}
							{full ? (
								<p className="mt-2 text-[12.5px] text-fork-muted">Every seat is taken. Add seats in Settings to invite more.</p>
							) : (
								<>
									<div className="mt-2">
										<Field label="Search your college">
											<Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Type a name" />
										</Field>
									</div>
									<ul className="mt-2 flex max-h-56 flex-col overflow-y-auto">
										{found.map((p) => (
											<li key={p.id} className="flex items-center gap-3 py-1.5">
												<Face person={p} size={28} />
												<span className="flex-1 text-[13px]">
													{p.name} {p.semester && <span className="text-[11px] text-fork-muted">· Sem {p.semester}</span>}
												</span>
												<Button size="sm" variant="secondary" onClick={() => act(() => circlesApi.invite(circle.id, p.id), `Invited ${firstName(p.name)}`)}>
													Invite
												</Button>
											</li>
										))}
										{found.length === 0 && <li className="py-2 text-[12px] text-fork-muted">No one by that name who isn't already here.</li>}
									</ul>
								</>
							)}
						</section>
					)}

					<div className="flex justify-end border-t border-fork-line pt-4">
						<Button
							variant="secondary"
							size="sm"
							onClick={async () => {
								const last = circle.members.length === 1;
								const text = last ? "You're the last member, so leaving deletes the circle. Leave?" : owner ? "Leave? The longest-standing member becomes the owner." : "Leave this circle?";
								if (!window.confirm(text)) return;
								try {
									await circlesApi.leave(circle.id);
									navigate("/study-circles");
								} catch (e) {
									toast(message(e));
								}
							}}
						>
							Leave circle
						</Button>
					</div>
				</div>
			</Dialog>
			<ReportDialog
				open={!!reporting}
				onClose={() => setReporting(null)}
				about={reporting ? firstName(reporting.name) : ""}
				onSend={(note) => circlesApi.report(circle.id, { member_id: reporting!.id, note })}
			/>
		</>
	);
}
