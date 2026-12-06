/**
 * The bell, top right: what the buddy says first (docs/community/proactive-buddy.md). A nudge tells you something, a question
 * has one-tap answers, and a suggestion's answer makes the same preview card the chat makes (nothing changes until
 * "Apply change"). "Reply in chat" starts a conversation that opens with the buddy's message.
 * Checks for new ones every 30 s while the page is visible (and so learns of an admin's edit: lib/data-version.ts);
 * opening the bell marks them read.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router";
import { Bell, X } from "lucide-react";
import { BuddyFace } from "@/components/fork/buddy";
import { Decision } from "@/components/buddy/chat";
import { CHAT_STARTED } from "@/components/buddy/use-chat";
import { ApiError, request } from "@/lib/api";
import { COMPANIONS } from "@/lib/buddy";
import { useDataVersion } from "@/lib/data-version";
import { iconButtonClass } from "@/lib/fork-styles";
import { notificationsApi, VOICE_CHANGED, VOICES, type BuddyNotification, type Inbox, type Voice } from "@/lib/notifications";
import { useMyBuddy } from "@/lib/use-my-buddy";
import { useAuthStore } from "@/store/auth";

const POLL_MS = 30_000;

function ago(iso: string): string {
	const min = Math.round((Date.now() - new Date(iso).getTime()) / 60_000);
	if (min < 1) return "just now";
	if (min < 60) return `${min} min ago`;
	const h = Math.round(min / 60);
	if (h < 24) return `${h} h ago`;
	const d = Math.round(h / 24);
	return d === 1 ? "yesterday" : `${d} days ago`;
}

function browserZone(): string {
	try {
		return Intl.DateTimeFormat().resolvedOptions().timeZone || "";
	} catch {
		return "";
	}
}

export function NotificationBell() {
	const role = useAuthStore((s) => s.user?.role);
	const [open, setOpen] = useState(false);
	const [inbox, setInbox] = useState<Inbox | null>(null);
	const box = useRef<HTMLDivElement>(null);
	const student = role === "student";

	// the first check of a page load also reports the browser's timezone, so quiet hours follow the student's clock
	const zoneSent = useRef(false);
	const refresh = useCallback(() => {
		const tz = zoneSent.current ? "" : browserZone();
		zoneSent.current = true;
		const load = tz ? request<Inbox>(`/api/me/notifications?tz=${encodeURIComponent(tz)}`) : notificationsApi.list();
		return load.then((inbox) => {
			setInbox(inbox);
			useDataVersion.getState().seen(inbox.data_version, inbox.last_change);
		}, (e: unknown) => {
			if (e instanceof ApiError && e.status === 403) setInbox(null);
		});
	}, []);

	// poll while the page is visible, and catch up when it comes back
	useEffect(() => {
		if (!student) return;
		const first = window.setTimeout(() => void refresh(), 0);
		const tick = () => document.visibilityState === "visible" && void refresh();
		const t = window.setInterval(tick, POLL_MS);
		document.addEventListener("visibilitychange", tick);
		return () => {
			window.clearTimeout(first);
			window.clearInterval(t);
			document.removeEventListener("visibilitychange", tick);
		};
	}, [student, refresh]);

	useEffect(() => {
		const onVoice = (e: Event) => setInbox((i) => (i ? { ...i, voice: (e as CustomEvent<Voice>).detail } : i));
		window.addEventListener(VOICE_CHANGED, onVoice);
		return () => window.removeEventListener(VOICE_CHANGED, onVoice);
	}, []);

	useEffect(() => {
		if (!open) return;
		const close = (e: MouseEvent | KeyboardEvent) => {
			if (e instanceof KeyboardEvent ? e.key === "Escape" : !box.current?.contains(e.target as Node)) setOpen(false);
		};
		window.addEventListener("mousedown", close);
		window.addEventListener("keydown", close);
		return () => {
			window.removeEventListener("mousedown", close);
			window.removeEventListener("keydown", close);
		};
	}, [open]);

	const toggle = () => {
		const next = !open;
		setOpen(next);
		if (next && student && inbox?.unread) {
			// shown as unread this time, read from the next check on
			void notificationsApi.readAll().then(() => setInbox((i) => (i ? { ...i, unread: 0 } : i)));
		}
	};

	const replace = (n: BuddyNotification) => setInbox((i) => (i ? { ...i, items: i.items.map((x) => (x.id === n.id ? n : x)) } : i));
	const drop = (id: number) => setInbox((i) => (i ? { ...i, items: i.items.filter((x) => x.id !== id) } : i));
	const unread = inbox?.unread ?? 0;

	return (
		<div ref={box} className="relative">
			<button type="button" aria-label={unread ? `Notifications, ${unread} new` : "Notifications"} aria-expanded={open} onClick={toggle} className={`${iconButtonClass} relative`}>
				<Bell size={16} />
				{unread > 0 && <span aria-hidden className="absolute top-[7px] right-[8px] size-2 rounded-full bg-[color:light-dark(#e0663d,#bb4518)] ring-2 ring-white" />}
			</button>
			{open && (
				<div role="dialog" aria-label="Notifications" className="bell-panel absolute top-12 right-0 z-50 flex max-h-[min(72vh,620px)] w-[min(360px,calc(100vw-24px))] flex-col overflow-hidden rounded-[17px] border border-fork-line bg-white shadow-[0_16px_40px_light-dark(#191d2918,#0000003f)]">
					{student && inbox ? <Feed inbox={inbox} onChange={replace} onDrop={drop} onClose={() => setOpen(false)} /> : <Empty />}
				</div>
			)}
		</div>
	);
}

function Empty({ name }: { name?: string }) {
	return (
		<div className="p-4">
			<p className="text-[13px] font-semibold text-fork-ink">You’re all caught up.</p>
			<p className="mt-1 text-[12px] text-fork-muted">{name ? `${name} will let you know when something needs you.` : "Reminders for your study sessions will show up here."}</p>
		</div>
	);
}

function Feed({ inbox, onChange, onDrop, onClose }: { inbox: Inbox; onChange: (n: BuddyNotification) => void; onDrop: (id: number) => void; onClose: () => void }) {
	const name = COMPANIONS[useMyBuddy()].name;
	const voice = VOICES.find((v) => v.id === inbox.voice) ?? VOICES[1];
	return (
		<>
			<div className="flex items-baseline justify-between gap-3 border-b border-fork-line px-4 pt-3.5 pb-3">
				<p className="text-[13px] font-semibold text-fork-ink">From {name}</p>
				<Link to="/profile" onClick={onClose} className="text-[11px] text-fork-muted underline-offset-2 hover:underline">
					{voice.label} · {voice.hint}
				</Link>
			</div>
			{inbox.items.length === 0 ? (
				<Empty name={name} />
			) : (
				<ul className="m-0 list-none overflow-y-auto p-0">
					{inbox.items.map((n) => (
						<Item key={n.id} n={n} onChange={onChange} onDrop={onDrop} onClose={onClose} />
					))}
				</ul>
			)}
		</>
	);
}

function Item({ n, onChange, onDrop, onClose }: { n: BuddyNotification; onChange: (n: BuddyNotification) => void; onDrop: (id: number) => void; onClose: () => void }) {
	const navigate = useNavigate();
	const path = useLocation().pathname;
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);
	const answered = n.status === "answered";
	const chatChip = n.chips.find((c) => c.opens_chat);

	const run = async (fn: () => Promise<void>) => {
		setBusy(true);
		setError(null);
		try {
			await fn();
		} catch (e) {
			setError(e instanceof Error ? e.message : "Something went wrong");
		} finally {
			setBusy(false);
		}
	};
	const toChat = () =>
		run(async () => {
			await notificationsApi.replyInChat(n.id);
			onChange({ ...n, status: "answered", answer: n.answer ?? "Replied in chat" });
			onClose();
			if (path === "/buddy") window.dispatchEvent(new Event(CHAT_STARTED));
			else navigate("/buddy");
		});
	const pick = (chip: string) => run(async () => onChange(await notificationsApi.answer(n.id, chip)));
	const dismiss = () =>
		run(async () => {
			await notificationsApi.dismiss(n.id);
			onDrop(n.id);
		});

	return (
		<li className={`border-b border-fork-line px-4 py-3.5 last:border-b-0 ${n.status === "unread" ? "bg-[color:light-dark(#fbfaf5,#1a1a17)]" : ""}`}>
			<div className="flex items-start gap-3">
				<BuddyFace size={32} className="mt-0.5" />
				<div className="min-w-0 flex-1">
					<p className="m-0 text-[12.5px] leading-snug text-fork-ink">{n.body}</p>
					<p className="mt-1 text-[11px] text-fork-muted">
						{ago(n.created_at)}
						{n.href && (
							<>
								{" · "}
								<Link to={n.href} onClick={onClose} className="font-semibold text-fork-ink underline-offset-2 hover:underline">
									Open
								</Link>
							</>
						)}
					</p>
				</div>
				<button type="button" aria-label="Dismiss" title="Dismiss" disabled={busy} onClick={() => void dismiss()} className="-mt-1 -mr-1.5 grid size-7 shrink-0 place-items-center rounded-full text-fork-muted hover:bg-[color:light-dark(#f1f1f3,#1f1f21)] hover:text-fork-ink">
					<X size={14} />
				</button>
			</div>
			<div className="pl-11">
				{answered && n.answer && <p className="mt-2 text-[11.5px] text-fork-muted">You said: “{n.answer}”</p>}
				{!answered && n.chips.length > 0 && (
					<div className="mt-2.5 flex flex-wrap gap-1.5">
						{n.chips.map((c) => (
							<button
								key={c.id}
								type="button"
								disabled={busy}
								onClick={() => void (c.opens_chat ? toChat() : pick(c.id))}
								className="rounded-full border border-fork-line bg-white px-3 py-1.5 text-[11.5px] font-semibold text-fork-ink hover:border-fork-ink disabled:opacity-50"
							>
								{c.label}
							</button>
						))}
					</div>
				)}
				{!answered && !chatChip && n.kind !== "nudge" && n.family !== "mcp" && (
					<button type="button" disabled={busy} onClick={() => void toChat()} className="mt-2 text-[11.5px] font-semibold text-fork-ink underline-offset-2 hover:underline">
						Reply in chat
					</button>
				)}
				{n.proposal && (
					<div className="mt-2">
						<Decision proposal={n.proposal} />
					</div>
				)}
				{error && (
					<p role="alert" className="mt-2 text-[11.5px] text-[color:light-dark(#b4412b,#e36b54)]">
						{error}
					</p>
				)}
			</div>
		</li>
	);
}
