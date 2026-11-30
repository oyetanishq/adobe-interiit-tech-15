/**
 * My Buddy's conversation, shared by the page (pages/buddy) and the drawer (./drawer): the template's
 * buddy-room markup (template/fork-react/my-buddy.js body()), on our live chat. Styled by styles/buddy.css.
 */
import { useEffect, useRef, useState, type FormEvent } from "react";
import { ThinkingOrb } from "thinking-orbs";
import Dictation from "./dictation";
import { Markdown } from "@/components/learn";
import { ANIMALS, buddySrc, COMPANIONS, type Pose } from "@/lib/buddy";
import { learnApi, type ChatPage, type Proposal } from "@/lib/learn";
import type { BuddyChat, Item, ReplyStatus } from "./use-chat";
import { useMyBuddy } from "@/lib/use-my-buddy";

export function Mascot({ pose = "idle", className = "", animal }: { pose?: Pose; className?: string; animal?: (typeof ANIMALS)[number] }) {
	const mine = useMyBuddy();
	return <img src={buddySrc(pose, animal ?? mine)} className={`fork-mascot ${className}`} alt="" width={144} height={144} decoding="async" />;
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
				<span>Buddy</span>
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

function ReplyIndicator({ status }: { status: ReplyStatus | null }) {
	const buddy = COMPANIONS[useMyBuddy()].name;
	return (
		<div role="status" aria-atomic="true">
			{status && (
				<div className="buddy-working">
					<ThinkingOrb className="buddy-working-orb" state={status.phase} size={20} color="#365ca3" theme="light" aria-hidden="true" />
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
export function Room({ chat, page, prompts, pose, inDrawer = false, name }: { chat: BuddyChat; page?: ChatPage; prompts: string[]; pose: Pose; inDrawer?: boolean; name: string }) {
	const [draft, setDraft] = useState("");
	const log = useRef<HTMLDivElement>(null);
	const replyStatus = chat.error ? null : chat.status;
	useEffect(() => {
		log.current?.scrollTo({ top: log.current.scrollHeight });
	}, [chat.items, replyStatus, chat.error]);
	const submit = (e: FormEvent) => {
		e.preventDefault();
		const text = draft.trim();
		if (!text || !chat.ready || chat.busy) return;
		setDraft("");
		void chat.send(text);
	};
	const subject = page?.label && inDrawer ? page.label : "";
	const promptList = (
		<div className="buddy-prompts">
			{prompts.map((label) => (
				<button key={label} type="button" className="buddy-prompt" disabled={chat.busy || !chat.ready} onClick={() => void chat.send(label)}>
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
						{inDrawer && <Mascot pose={pose} className="buddy-drawer-character" />}
						<h2>{subject ? "Let’s look at this together." : `What’s on your mind, ${name}?`}</h2>
						<p>{subject ? `About ${subject}${page?.activity ? ` · ${page.activity}` : ""}` : "Pick up your learning, plan your week or explore what’s next."}</p>
						{promptList}
					</div>
				)}
				{chat.items.map((item) => (
					<Message key={item.key} item={item} />
				))}
				<ReplyIndicator status={replyStatus} />
				{!chat.loaded && !chat.error && <p className="buddy-room-subject" role="status">Opening your conversation…</p>}
				{chat.error && (
					<div>
						<p className="buddy-room-subject" role="alert">{chat.error}</p>
						{!chat.loaded && <button className="buddy-link" type="button" onClick={chat.retryLoad}>Try again</button>}
					</div>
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
					placeholder={page?.path === "/calendar" ? "Describe a schedule change…" : inDrawer && subject ? "Ask about this page…" : "Ask a question…"}
					value={draft}
					disabled={!chat.enabled}
					onChange={(e) => setDraft(e.target.value)}
				/>
				{page?.path === "/calendar" && <Dictation disabled={!chat.ready || chat.busy} onText={(text) => setDraft((old) => [old.trim(), text].filter(Boolean).join(" ").slice(0, 4000))} />}
				<button type="submit" className="btn buddy-send" disabled={chat.busy || !chat.ready || !draft.trim()}>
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
	const day = (iso: string) => new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short" });
	const disabled = !chat.loaded || chat.busy || chat.switching;
	return (
		<div className="buddy-history">
			{chat.sessions.length ? (
				chat.sessions.map((s) => (
					<button
						key={s.id}
						type="button"
						className="buddy-history-item"
						aria-current={s.id === chat.sessionId ? "true" : undefined}
						disabled={disabled}
						onClick={() => void chat.reopen(s.id).then(onDone)}
					>
						<span>{s.first || "Conversation"}</span>
						<small>{day(s.last_at)}</small>
					</button>
				))
			) : (
				<p>Your conversations will appear here.</p>
			)}
			{withNew && (
				<button type="button" className="btn sm" disabled={disabled} onClick={() => void chat.fresh().then(onDone)}>
					New conversation
				</button>
			)}
		</div>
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
