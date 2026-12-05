/**
 * Study Circles' home (docs/community/study-circles.md): invitations to you, your circles as cards with their seat ring and
 * latest message, and Discover: open circles in your college, best match first, with the reasons they fit.
 */
import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router";
import { ArrowDownLeft, ArrowUpRight, CircleHelp, Plus, Users } from "lucide-react";
import { Button, Dialog, ErrorNote, Eyebrow, Loading } from "@/components/fork/ui";
import { toast } from "@/lib/toast";
import { ago, circlesApi, firstName, GOALS, message, tone, type CircleSummary, type Discovered, type Goal, type Home, type Reason } from "@/lib/circles";
import { AskDialog, CircleForm, Empty, GoalTag, SeatRing, SectionTitle, VisibilityTag } from "./parts";

export default function StudyCircles() {
	const [home, setHome] = useState<Home | null>(null);
	const [found, setFound] = useState<Discovered[] | null>(null);
	const [goal, setGoal] = useState<Goal | "">("");
	const [error, setError] = useState("");
	const [creating, setCreating] = useState(false);
	const [asking, setAsking] = useState<Discovered | null>(null);
	const navigate = useNavigate();

	const loadHome = useCallback(() => circlesApi.home().then(setHome).catch((e) => setError(message(e))), []);
	const loadFound = useCallback(() => circlesApi.discover(goal || undefined).then(setFound).catch((e) => setError(message(e))), [goal]);
	useEffect(() => void loadHome(), [loadHome]);
	useEffect(() => void loadFound(), [loadFound]);

	const answer = async (id: number, accept: boolean) => {
		try {
			await circlesApi.answerInvite(id, accept);
			if (accept) navigate(`/study-circles/${id}`);
			else {
				toast("Invitation declined");
				loadHome();
			}
		} catch (e) {
			toast(message(e));
		}
	};

	return (
		<div className="fork-container w-full min-w-0">
			<div className="flex flex-col gap-10 font-fork text-fork-ink">
				<header className="relative overflow-hidden rounded-[26px] border border-fork-line bg-[linear-gradient(100deg,light-dark(#fff,#161616)_40%,light-dark(#f2f6fc,#1a1d20))] px-7 py-8 sm:px-10 sm:py-10">
					<RingsArt />
					<div className="relative max-w-[520px]">
						<Eyebrow>Beyond classes</Eyebrow>
						<h1 className="fork-display mt-3 text-[40px] sm:text-[52px]">Study Circles</h1>
						<p className="mt-3 text-[14px] leading-[1.7] text-fork-muted">
							Three to eight people from your college who help each other. Find the ones who know what you're stuck on, and who need what you
							already know.
						</p>
						<div className="mt-6 flex flex-wrap gap-2">
							<Button onClick={() => setCreating(true)}>
								<Plus size={14} /> Start a circle
							</Button>
							<Button variant="secondary" onClick={() => document.getElementById("discover")?.scrollIntoView({ behavior: "smooth" })}>
								Find one to join
							</Button>
						</div>
					</div>
				</header>

				{error && <ErrorNote>{error}</ErrorNote>}

				{home && home.invites.length > 0 && (
					<section aria-label="Invitations" className="flex flex-col gap-2.5">
						{home.invites.map((i) => (
							<div key={i.circle.id} className="flex flex-col gap-3 rounded-[17px] border px-5 py-4 sm:flex-row sm:items-center sm:gap-4" style={{ borderColor: tone(i.circle.color).line, background: tone(i.circle.color).wash }}>
								<div className="flex min-w-0 flex-1 items-center gap-4">
								<SeatRing members={i.circle.members} size={i.circle.size} color={i.circle.color} diameter={56} label={false} />
								<div className="min-w-0 flex-1">
									<p className="text-[13.5px]">
										<b>{i.invited_by ? firstName(i.invited_by) : "Someone"}</b> invited you to <b>{i.circle.name}</b>
									</p>
									<p className="mt-0.5 line-clamp-1 text-[12px] text-fork-muted">{i.circle.about || GOALS[i.circle.goal]}</p>
								</div>
								</div>
								<div className="flex justify-end gap-2">
									<Button size="sm" variant="ghost" onClick={() => answer(i.circle.id, false)}>
										Decline
									</Button>
									<Button size="sm" onClick={() => answer(i.circle.id, true)}>
										Join circle
									</Button>
								</div>
							</div>
						))}
					</section>
				)}

				<section className="flex flex-col gap-4" aria-labelledby="mine">
					<SectionTitle aside={home && <span className="text-[12px] text-fork-muted">{home.circles.length} of 6 circles</span>}>
						<span id="mine">Your circles</span>
					</SectionTitle>
					{!home ? (
						<Loading />
					) : home.circles.length === 0 ? (
						<Empty title="You're not in a circle yet">Start one with people you know, or ask to join an open circle below.</Empty>
					) : (
						<div className="grid grid-cols-1 gap-4 md:grid-cols-2">
							{home.circles.map((c) => (
								<CircleCard key={c.id} c={c} />
							))}
						</div>
					)}
					{home && home.requests.length > 0 && (
						<p className="text-[12px] text-fork-muted">
							Waiting to hear back from: {home.requests.map((r) => r.circle.name).join(", ")}
						</p>
					)}
				</section>

				<section id="discover" className="flex scroll-mt-6 flex-col gap-4" aria-labelledby="discover-title">
					<SectionTitle
						aside={
							<div className="flex flex-wrap gap-1 rounded-full bg-fork-soft p-1" role="group" aria-label="Filter by focus">
								{([["", "All"], ...Object.entries(GOALS)] as [Goal | "", string][]).map(([k, v]) => (
									<button
										key={k}
										type="button"
										aria-pressed={goal === k}
										onClick={() => setGoal(k)}
										className={`cursor-pointer rounded-full px-3 py-1.5 text-[11.5px] font-semibold transition-colors ${goal === k ? "bg-white text-fork-ink shadow-[0_1px_3px_light-dark(#0000001a,#00000043)]" : "text-fork-muted hover:text-fork-ink"}`}
									>
										{v}
									</button>
								))}
							</div>
						}
					>
						<span id="discover-title">Discover</span>
					</SectionTitle>
					<p className="-mt-2 text-[12.5px] text-fork-muted">Open circles in your college with a free seat. The best fit for what you know and what you need comes first.</p>
					{!found ? (
						<Loading />
					) : found.length === 0 ? (
						<Empty title="No open circles here yet">Start one and set it to Open. It will show up here for everyone else.</Empty>
					) : (
						<ul className="flex flex-col gap-3">
							{found.map((c) => (
								<DiscoverRow
									key={c.id}
									c={c}
									onAsk={() => setAsking(c)}
									onWithdraw={async () => {
										await circlesApi.withdraw(c.id).catch((e) => toast(message(e)));
										loadFound();
										loadHome();
									}}
								/>
							))}
						</ul>
					)}
				</section>
			</div>

			<Dialog open={creating} onClose={() => setCreating(false)} title="Start a circle">
				<CircleForm
					submitLabel="Create circle"
					onSubmit={async (d) => {
						const c = await circlesApi.create(d);
						setCreating(false);
						navigate(`/study-circles/${c.id}`);
					}}
				/>
			</Dialog>
			<AskDialog
				name={asking?.name ?? ""}
				open={!!asking}
				onClose={() => setAsking(null)}
				onSend={async (note) => {
					if (!asking) return;
					await circlesApi.ask(asking.id, note);
					setAsking(null);
					toast("Request sent. You'll see the circle here once the owner accepts.");
					loadFound();
					loadHome();
				}}
			/>
		</div>
	);
}

function CircleCard({ c }: { c: CircleSummary }) {
	const t = tone(c.color);
	return (
		<Link
			to={`/study-circles/${c.id}`}
			className="group flex gap-5 rounded-[20px] border border-fork-line bg-white p-5 transition-[border-color,box-shadow] hover:border-[color:var(--l)] hover:shadow-[0_10px_30px_light-dark(#1a1f2c0f,#d2daec0f)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-fork-deep"
			style={{ ["--l" as string]: t.line }}
		>
			<SeatRing members={c.members} size={c.size} color={c.color} diameter={104} />
			<div className="flex min-w-0 flex-1 flex-col">
				<div className="flex flex-wrap items-center gap-2">
					<GoalTag goal={c.goal} color={c.color} />
					<VisibilityTag visibility={c.visibility} />
					{c.my_role === "owner" && <span className="text-[11px] font-medium text-fork-muted">· You run it</span>}
				</div>
				<h3 className="mt-2 text-[18px] leading-tight font-semibold tracking-[-0.02em]">{c.name}</h3>
				{c.last_post ? (
					<p className="mt-2 line-clamp-2 text-[12.5px] leading-relaxed text-fork-muted">
						<b className="font-semibold text-fork-ink">{firstName(c.last_post.author)}:</b> {c.last_post.doubt && <span className="font-semibold" style={{ color: "light-dark(#8a5a14, #c49051)" }}>Doubt · </span>}
						{c.last_post.body}
					</p>
				) : (
					<p className="mt-2 line-clamp-2 text-[12.5px] leading-relaxed text-fork-muted">{c.about || "No messages yet. Say hello."}</p>
				)}
				<div className="mt-auto flex flex-wrap items-center gap-x-4 gap-y-1 pt-3 text-[11.5px] text-fork-muted">
					{c.open_doubts > 0 && (
						<span className="inline-flex items-center gap-1 font-semibold" style={{ color: "light-dark(#8a5a14, #c49051)" }}>
							<CircleHelp size={12} /> {c.open_doubts} open {c.open_doubts === 1 ? "doubt" : "doubts"}
						</span>
					)}
					{c.last_post && <span>{ago(c.last_post.created_at)}</span>}
					<span className="ml-auto inline-flex items-center gap-1 font-semibold text-fork-ink opacity-0 transition-opacity group-hover:opacity-100">
						Open <ArrowUpRight size={12} />
					</span>
				</div>
			</div>
		</Link>
	);
}

const REASON_ICON: Record<Reason["kind"], typeof Users> = { helps_you: ArrowDownLeft, you_help: ArrowUpRight, close: ArrowDownLeft, semester: Users };

function DiscoverRow({ c, onAsk, onWithdraw }: { c: Discovered; onAsk: () => void; onWithdraw: () => void }) {
	return (
		<li className="flex flex-col gap-4 rounded-[20px] border border-fork-line bg-white p-5 sm:flex-row sm:items-center">
			<SeatRing members={c.members} size={c.size} color={c.color} diameter={84} />
			<div className="min-w-0 flex-1">
				<div className="flex flex-wrap items-center gap-2">
					<h3 className="text-[16px] font-semibold tracking-[-0.015em]">{c.name}</h3>
					<GoalTag goal={c.goal} color={c.color} />
				</div>
				{c.about && <p className="mt-1 line-clamp-2 text-[12.5px] leading-relaxed text-fork-muted">{c.about}</p>}
				{c.match.reasons.length > 0 && (
					<ul className="mt-2.5 flex flex-wrap gap-x-4 gap-y-1.5">
						{c.match.reasons.map((r) => {
							const Icon = REASON_ICON[r.kind];
							return (
								<li key={r.text} className={`inline-flex items-center gap-1.5 text-[12px] ${r.kind === "helps_you" ? "font-semibold text-[color:light-dark(#2f6b4b,#76b390)]" : r.kind === "you_help" ? "font-medium text-[color:light-dark(#28567f,#80b1df)]" : "text-fork-muted"}`}>
									<Icon size={13} aria-hidden /> {r.text}
								</li>
							);
						})}
					</ul>
				)}
			</div>
			<div className="flex flex-none flex-row items-center justify-between gap-3 sm:flex-col sm:items-end">
				<span className="text-[11.5px] text-fork-muted">
					{c.open_seats} {c.open_seats === 1 ? "seat" : "seats"} free
				</span>
				{c.request === "pending" ? (
					<Button size="sm" variant="secondary" onClick={onWithdraw}>
						Requested · Withdraw
					</Button>
				) : c.request === "declined" ? (
					<span className="text-[11.5px] text-fork-muted">Not this time</span>
				) : (
					<Button size="sm" onClick={onAsk}>
						Ask to join
					</Button>
				)}
			</div>
		</li>
	);
}

/** The header's quiet art: three small circles with their seats, kept to the right and never stretched. */
function RingsArt() {
	const rings = [
		{ cx: 496, cy: 150, r: 70, c: 0, n: 5, free: 1 },
		{ cx: 634, cy: 64, r: 38, c: 1, n: 3, free: 0 },
		{ cx: 634, cy: 220, r: 44, c: 3, n: 4, free: 2 },
	];
	return (
		<svg aria-hidden viewBox="0 0 700 290" preserveAspectRatio="xMaxYMid meet" className="pointer-events-none absolute inset-y-0 right-0 hidden h-full w-[62%] md:block">
			{rings.map((g, i) => {
				const t = tone(g.c);
				const seat = g.r * 0.27;
				return (
					<g key={i}>
						<circle cx={g.cx} cy={g.cy} r={g.r} style={{ fill: t.wash, stroke: t.line }} strokeWidth="1.5" />
						{Array.from({ length: g.n }, (_, k) => {
							const a = -Math.PI / 2 + (k * 2 * Math.PI) / g.n;
							const x = g.cx + g.r * Math.cos(a);
							const y = g.cy + g.r * Math.sin(a);
							const empty = k >= g.n - g.free;
							return empty ? (
								<circle key={k} cx={x} cy={y} r={seat} style={{ fill: "light-dark(#fff, #161616)", stroke: t.line }} strokeWidth="1.5" strokeDasharray="3 3" />
							) : (
								<g key={k}>
									<circle cx={x} cy={y} r={seat} style={{ fill: "light-dark(#fff, #161616)", stroke: t.line }} strokeWidth="1.5" />
									<circle cx={x} cy={y - seat * 0.18} r={seat * 0.34} style={{ fill: t.line }} />
									<path d={`M ${x - seat * 0.55} ${y + seat * 0.62} a ${seat * 0.55} ${seat * 0.45} 0 0 1 ${seat * 1.1} 0`} style={{ fill: t.line }} />
								</g>
							);
						})}
					</g>
				);
			})}
		</svg>
	);
}
