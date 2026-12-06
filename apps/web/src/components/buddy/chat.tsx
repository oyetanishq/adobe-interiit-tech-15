/**
 * My Buddy's conversation, shared by the page (pages/buddy) and the drawer (./drawer): the template's
 * buddy-room markup (template/fork-react/my-buddy.js body()), on our live chat. Styled by styles/buddy.css.
 */
import { useEffect, useLayoutEffect, useRef, useState, type FormEvent } from "react";
import { ThinkingOrb } from "thinking-orbs";
import { LoaderCircle, Mic, Square } from "lucide-react";
import RewardedBuddy from "@/components/fork/rewarded-buddy";
import { Markdown } from "@/components/markdown";
import { ResourceList } from "@/components/resource-list";
import type { ResourceCard } from "@/lib/resources";
import { ANIMALS, buddySrc, COMPANIONS, type Pose } from "@/lib/buddy";
import { CHAT_TITLE_MAX, learnApi, type Change, type ChatPage, type ChatSession, type Helpline, type Proposal, type RejectReason } from "@/lib/learn";
import type { BuddyChat, Item, ReplyStatus } from "./use-chat";
import { DECIDED } from "./mood";
import { knowsApi } from "@/lib/knows";
import type { Fit } from "@/lib/tracks";
import { useDictation } from "./dictation";
import { useMyBuddy } from "@/lib/use-my-buddy";
import { resolveTheme, useTheme } from "@/lib/theme";

/**
 * The buddy's picture. `live` gives it a slow breath and a soft fade each time its pose changes (./mood, styles/buddy.css);
 * `onPoke` makes it clickable, for a short reaction.
 */
export function Mascot({ pose = "idle", className = "", animal, live = false, onPoke, dressed = false }: { pose?: Pose; className?: string; animal?: (typeof ANIMALS)[number]; live?: boolean; onPoke?: () => void; dressed?: boolean }) {
	const mine = useMyBuddy();
	const src = buddySrc(pose, animal ?? mine);
	const poke = onPoke
		? {
				role: "button",
				tabIndex: 0,
				title: "Say hi",
				"aria-label": "Say hi to your buddy",
				onClick: onPoke,
				onKeyDown: (e: React.KeyboardEvent) => {
					if (e.key !== "Enter" && e.key !== " ") return;
					e.preventDefault();
					onPoke();
				},
			}
		: {};
	// `dressed`: the student's own buddy wearing its Streak Rewards (components/fork/rewarded-buddy.tsx)
	if (dressed && !animal) return <RewardedBuddy key={live ? src : undefined} pose={pose} animal={mine} className={`${live ? "buddy-live" : ""}${onPoke ? " buddy-poke" : ""} ${className}`} imgProps={poke} />;
	// A new pose is a new picture: keyed by it, so it fades in rather than swapping in a blink
	return <img key={live ? src : undefined} src={src} className={`fork-mascot${live ? " buddy-live" : ""}${onPoke ? " buddy-poke" : ""} ${className}`} alt="" width={144} height={144} decoding="async" {...poke} />;
}

/** A change the buddy prepared (a proposal), as the template's decision card: apply it or keep the current plan.
 * `applyOnly` shows just a full-width "Apply change" (for a popup where closing it keeps the plan). */
const REASONS: [RejectReason, string][] = [
	["too_much_work", "Too much work"],
	["not_interested", "Not interested"],
	["already_know", "I already know it"],
	["wrong_time", "Wrong time"],
	["other", "Something else"],
];
const SIZE = { minor: "Small", moderate: "Medium", major: "Large" } as const;

/** A change that doesn't fit: the card's own alternatives as choices, each making one new card (B15) */
function fixes(p: Proposal, day: (d: string | null) => string): { fit: Fit; title: string; detail: string }[] {
	const fit = p.alternatives?.fit_options;
	const trim = p.alternatives?.compress;
	const time = (m: number) => (m < 60 ? `${m} min` : `${Math.floor(m / 60)} h${m % 60 ? ` ${m % 60} min` : ""}`);
	const out: { fit: Fit; title: string; detail: string }[] = [];
	if (fit?.more_minutes_per_day) out.push({ fit: { kind: "more_minutes", minutes: fit.more_minutes_per_day }, title: `Add ${time(fit.more_minutes_per_day)} a day`, detail: "Keeps your date and all the work." });
	if (fit?.later_date) out.push({ fit: { kind: "later_date", date: fit.later_date }, title: `Move your date to ${day(fit.later_date)}`, detail: "The earliest date where everything fits." });
	if (trim?.status === "fits") out.push({ fit: { kind: "compress" }, title: "Keep the date, trim optional work", detail: `Every must-have stays. ${trim.dropped} optional modules dropped and ${trim.shortened} shortened.` });
	return out;
}

export function Decision({ proposal, applyOnly = false, onDecided }: { proposal: Proposal; applyOnly?: boolean; onDecided?: (accepted: boolean) => void }) {
	const [p, setP] = useState(proposal);
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);
	// "Keep current plan" asks why first (optional); an elective can also be ruled out for good (strategy B2)
	const [asking, setAsking] = useState(false);
	const [reason, setReason] = useState<RejectReason | null>(null);
	const [ruleOut, setRuleOut] = useState(false);
	// the card that follows this one: the short check after "I already know it" (B14), or this change with a fix (B15)
	const [next, setNext] = useState<Proposal | null>(null);
	const elective = p.tool === "choose_elective";
	const decide = async (accept: boolean) => {
		setBusy(true);
		setError(null);
		try {
			const res = await learnApi.decide(p.id, accept, accept ? undefined : { reason: reason ?? undefined, rule_out: elective && ruleOut });
			setP({ ...p, status: res.status as Proposal["status"], reject_reason: res.reason ?? p.reject_reason, lock_id: res.lock?.id ?? p.lock_id, check_offer: res.check_offer ?? p.check_offer });
			setAsking(false);
			onDecided?.(accept);
			window.dispatchEvent(new CustomEvent(DECIDED, { detail: { accepted: accept } }));
			if (accept) window.dispatchEvent(new Event("plan-changed"));
		} catch (e) {
			setError(e instanceof Error ? e.message : "Couldn’t save your decision");
			if (e instanceof Error && /changed since|no longer passes/.test(e.message)) setP({ ...p, status: "stale" });
		} finally {
			setBusy(false);
		}
	};
	const follow = async (make: () => Promise<Proposal>) => {
		setBusy(true);
		setError(null);
		try {
			setNext(await make());
		} catch (e) {
			setError(e instanceof Error ? e.message : "Couldn’t prepare that");
		} finally {
			setBusy(false);
		}
	};
	const release = async () => {
		if (p.lock_id === undefined) return;
		setBusy(true);
		setError(null);
		try {
			await learnApi.releaseLock(p.lock_id);
			setP({ ...p, lock_id: undefined });
		} catch (e) {
			setError(e instanceof Error ? e.message : "Couldn’t undo that");
		} finally {
			setBusy(false);
		}
	};
	const outcome = { pending: "Preview", accepted: "Applied", rejected: "Kept current plan", stale: "Out of date", impossible: "Not possible" }[p.status];
	const day = (d: string | null) => (d ? new Date(`${d}T12:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : "—");
	const rows: [string, string][] = [
		["Finish", p.before.finish_date === p.after.finish_date ? day(p.after.finish_date) : `${day(p.before.finish_date)} → ${day(p.after.finish_date)}`],
		["Goal work", p.before.goal_hours === p.after.goal_hours ? `${p.after.goal_hours} h` : `${p.before.goal_hours} h → ${p.after.goal_hours} h`],
		["Fits your target date", p.after.status === "fits" ? `Yes, ${p.after.slack_hours} h to spare` : `No, ${p.after.shortfall_hours} h short`],
	];
	if (p.disruption) rows.push(["Next two weeks", `${SIZE[p.disruption.band]} change`]);
	const given = REASONS.find(([r]) => r === p.reject_reason)?.[1];
	return (
		<section className="buddy-decision">
			<div className="buddy-decision-title">
				<h3>{p.label}</h3>
				<span>{outcome}</span>
			</div>
			{p.note && <p>{p.note}</p>}
			<dl className="buddy-facts">
				{rows.map(([k, v]) => (
					<div key={k}>
						<dt>{k}</dt>
						<dd>{v}</dd>
					</div>
				))}
			</dl>
			<WhatChanges changes={p.changes ?? []} moved={p.moved ?? 0} />
			{p.status === "pending" && !asking && (
				<div className={`buddy-response-actions${applyOnly ? " is-apply-only" : ""}`}>
					<button type="button" className="btn sm" disabled={busy} onClick={() => void decide(true)}>
						Apply change
					</button>
					{!applyOnly && (
						<button type="button" className="buddy-link" disabled={busy} onClick={() => setAsking(true)}>
							Keep current plan
						</button>
					)}
				</div>
			)}
			{p.status === "pending" && asking && (
				<div className="buddy-reasons">
					<p>Why not? It helps your buddy suggest better next time. You can skip this.</p>
					<div role="group" aria-label="Reason">
						{REASONS.map(([r, label]) => (
							<button key={r} type="button" aria-pressed={reason === r} className={reason === r ? "is-on" : undefined} onClick={() => setReason(reason === r ? null : r)}>
								{label}
							</button>
						))}
					</div>
					{elective && (
						<label className="buddy-rule-out">
							<input type="checkbox" checked={ruleOut} onChange={(e) => setRuleOut(e.target.checked)} />
							Don’t suggest this course again
						</label>
					)}
					<div className="buddy-response-actions">
						<button type="button" className="btn sm" disabled={busy} onClick={() => void decide(false)}>
							Keep current plan
						</button>
						<button type="button" className="buddy-link" disabled={busy} onClick={() => setAsking(false)}>
							Back
						</button>
					</div>
				</div>
			)}
			{p.status === "rejected" && (given || p.lock_id !== undefined) && (
				<p className="buddy-reasons-done">
					{given && `You said: ${given.toLowerCase()}.`}
					{p.lock_id !== undefined && (
						<>
							{" "}
							This course won’t be suggested again.{" "}
							<button type="button" className="buddy-link" disabled={busy} onClick={() => void release()}>
								Undo
							</button>
						</>
					)}
				</p>
			)}
			{p.status === "rejected" && p.check_offer && !next && (
				<p className="buddy-reasons-done">
					Show it in a 3-question check on {p.check_offer.name}, and the answers decide what you can skip.{" "}
					<button type="button" className="buddy-link" disabled={busy} onClick={() => void follow(() => knowsApi.propose({ tool: "claim_known", args: { topic_id: p.check_offer!.topic_id } }))}>
						Prepare the check
					</button>
				</p>
			)}
			{p.status === "impossible" && (p.alternatives?.fixes?.length ?? 0) > 0 && (
				<ul className="buddy-fixes">
					{p.alternatives!.fixes!.map((f) => (
						<li key={f}>{f}</li>
					))}
				</ul>
			)}
			{p.status === "impossible" && !next && fixes(p, day).length > 0 && (
				<div className="buddy-reasons">
					<p>To make room, pick one. You’ll see the whole change before anything is saved.</p>
					<div role="group" aria-label="How to make it fit">
						{fixes(p, day).map((f) => (
							<button key={f.fit.kind} type="button" disabled={busy} title={f.detail} onClick={() => void follow(() => learnApi.withFit(p.id, f.fit))}>
								{f.title}
							</button>
						))}
					</div>
				</div>
			)}
			{next && <Decision proposal={next} />}
			{p.status === "stale" && <p>Your roadmap changed since this preview. Ask again for an up-to-date one.</p>}
			{error && <p role="alert">{error}</p>}
		</section>
	);
}

const GROUPS: [string, string[]][] = [
	["Studied first", ["focused"]],
	["Added", ["added", "restored"]],
	["Removed", ["removed", "skipped", "dropped"]],
	["Shortened", ["shortened"]],
	["Retimed", ["retimed"]],
];

/** Why the plan changes: the engine's own line for each module it adds, removes or shortens, so the card says
 * how the plan changed and why, not only the new finish date (strategy B4). Modules that only move dates are counted. */
function WhatChanges({ changes, moved }: { changes: Change[]; moved: number }) {
	const groups = GROUPS.map(([label, kinds]) => [label, changes.filter((c) => kinds.includes(c.change))] as const).filter(([, items]) => items.length > 0);
	if (groups.length === 0 && moved === 0) return null;
	const total = changes.length;
	return (
		<details className="buddy-changes" open={total > 0 && total <= 3}>
			<summary>
				What changes and why
				{total > 0 && <span> · {total} {total === 1 ? "module" : "modules"}</span>}
			</summary>
			{groups.map(([label, items]) => (
				<div key={label} className="buddy-changes-group">
					<h4>{label}</h4>
					<ul>
						{items.map((c) => (
							<li key={c.module_id}>
								<b>{c.title}</b>
								<span>{c.reason}</span>
							</li>
						))}
					</ul>
				</div>
			))}
			{moved > 0 && (
				<p className="buddy-changes-moved">
					{moved} other {moved === 1 ? "module moves" : "modules move"} to new dates.
				</p>
			)}
		</details>
	);
}

/** The buddy's one clarifying question: tapping an option sends it as the answer. Only on the latest reply,
 * and never while a reply is on its way. */
function ClarifyChips({ item, chat }: { item: Item; chat: BuddyChat }) {
	if (!item.clarify?.options.length) return null;
	return (
		<div className="buddy-reasons buddy-clarify">
			<div role="group" aria-label={item.clarify.question}>
				{item.clarify.options.map((o) => (
					<button key={o.intent} type="button" disabled={chat.busy || !chat.enabled} onClick={() => void chat.send(o.label)}>
						{o.label}
					</button>
				))}
			</div>
		</div>
	);
}

function Message({ item, chat, last = false }: { item: Item; chat?: BuddyChat; last?: boolean }) {
	const buddy = COMPANIONS[useMyBuddy()].name;
	if (item.role === "user")
		return (
			<article className="buddy-msg buddy-msg-you">
				<span className="buddy-sr-only">You</span>
				<p>{item.content}</p>
			</article>
		);
	const cards = item.cards ?? [];
	const rich = item.proposals.length > 0 || cards.length > 0 || !!item.support;
	if (!item.content.trim() && !rich) return null;
	return (
		<article className={`buddy-msg buddy-msg-guide${rich ? " buddy-msg-rich" : ""}`}>
			<div className="buddy-msg-byline">
				<Mascot />
				<span>{buddy}</span>
			</div>
			<div className="buddy-msg-content">
				{item.content.trim() && <div className="buddy-reply"><Markdown className="md">{item.content}</Markdown></div>}
				{item.support && <SupportCard line={item.support} />}
				{cards.map((c, i) => (
					<ResourcesCard key={`${c.title}-${i}`} card={c} />
				))}
				{item.proposals.map((p) => (
					<Decision key={p.id} proposal={p} />
				))}
				{last && chat && <ClarifyChips item={item} chat={chat} />}
			</div>
		</article>
	);
}

/** Someone to talk to, shown with the reply when a message suggests a crisis (api/feelings.py): always, whatever the reply says */
function SupportCard({ line }: { line: Helpline }) {
	return (
		<section className="buddy-support" aria-label="Someone to talk to">
			<h3>You don’t have to go through this alone</h3>
			<p>Please talk to someone now: a person you trust, or {line.name}, free and confidential.</p>
			<p className="buddy-support-call">
				<a href={`tel:${line.phone}`}>Call {line.phone}</a>
				<a href={`tel:${line.alt.replace(/-/g, "")}`}>or {line.alt}</a>
			</p>
			<small>{line.note}. If you are in danger right now, call 112.</small>
		</section>
	);
}

/** "Where to learn it" the buddy found (tools.find_resources): every resource, format tabs, the student's own first */
function ResourcesCard({ card }: { card: ResourceCard }) {
	return (
		<section className="buddy-resources" aria-label={`Where to learn ${card.title}`}>
			<header>
				<span>Where to learn it · {card.subtitle}</span>
				<h3>{card.title}</h3>
			</header>
			<ResourceList resources={card.resources} limit={4} />
		</section>
	);
}

/**
 * The tools menu beside the message box: one-tap ways into what the buddy can do. Some send a message at once;
 * the ones that need a name ("where can I learn…") put the start of it in the box for the student to finish.
 */
const TOOLS: { label: string; hint: string; send?: string; fill?: string }[] = [
	{ label: "Where to learn my next task", hint: "Books, courses and videos, your formats first", send: "Where can I learn the module I'm on now?" },
	{ label: "Find resources for…", hint: "Any topic or module", fill: "Where can I learn " },
	{ label: "Add a track", hint: "Backend, security, DSA…", send: "Which tracks can I add to my roadmap, and how many hours does each add?" },
	{ label: "Remove a track", hint: "Take a part out of your roadmap", send: "I want to take a track out of my roadmap. Which tracks do I have now?" },
	{ label: "Change my weekly hours", hint: "More or less time each day", fill: "Change my weekly hours to " },
	{ label: "Reschedule missed work", hint: "Move unfinished tasks forward", send: "Help me reschedule the work I missed." },
];

function ToolsMenu({ disabled, onSend, onFill }: { disabled: boolean; onSend(text: string): void; onFill(text: string): void }) {
	const [open, setOpen] = useState(false);
	const box = useRef<HTMLDivElement>(null);
	useEffect(() => {
		if (!open) return;
		const away = (e: PointerEvent) => !box.current?.contains(e.target as Node) && setOpen(false);
		const esc = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
		document.addEventListener("pointerdown", away);
		document.addEventListener("keydown", esc);
		return () => {
			document.removeEventListener("pointerdown", away);
			document.removeEventListener("keydown", esc);
		};
	}, [open]);
	return (
		<div className="buddy-tools" ref={box}>
			<button type="button" className="buddy-tools-toggle" aria-label="Tools" title="Tools" aria-haspopup="menu" aria-expanded={open} disabled={disabled} onClick={() => setOpen(!open)}>
				<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden>
					<path d="M12 5v14M5 12h14" />
				</svg>
			</button>
			{open && (
				<div className="buddy-tools-menu" role="menu" aria-label="Tools">
					{TOOLS.map((t) => (
						<button
							key={t.label}
							type="button"
							role="menuitem"
							onClick={() => {
								setOpen(false);
								if (t.send) onSend(t.send);
								else if (t.fill) onFill(t.fill);
							}}
						>
							<strong>{t.label}</strong>
							<span>{t.hint}</span>
						</button>
					))}
				</div>
			)}
		</div>
	);
}

const REPLY_LABEL: Record<ReplyStatus["phase"], string> = {
	working: "is thinking…",
	searching: "is working…",
	weaving: "is working…",
	composing: "is writing…",
};

/** The thinking orb and a line saying what the buddy is doing, shown from Send until the reply arrives */
function ReplyIndicator({ status }: { status: ReplyStatus | null }) {
	const buddy = COMPANIONS[useMyBuddy()].name;
	const dark = resolveTheme(useTheme()) === "dark";
	return (
		<div role="status" aria-atomic="true">
			{status && (
				<div className="buddy-working">
					<ThinkingOrb className="buddy-working-orb" state={status.phase} size={20} color={dark ? "#90aeeb" : "#365ca3"} theme="auto" aria-hidden="true" />
					<div className="buddy-working-copy">
						<strong>{buddy} {REPLY_LABEL[status.phase]}</strong>
						{"detail" in status && <span>{` ${status.detail}`}</span>}
					</div>
				</div>
			)}
		</div>
	);
}

/** The tallest the message box grows (px) before it scrolls: about six lines */
const COMPOSE_MAX = 148;

/** The conversation: the template's buddy-room (log with intro and starter questions, compose). The starter
 * questions show only before the first message: there's no "Suggested questions" under a conversation. */
export function Room({ chat, page, prompts, pose, inDrawer = false, name, onPoke }: { chat: BuddyChat; page?: ChatPage; prompts: string[]; pose: Pose; inDrawer?: boolean; name: string; onPoke?: () => void }) {
	const [draft, setDraft] = useState("");
	// the message box grows with what is written, a line at a time, up to COMPOSE_MAX; past that it scrolls
	const box = useRef<HTMLTextAreaElement>(null);
	useLayoutEffect(() => {
		const el = box.current;
		if (!el) return;
		el.style.height = "auto";
		el.style.height = `${Math.min(el.scrollHeight, COMPOSE_MAX)}px`;
		el.style.overflowY = el.scrollHeight > COMPOSE_MAX ? "auto" : "hidden";
	}, [draft]);
	// speaking instead of typing (./dictation): the words go after whatever was already in the box
	const before = useRef("");
	const dictation = useDictation((spoken) => setDraft([before.current, spoken].filter((p) => p.trim()).join(" ")));
	const toggleMic = () => {
		if (dictation.on) {
			dictation.stop();
			chat.setTyping(draft.trim() !== "");
			return;
		}
		before.current = draft.trim();
		dictation.start();
		chat.setTyping(true); // the buddy listens
		box.current?.focus();
	};
	const log = useRef<HTMLDivElement>(null);
	useEffect(() => {
		log.current?.scrollTo({ top: log.current.scrollHeight });
	}, [chat.items, chat.status]);
	const submit = (e: FormEvent) => {
		e.preventDefault();
		const text = draft.trim();
		if (!text) return;
		if (dictation.on) dictation.stop(true);
		setDraft("");
		chat.setTyping(false);
		void chat.send(text);
	};
	const subject = page?.label && inDrawer ? page.label : "";
	const promptList = (
		<div className="buddy-prompts">
			{prompts.map((label) => (
				<button key={label} type="button" className="buddy-prompt" disabled={chat.busy || !chat.enabled} onClick={() => void chat.send(label)}>
					<span>{label}</span>
					<span aria-hidden>↗</span>
				</button>
			))}
		</div>
	);
	return (
		<section className="buddy-room" aria-label="Guidance conversation">
			<div className="buddy-log" id="chat-scroll" ref={log} tabIndex={0} aria-label="Conversation messages">
				{chat.items.length === 0 && chat.loaded && (
					<div className="buddy-intro">
						{inDrawer && <Mascot pose={pose} live onPoke={onPoke} className="buddy-drawer-character" />}
						<h2>{subject ? "Let’s look at this together." : `What’s on your mind, ${name}?`}</h2>
						<p>{subject ? `About ${subject}${page?.activity ? ` · ${page.activity}` : ""}` : "Pick up your learning, plan your week or explore what’s next."}</p>
						{promptList}
					</div>
				)}
				{chat.items.map((item, i) => (
					<Message key={item.key} item={item} chat={chat} last={i === chat.items.length - 1} />
				))}
				<ReplyIndicator status={chat.error ? null : chat.status} />
				{chat.error && (
					<p className="buddy-room-subject" role="alert">
						{chat.error}
					</p>
				)}
			</div>
			{!chat.enabled && <p className="buddy-room-subject">Your buddy is off: the assistant isn’t configured on this server.</p>}
			{dictation.problem && (
				<p className="buddy-mic-problem" role="alert">
					{dictation.problem}
				</p>
			)}
			{dictation.state === "listening" && (
				<p className="buddy-sr-only" role="status">
					Listening. Speak, then press stop.
				</p>
			)}
			<form className="buddy-compose" id="chat-form" onSubmit={submit}>
				<ToolsMenu
					disabled={chat.busy || !chat.enabled}
					onSend={(text) => void chat.send(text)}
					onFill={(text) => {
						setDraft(text);
						requestAnimationFrame(() => {
							box.current?.focus();
							box.current?.setSelectionRange(text.length, text.length);
						});
					}}
				/>
				<label className="buddy-sr-only" htmlFor={inDrawer ? "chat-input-drawer" : "chat-input"}>
					Message your buddy
				</label>
				<textarea
					ref={box}
					id={inDrawer ? "chat-input-drawer" : "chat-input"}
					name="prompt"
					rows={1}
					required
					maxLength={4000}
					autoComplete="off"
					placeholder={inDrawer && subject ? "Ask about this page…" : "Ask a question…"}
					value={draft}
					disabled={!chat.enabled}
					onChange={(e) => {
						if (dictation.on) dictation.stop(); // typing takes over from speaking
						setDraft(e.target.value);
						chat.setTyping(e.target.value.trim() !== "");
					}}
					onKeyDown={(e) => {
						// Enter sends, Shift+Enter starts a new line; never while an IME is still composing a word
						if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
							e.preventDefault();
							e.currentTarget.form?.requestSubmit();
						}
					}}
					onFocus={(e) => chat.setTyping(dictation.on || e.target.value.trim() !== "")}
					onBlur={() => chat.setTyping(dictation.on)}
				/>
				{dictation.supported && (
					<button
						type="button"
						className={`buddy-mic is-${dictation.state}`}
						aria-pressed={dictation.on}
						aria-label={dictation.on ? "Stop speaking" : "Speak your message"}
						title={dictation.state === "loading" ? `Getting speech input ready… ${Math.round(dictation.progress * 100)}%` : dictation.on ? "Stop" : "Speak your message (English)"}
						disabled={!chat.enabled}
						onClick={toggleMic}
					>
						{dictation.state === "loading" ? (
							<>
								<LoaderCircle size={16} className="buddy-mic-spin" />
								{dictation.progress > 0 && dictation.progress < 1 && <small>{Math.round(dictation.progress * 100)}%</small>}
							</>
						) : dictation.on ? (
							<Square size={12} fill="currentColor" />
						) : (
							<Mic size={17} />
						)}
					</button>
				)}
				<button type="submit" className="btn buddy-send" disabled={chat.busy || !chat.enabled || !draft.trim()}>
					<span>Send</span>
					<span aria-hidden>↑</span>
				</button>
			</form>
		</section>
	);
}

/** History: past conversations, newest first; opening one continues it. The page adds "New conversation" under
 * the list; the drawer has its own in its top bar. */
export function HistoryList({ chat, onDone, withNew = true }: { chat: BuddyChat; onDone: () => void; withNew?: boolean }) {
	const [editing, setEditing] = useState<number | null>(null);
	const day = (iso: string) => new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short" });
	return (
		<div className="buddy-history">
			{chat.sessions.length ? (
				chat.sessions.map((s) =>
					s.id === editing ? (
						<TitleEditor key={s.id} session={s} onSave={(title) => void chat.rename(s.id, title)} onClose={() => setEditing(null)} />
					) : (
						<div key={s.id} className="buddy-history-row">
							<button type="button" className="buddy-history-item" aria-current={s.id === chat.sessionId ? "true" : undefined} onClick={() => void chat.reopen(s.id).then(onDone)}>
								<span>{s.title || s.first || "Conversation"}</span>
								<small>{day(s.last_at)}</small>
							</button>
							<button type="button" className="buddy-history-rename" aria-label={`Rename “${s.title || s.first || "Conversation"}”`} title="Rename" onClick={() => setEditing(s.id)}>
								<svg viewBox="0 0 20 20" width="14" height="14" aria-hidden fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
									<path d="M13.5 3.5l3 3L7 16H4v-3z" />
								</svg>
							</button>
						</div>
					),
				)
			) : (
				<p>Your conversations will appear here.</p>
			)}
			{withNew && (
				<button type="button" className="btn sm" onClick={() => void chat.fresh().then(onDone)}>
					New conversation
				</button>
			)}
		</div>
	);
}

/** A conversation's name as a text box: Enter or leaving the box saves, Esc cancels. Empty brings back the first question. */
export function TitleEditor({ session, onSave, onClose, className = "" }: { session: ChatSession; onSave: (title: string) => void; onClose: () => void; className?: string }) {
	const [value, setValue] = useState(session.title ?? session.first.slice(0, CHAT_TITLE_MAX));
	const done = useRef(false);
	const finish = (save: boolean) => {
		if (done.current) return;
		done.current = true;
		if (save && value.trim() !== (session.title ?? session.first.slice(0, CHAT_TITLE_MAX)).trim()) onSave(value);
		onClose();
	};
	return (
		<form
			className={`buddy-history-edit ${className}`}
			onSubmit={(e) => {
				e.preventDefault();
				finish(true);
			}}
		>
			<input
				autoFocus
				onFocus={(e) => e.currentTarget.select()}
				value={value}
				maxLength={CHAT_TITLE_MAX}
				aria-label="Conversation name"
				placeholder={session.first.slice(0, CHAT_TITLE_MAX) || "Conversation"}
				onChange={(e) => setValue(e.target.value)}
				onBlur={() => finish(true)}
				onKeyDown={(e) => {
					if (e.key === "Escape") {
						e.preventDefault();
						e.stopPropagation();
						finish(false);
					}
				}}
			/>
			<small>Enter to save · Esc to cancel · empty shows the first question</small>
		</form>
	);
}

/** The template's buddy-panel dialog (the drawer's History) */
export function Panel({ title, open, onClose, children }: { title: string; open: boolean; onClose: () => void; children: React.ReactNode }) {
	const ref = useRef<HTMLDialogElement>(null);
	useEffect(() => {
		const d = ref.current;
		if (!d) return;
		if (open && !d.open) d.showModal();
		if (!open && d.open) d.close();
	}, [open]);
	return (
		<dialog ref={ref} className="buddy-panel" aria-labelledby="buddy-panel-title" onClose={onClose} onClick={(e) => e.target === ref.current && onClose()}>
			{open && (
				<>
					<header className="buddy-panel-heading">
						<h2 id="buddy-panel-title">{title}</h2>
						<button type="button" className="buddy-icon" aria-label="Close dialog" onClick={onClose}>
							×
						</button>
					</header>
					{children}
				</>
			)}
		</dialog>
	);
}
