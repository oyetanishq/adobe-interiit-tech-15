/**
 * My Buddy's conversation, shared by the page (pages/buddy) and the drawer (./drawer): the template's
 * buddy-room markup (template/fork-react/my-buddy.js body()), on our live chat. Styled by styles/buddy.css.
 */
import { useEffect, useRef, useState, type FormEvent } from "react";
import { ThinkingOrb } from "thinking-orbs";
import { Markdown } from "@/components/markdown";
import { ANIMALS, buddySrc, COMPANIONS, type Pose } from "@/lib/buddy";
import { CHAT_TITLE_MAX, learnApi, type ChatPage, type ChatSession, type Proposal } from "@/lib/learn";
import type { BuddyChat, Item, ReplyStatus } from "./use-chat";
import { DECIDED } from "./mood";
import { useMyBuddy } from "@/lib/use-my-buddy";
import { resolveTheme, useTheme } from "@/lib/theme";

/**
 * The buddy's picture. `live` gives it a slow breath and a soft fade each time its pose changes (./mood, styles/buddy.css);
 * `onPoke` makes it clickable, for a short reaction.
 */
export function Mascot({ pose = "idle", className = "", animal, live = false, onPoke }: { pose?: Pose; className?: string; animal?: (typeof ANIMALS)[number]; live?: boolean; onPoke?: () => void }) {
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
	// A new pose is a new picture: keyed by it, so it fades in rather than swapping in a blink
	return <img key={live ? src : undefined} src={src} className={`fork-mascot${live ? " buddy-live" : ""}${onPoke ? " buddy-poke" : ""} ${className}`} alt="" width={144} height={144} decoding="async" {...poke} />;
}

/** A change the buddy prepared (a proposal), as the template's decision card: apply it or keep the current plan.
 * `applyOnly` shows just a full-width "Apply change" (Acads' elective popup, where closing it keeps the plan). */
export function Decision({ proposal, applyOnly = false, onDecided }: { proposal: Proposal; applyOnly?: boolean; onDecided?: (accepted: boolean) => void }) {
	const [p, setP] = useState(proposal);
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);
	const decide = async (accept: boolean) => {
		setBusy(true);
		setError(null);
		try {
			const res = await learnApi.decide(p.id, accept);
			setP({ ...p, status: res.status as Proposal["status"] });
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
	const outcome = { pending: "Preview", accepted: "Applied", rejected: "Kept current plan", stale: "Out of date", impossible: "Not possible" }[p.status];
	const day = (d: string | null) => (d ? new Date(`${d}T12:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : "—");
	const rows: [string, string][] = [
		["Finish", p.before.finish_date === p.after.finish_date ? day(p.after.finish_date) : `${day(p.before.finish_date)} → ${day(p.after.finish_date)}`],
		["Goal work", p.before.goal_hours === p.after.goal_hours ? `${p.after.goal_hours} h` : `${p.before.goal_hours} h → ${p.after.goal_hours} h`],
		["Fits your target date", p.after.status === "fits" ? `Yes, ${p.after.slack_hours} h to spare` : `No, ${p.after.shortfall_hours} h short`],
	];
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
			{p.status === "pending" && (
				<div className={`buddy-response-actions${applyOnly ? " is-apply-only" : ""}`}>
					<button type="button" className="btn sm" disabled={busy} onClick={() => void decide(true)}>
						Apply change
					</button>
					{!applyOnly && (
						<button type="button" className="buddy-link" disabled={busy} onClick={() => void decide(false)}>
							Keep current plan
						</button>
					)}
				</div>
			)}
			{p.status === "stale" && <p>Your roadmap changed since this preview. Ask again for an up-to-date one.</p>}
			{error && <p role="alert">{error}</p>}
		</section>
	);
}

function Message({ item }: { item: Item }) {
	const buddy = COMPANIONS[useMyBuddy()].name;
	if (item.role === "user")
		return (
			<article className="buddy-msg buddy-msg-you">
				<span className="buddy-sr-only">You</span>
				<p>{item.content}</p>
			</article>
		);
	const rich = item.proposals.length > 0;
	if (!item.content.trim() && !rich) return null;
	return (
		<article className={`buddy-msg buddy-msg-guide${rich ? " buddy-msg-rich" : ""}`}>
			<div className="buddy-msg-byline">
				<Mascot />
				<span>{buddy}</span>
			</div>
			<div className="buddy-msg-content">
				{item.content.trim() && <div className="buddy-reply"><Markdown className="md">{item.content}</Markdown></div>}
				{item.proposals.map((p) => (
					<Decision key={p.id} proposal={p} />
				))}
			</div>
		</article>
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

/** The conversation: the template's buddy-room (log with intro and starter questions, compose). The starter
 * questions show only before the first message: there's no "Suggested questions" under a conversation. */
export function Room({ chat, page, prompts, pose, inDrawer = false, name, onPoke }: { chat: BuddyChat; page?: ChatPage; prompts: string[]; pose: Pose; inDrawer?: boolean; name: string; onPoke?: () => void }) {
	const [draft, setDraft] = useState("");
	const log = useRef<HTMLDivElement>(null);
	useEffect(() => {
		log.current?.scrollTo({ top: log.current.scrollHeight });
	}, [chat.items, chat.status]);
	const submit = (e: FormEvent) => {
		e.preventDefault();
		const text = draft.trim();
		if (!text) return;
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
				{chat.items.map((item) => (
					<Message key={item.key} item={item} />
				))}
				<ReplyIndicator status={chat.error ? null : chat.status} />
				{chat.error && (
					<p className="buddy-room-subject" role="alert">
						{chat.error}
					</p>
				)}
			</div>
			{!chat.enabled && <p className="buddy-room-subject">Your buddy is off: the assistant isn’t configured on this server.</p>}
			<form className="buddy-compose" id="chat-form" onSubmit={submit}>
				<label className="buddy-sr-only" htmlFor={inDrawer ? "chat-input-drawer" : "chat-input"}>
					Message your buddy
				</label>
				<input
					id={inDrawer ? "chat-input-drawer" : "chat-input"}
					name="prompt"
					type="text"
					required
					maxLength={4000}
					autoComplete="off"
					placeholder={inDrawer && subject ? "Ask about this page…" : "Ask a question…"}
					value={draft}
					disabled={!chat.enabled}
					onChange={(e) => {
						setDraft(e.target.value);
						chat.setTyping(e.target.value.trim() !== "");
					}}
					onFocus={(e) => chat.setTyping(e.target.value.trim() !== "")}
					onBlur={() => chat.setTyping(false)}
				/>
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
