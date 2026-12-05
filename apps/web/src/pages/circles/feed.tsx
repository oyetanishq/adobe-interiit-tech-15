/**
 * A circle's feed (docs/community/study-circles.md, "Circle Feed"): messages and doubts in one live stream, newest at the
 * bottom. A doubt is a card with its own reply thread (opened beside the feed) and can be marked solved. No Buddy here:
 * only people in the circle answer.
 */
import { useCallback, useEffect, useLayoutEffect, useRef, useState, type KeyboardEvent } from "react";
import { ArrowLeft, Check, CircleHelp, Flag, MessageSquare, RotateCcw, SendHorizontal, Trash2 } from "lucide-react";
import { Button, ErrorNote, Loading } from "@/components/fork/ui";
import { toast } from "@/lib/toast";
import { ago, circlesApi, firstName, message, type CircleDetail, type LiveEvent, type Post } from "@/lib/circles";
import { Empty, Face, ReportDialog, type Bus } from "./parts";

type Show = "all" | "open" | "solved";
const AMBER = { wash: "light-dark(#fdf6e7, #201b12)", line: "light-dark(#ecd3a0, #423107)", ink: "light-dark(#8a5a14, #c49051)" };

const fits = (p: Post, show: Show) => show === "all" || (p.doubt && (show === "open" ? !p.solved_at : !!p.solved_at));

function dayLabel(iso: string): string {
	const d = new Date(iso);
	const today = new Date();
	const y = new Date();
	y.setDate(today.getDate() - 1);
	if (d.toDateString() === today.toDateString()) return "Today";
	if (d.toDateString() === y.toDateString()) return "Yesterday";
	return d.toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long" });
}

export default function Feed({ circle, bus, resync, onChange }: { circle: CircleDetail; bus: Bus; resync: number; onChange: () => void }) {
	const [posts, setPosts] = useState<Post[] | null>(null);
	const [more, setMore] = useState(false);
	const [show, setShow] = useState<Show>("all");
	const [openId, setOpenId] = useState<number | null>(null);
	const [error, setError] = useState("");
	const [reporting, setReporting] = useState<Post | null>(null);
	const scroller = useRef<HTMLDivElement>(null);
	const stick = useRef(true); // keep the view at the bottom while the reader is there
	const blocked = useRef(new Set(circle.blocked));
	useEffect(() => {
		blocked.current = new Set(circle.blocked);
	}, [circle.blocked]);

	const load = useCallback(() => {
		circlesApi
			.feed(circle.id, show)
			.then((r) => {
				stick.current = true;
				setPosts(r.posts);
				setMore(r.more);
			})
			.catch((e) => setError(message(e)));
	}, [circle.id, show]);
	useEffect(() => load(), [load, resync, circle.blocked.length]);

	useEffect(
		() =>
			bus.on((e: LiveEvent) => {
				const keep = (p: Post) => !p.author || !blocked.current.has(p.author.id);
				if (e.type === "post") {
					if (!keep(e.post) || !fits(e.post, show)) return;
					const el = scroller.current;
					stick.current = !el || el.scrollHeight - el.scrollTop - el.clientHeight < 120;
					setPosts((ps) => (ps && !ps.some((p) => p.id === e.post.id) ? [...ps, e.post] : ps));
				} else if (e.type === "post_update" || e.type === "reply") {
					setPosts((ps) => ps && ps.flatMap((p) => (p.id === e.post.id ? (fits(e.post, show) ? [e.post] : []) : [p])));
				} else if (e.type === "post_deleted") {
					setPosts((ps) => ps && ps.flatMap((p) => (p.id === e.id ? [] : e.post && p.id === e.post.id ? [e.post] : [p])));
					if (e.id === openId) setOpenId(null);
				}
			}),
		[bus, show, openId],
	);

	useLayoutEffect(() => {
		const el = scroller.current;
		if (el && stick.current) el.scrollTop = el.scrollHeight;
	}, [posts]);

	const older = async () => {
		if (!posts?.length) return;
		const el = scroller.current;
		const from = el ? el.scrollHeight - el.scrollTop : 0;
		const r = await circlesApi.feed(circle.id, show, posts[0].id);
		stick.current = false;
		setPosts((ps) => [...r.posts, ...(ps ?? [])]);
		setMore(r.more);
		requestAnimationFrame(() => el && (el.scrollTop = el.scrollHeight - from));
	};

	const owner = circle.my_role === "owner";
	const openDoubts = posts?.filter((p) => p.doubt && !p.solved_at) ?? [];
	const change = async (p: Post, c: { doubt?: boolean; solved?: boolean }) => {
		try {
			const np = await circlesApi.changePost(circle.id, p.id, c);
			setPosts((ps) => ps && ps.flatMap((x) => (x.id === np.id ? (fits(np, show) ? [np] : []) : [x])));
			onChange();
		} catch (e) {
			toast(message(e));
		}
	};
	const remove = async (p: Post) => {
		if (!window.confirm("Delete this message for everyone?")) return;
		try {
			await circlesApi.deletePost(circle.id, p.id);
			setPosts((ps) => ps && ps.filter((x) => x.id !== p.id));
			if (openId === p.id) setOpenId(null);
			onChange();
		} catch (e) {
			toast(message(e));
		}
	};

	const actions = { me: circle.me, owner, change, remove, report: setReporting };

	return (
		<div className="grid grid-cols-1 gap-5 lg:grid-cols-[minmax(0,1fr)_340px]">
			<section className={`flex h-[min(72vh,720px)] min-h-[440px] flex-col overflow-hidden rounded-[22px] border border-fork-line bg-white ${openId ? "max-lg:hidden" : ""}`} aria-label="Feed">
				<div className="flex items-center justify-between gap-3 border-b border-fork-line px-5 py-3">
					<div className="flex gap-1" role="group" aria-label="Show">
						{(
							[
								["all", "Everything"],
								["open", "Open doubts"],
								["solved", "Solved"],
							] as [Show, string][]
						).map(([k, v]) => (
							<button
								key={k}
								type="button"
								aria-pressed={show === k}
								onClick={() => setShow(k)}
								className={`cursor-pointer rounded-full px-3 py-1.5 text-[11.5px] font-semibold transition-colors ${show === k ? "bg-fork-ink text-white" : "text-fork-muted hover:bg-fork-soft hover:text-fork-ink"}`}
							>
								{v}
							</button>
						))}
					</div>
				</div>
				<div ref={scroller} className="flex-1 overflow-y-auto px-5 py-4">
					{error && <ErrorNote>{error}</ErrorNote>}
					{!posts ? (
						<Loading />
					) : posts.length === 0 ? (
						<div className="grid h-full place-items-center">
							<Empty title={show === "all" ? "No messages yet" : show === "open" ? "No open doubts" : "Nothing solved yet"}>
								{show === "all" ? "Say hello, or ask the first doubt. Everyone in the circle sees it at once." : "Switch to Everything to see the whole feed."}
							</Empty>
						</div>
					) : (
						<>
							{more && (
								<div className="mb-3 text-center">
									<Button size="sm" variant="ghost" onClick={older}>
										Show older messages
									</Button>
								</div>
							)}
							<ol className="flex flex-col">
								{posts.map((p, i) => {
									const prev = posts[i - 1];
									const newDay = !prev || new Date(prev.created_at).toDateString() !== new Date(p.created_at).toDateString();
									const grouped = !newDay && prev && !prev.doubt && !p.doubt && prev.author?.id === p.author?.id && +new Date(p.created_at) - +new Date(prev.created_at) < 5 * 60e3;
									return (
										<li key={p.id}>
											{newDay && (
												<div className="my-3 flex items-center gap-3 text-[10.5px] font-semibold tracking-[0.06em] text-fork-muted uppercase">
													<span className="h-px flex-1 bg-fork-line" />
													{dayLabel(p.created_at)}
													<span className="h-px flex-1 bg-fork-line" />
												</div>
											)}
											{p.doubt ? (
												<DoubtCard p={p} selected={openId === p.id} onOpen={() => setOpenId(p.id)} {...actions} />
											) : (
												<Message p={p} grouped={!!grouped} {...actions} />
											)}
										</li>
									);
								})}
							</ol>
						</>
					)}
				</div>
				<Composer
					canAsk
					onSend={async (body, doubt) => {
						const p = await circlesApi.send(circle.id, body, doubt, null);
						stick.current = true;
						setPosts((ps) => (ps && !ps.some((x) => x.id === p.id) && fits(p, show) ? [...ps, p] : ps));
						if (doubt) onChange();
					}}
				/>
			</section>

			<aside className={openId ? "" : "max-lg:hidden"}>
				{openId ? (
					<Thread key={openId} circle={circle} postId={openId} bus={bus} onClose={() => setOpenId(null)} {...actions} />
				) : (
					<div className="flex flex-col gap-3 rounded-[22px] bg-fork-soft p-5">
						<h2 className="flex items-center gap-2 text-[14px] font-semibold">
							<CircleHelp size={15} style={{ color: AMBER.ink }} /> Open doubts
						</h2>
						{openDoubts.length === 0 ? (
							<p className="text-[12.5px] leading-relaxed text-fork-muted">Nothing waiting for an answer. Stuck on something? Turn on “Ask as a doubt” when you write it.</p>
						) : (
							<ul className="flex flex-col gap-2">
								{openDoubts
									.slice()
									.reverse()
									.map((p) => (
										<li key={p.id}>
											<button type="button" onClick={() => setOpenId(p.id)} className="w-full cursor-pointer rounded-[14px] bg-white px-3.5 py-3 text-left transition-shadow hover:shadow-[0_4px_14px_light-dark(#0000000d,#f8f8f80d)]">
												<p className="line-clamp-2 text-[12.5px] font-medium">{p.body}</p>
												<p className="mt-1.5 text-[11px] text-fork-muted">
													{firstName(p.author?.name)} · {p.replies === 0 ? "no replies yet" : `${p.replies} ${p.replies === 1 ? "reply" : "replies"}`}
												</p>
											</button>
										</li>
									))}
							</ul>
						)}
						<p className="mt-2 border-t border-fork-line pt-3 text-[11.5px] leading-relaxed text-fork-muted">
							Any message can become a doubt. It gets its own thread, and the person who asked marks it solved.
						</p>
					</div>
				)}
			</aside>
			<ReportDialog
				open={!!reporting}
				onClose={() => setReporting(null)}
				about="this message"
				onSend={(note) => circlesApi.report(circle.id, { post_id: reporting!.id, note })}
			/>
		</div>
	);
}

type Actions = {
	me: number;
	owner: boolean;
	change: (p: Post, c: { doubt?: boolean; solved?: boolean }) => void;
	remove: (p: Post) => void;
	report: (p: Post) => void;
};

function Tools({ p, me, owner, change, remove, report, reply = false }: Actions & { p: Post; reply?: boolean }) {
	const mine = p.author?.id === me;
	const btn = "grid size-7 cursor-pointer place-items-center rounded-full text-fork-muted hover:bg-fork-hover hover:text-fork-ink";
	return (
		<span className="flex gap-0.5 opacity-0 transition-opacity group-hover:opacity-100 focus-within:opacity-100">
			{mine && !reply && !p.doubt && (
				<button type="button" className={btn} title="Turn into a doubt" aria-label="Turn into a doubt" onClick={() => change(p, { doubt: true })}>
					<CircleHelp size={14} />
				</button>
			)}
			{!mine && (
				<button type="button" className={btn} title="Report" aria-label="Report" onClick={() => report(p)}>
					<Flag size={13} />
				</button>
			)}
			{(mine || owner) && (
				<button type="button" className={btn} title="Delete" aria-label="Delete" onClick={() => remove(p)}>
					<Trash2 size={13} />
				</button>
			)}
		</span>
	);
}

function Message({ p, grouped, ...a }: Actions & { p: Post; grouped: boolean }) {
	return (
		<div className={`group relative flex gap-3 rounded-[12px] px-2 hover:bg-fork-soft/70 ${grouped ? "py-0.5" : "mt-2 py-1.5"}`}>
			<span className="w-8 flex-none">{!grouped && p.author && <Face person={p.author} size={32} />}</span>
			<div className="min-w-0 flex-1">
				{!grouped && (
					<p className="text-[12.5px]">
						<b className="font-semibold">{p.author?.id === a.me ? "You" : (p.author?.name ?? "Former member")}</b>{" "}
						<time className="text-[11px] text-fork-muted" dateTime={p.created_at} title={new Date(p.created_at).toLocaleString()}>
							{new Date(p.created_at).toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" })}
						</time>
					</p>
				)}
				<p className="text-[13.5px] leading-[1.6] break-words whitespace-pre-wrap">{p.body}</p>
			</div>
			<span className="absolute top-1 right-1">
				<Tools p={p} {...a} />
			</span>
		</div>
	);
}

function DoubtCard({ p, selected, onOpen, ...a }: Actions & { p: Post; selected: boolean; onOpen: () => void }) {
	const solved = !!p.solved_at;
	return (
		<article
			className={`group relative mt-3 mb-1 rounded-[16px] border px-4 py-3.5 transition-shadow ${selected ? "shadow-[0_0_0_2px_light-dark(#8a5a14,#000000)]" : ""}`}
			style={{ background: solved ? "light-dark(#f6faf7, #191b19)" : AMBER.wash, borderColor: solved ? "light-dark(#cfe3d6, #25322a)" : AMBER.line }}
		>
			<div className="flex items-start gap-3">
				{p.author && <Face person={p.author} size={32} />}
				<div className="min-w-0 flex-1">
					<p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[12px]">
						<b className="font-semibold">{p.author?.id === a.me ? "You" : (p.author?.name ?? "Former member")}</b>
						<span className="text-fork-muted">asked · {ago(p.created_at)}</span>
						{solved ? (
							<span className="inline-flex items-center gap-1 rounded-full bg-[color:light-dark(#eaf4ee,#1b211e)] px-2 py-0.5 text-[10.5px] font-semibold text-[color:light-dark(#2f6b4b,#76b390)]">
								<Check size={11} /> Solved
							</span>
						) : (
							<span className="rounded-full px-2 py-0.5 text-[10.5px] font-semibold" style={{ background: "light-dark(#f6e7c8, #2e250f)", color: AMBER.ink }}>
								Doubt
							</span>
						)}
					</p>
					<p className="mt-1.5 text-[14px] leading-[1.6] font-medium break-words whitespace-pre-wrap">{p.body}</p>
					<button type="button" onClick={onOpen} className="mt-2.5 inline-flex cursor-pointer items-center gap-1.5 text-[12px] font-semibold hover:underline" style={{ color: solved ? "light-dark(#2f6b4b, #76b390)" : AMBER.ink }}>
						<MessageSquare size={13} />
						{p.replies === 0 ? "Answer this" : `${p.replies} ${p.replies === 1 ? "reply" : "replies"}`}
						{p.last_reply_at && <span className="font-normal text-fork-muted">· last {ago(p.last_reply_at)}</span>}
					</button>
				</div>
			</div>
			<span className="absolute top-2 right-2">
				<Tools p={p} {...a} />
			</span>
		</article>
	);
}

function Thread({ circle, postId, bus, onClose, ...a }: Actions & { circle: CircleDetail; postId: number; bus: Bus; onClose: () => void }) {
	const [data, setData] = useState<{ post: Post; replies: Post[] } | null>(null);
	const [error, setError] = useState("");
	const end = useRef<HTMLDivElement>(null);

	useEffect(() => {
		circlesApi
			.thread(circle.id, postId)
			.then(setData)
			.catch((e) => setError(message(e)));
	}, [circle.id, postId]);
	useEffect(
		() =>
			bus.on((e) => {
				if (e.type === "reply" && e.post.id === postId && !circle.blocked.includes(e.reply.author?.id ?? -1))
					setData((d) => d && { post: e.post, replies: d.replies.some((r) => r.id === e.reply.id) ? d.replies : [...d.replies, e.reply] });
				if (e.type === "post_update" && e.post.id === postId) setData((d) => d && { ...d, post: e.post });
				if (e.type === "post_deleted" && e.parent_id === postId) setData((d) => d && { post: e.post ?? d.post, replies: d.replies.filter((r) => r.id !== e.id) });
			}),
		[bus, postId, circle.blocked],
	);
	useEffect(() => {
		// a block body: newer browsers return a Promise from scrollIntoView, and an effect may only return a cleanup
		end.current?.scrollIntoView({ block: "nearest" });
	}, [data?.replies.length]);

	const p = data?.post;
	const canSolve = p && (p.author?.id === a.me || a.owner);
	return (
		<section className="flex h-[min(72vh,720px)] min-h-[440px] flex-col overflow-hidden rounded-[22px] border bg-white" style={{ borderColor: AMBER.line }} aria-label="Doubt thread">
			<div className="flex items-center justify-between gap-2 border-b px-4 py-3" style={{ borderColor: AMBER.line, background: AMBER.wash }}>
				<button type="button" onClick={onClose} className="inline-flex cursor-pointer items-center gap-1.5 text-[12px] font-semibold text-fork-muted hover:text-fork-ink">
					<ArrowLeft size={13} /> Back to feed
				</button>
				{p && canSolve && (
					<Button size="sm" variant={p.solved_at ? "ghost" : "primary"} onClick={() => a.change(p, { solved: !p.solved_at })}>
						{p.solved_at ? (
							<>
								<RotateCcw size={12} /> Reopen
							</>
						) : (
							<>
								<Check size={13} /> Mark solved
							</>
						)}
					</Button>
				)}
			</div>
			<div className="flex-1 overflow-y-auto px-4 py-4">
				{error && <ErrorNote>{error}</ErrorNote>}
				{!data || !p ? (
					!error && <Loading />
				) : (
					<>
						<div className="flex items-start gap-3">
							{p.author && <Face person={p.author} size={30} />}
							<div className="min-w-0">
								<p className="text-[12px] text-fork-muted">
									<b className="text-fork-ink">{p.author?.name ?? "Former member"}</b> · {ago(p.created_at)}
								</p>
								<p className="mt-1 text-[14px] leading-[1.6] font-medium break-words whitespace-pre-wrap">{p.body}</p>
								{p.solved_at && (
									<p className="mt-2 inline-flex items-center gap-1 text-[11.5px] font-semibold text-[color:light-dark(#2f6b4b,#76b390)]">
										<Check size={12} /> Solved{p.solved_by ? ` · marked by ${firstName(p.solved_by)}` : ""}
									</p>
								)}
							</div>
						</div>
						<div className="my-4 flex items-center gap-3 text-[10.5px] font-semibold tracking-[0.06em] text-fork-muted uppercase">
							{data.replies.length} {data.replies.length === 1 ? "reply" : "replies"}
							<span className="h-px flex-1 bg-fork-line" />
						</div>
						<ol className="flex flex-col gap-1">
							{data.replies.map((r) => (
								<li key={r.id}>
									<Message
										p={r}
										grouped={false}
										{...a}
										remove={async (x) => {
											if (!window.confirm("Delete this reply?")) return;
											try {
												await circlesApi.deletePost(circle.id, x.id);
												setData((d) => d && { post: { ...d.post, replies: d.post.replies - 1 }, replies: d.replies.filter((y) => y.id !== x.id) });
											} catch (e) {
												toast(message(e));
											}
										}}
									/>
								</li>
							))}
						</ol>
						<div ref={end} />
					</>
				)}
			</div>
			<Composer
				placeholder="Write an answer…"
				onSend={async (body) => {
					const r = await circlesApi.reply(circle.id, postId, body);
					setData((d) => d && { post: { ...d.post, replies: d.post.replies + 1, last_reply_at: r.created_at }, replies: d.replies.some((x) => x.id === r.id) ? d.replies : [...d.replies, r] });
				}}
			/>
		</section>
	);
}

/** The writing box. Enter sends, Shift+Enter makes a new line. With `canAsk`, it can be sent as a doubt. */
function Composer({ onSend, canAsk = false, placeholder = "Write to the circle…" }: { onSend: (body: string, doubt: boolean) => Promise<void>; canAsk?: boolean; placeholder?: string }) {
	const [body, setBody] = useState("");
	const [doubt, setDoubt] = useState(false);
	const [busy, setBusy] = useState(false);
	const box = useRef<HTMLTextAreaElement>(null);

	useLayoutEffect(() => {
		const el = box.current;
		if (!el) return;
		el.style.height = "auto";
		el.style.height = `${Math.min(160, el.scrollHeight)}px`;
	}, [body]);

	const send = async () => {
		const text = body.trim();
		if (!text || busy) return;
		setBusy(true);
		try {
			await onSend(text, doubt);
			setBody("");
			setDoubt(false);
		} catch (e) {
			toast(message(e));
		} finally {
			setBusy(false);
			box.current?.focus();
		}
	};
	const onKey = (e: KeyboardEvent<HTMLTextAreaElement>) => {
		if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
			e.preventDefault();
			void send();
		}
	};

	return (
		<div className="border-t border-fork-line px-4 py-3" style={doubt ? { background: AMBER.wash } : undefined}>
			{canAsk && (
				<div className="mb-2 flex flex-wrap items-center gap-2">
					<label className="inline-flex cursor-pointer items-center gap-2 text-[12px] font-semibold select-none" style={{ color: doubt ? AMBER.ink : undefined }}>
						<span className={`relative inline-block h-[18px] w-8 rounded-full transition-colors ${doubt ? "bg-[color:light-dark(#c98a1e,#8c5e0e)]" : "bg-[color:light-dark(#d5d6db,#333337)]"}`}>
							<input type="checkbox" className="peer sr-only" checked={doubt} onChange={(e) => setDoubt(e.target.checked)} />
							<span className={`absolute top-[2px] size-[14px] rounded-full bg-white shadow transition-[left] ${doubt ? "left-[16px]" : "left-[2px]"}`} />
						</span>
						Ask as a doubt
					</label>
				</div>
			)}
			<div className="flex items-end gap-2">
				<textarea
					ref={box}
					rows={1}
					value={body}
					maxLength={4000}
					onChange={(e) => setBody(e.target.value)}
					onKeyDown={onKey}
					placeholder={doubt ? "What are you stuck on? Say what you tried." : placeholder}
					aria-label="Message"
					className="max-h-40 flex-1 resize-none rounded-[14px] border border-fork-line bg-white px-3.5 py-2.5 text-[13.5px] leading-[1.5] placeholder:text-fork-muted/70 focus:border-fork-deep focus:outline-none"
				/>
				<Button aria-label="Send" disabled={!body.trim() || busy} onClick={send} className="!size-[42px] !p-0">
					<SendHorizontal size={16} />
				</Button>
			</div>
		</div>
	);
}
