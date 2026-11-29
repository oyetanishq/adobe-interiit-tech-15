/**
 * "Ask your buddy" on every page: the template's buddy-launcher and buddy-drawer (my-buddy.js open()). The drawer
 * knows the page it was opened from, so "this" means that page. Under its
 * heading, a bar names the current conversation, with History and New conversation beside it.
 * It slides in from the right and slides back out before it closes (styles/buddy.css).
 */
import { useEffect, useRef, useState } from "react";
import { useLocation } from "react-router";
import { History as HistoryIcon, Pencil, SquarePen } from "lucide-react";
import { HistoryList, Mascot, Panel, Room, TitleEditor } from "@/components/buddy/chat";
import { useBuddyMood } from "@/components/buddy/mood";
import { pageFor, useBuddyChat } from "@/components/buddy/use-chat";
import { useAuthStore } from "@/store/auth";

// "closing" while it slides out: the dialog stays open, with its conversation, until the slide ends
type Phase = "closed" | "open" | "closing";
const SLIDE_OUT_MS = 260;
const reducedMotion = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

export default function BuddyDrawer() {
	const path = useLocation().pathname;
	const [phase, setPhase] = useState<Phase>("closed");
	const ref = useRef<HTMLDialogElement>(null);

	useEffect(() => {
		const d = ref.current;
		if (!d) return;
		if (phase === "open" && !d.open) d.showModal();
		if (phase === "closed" && d.open) d.close();
		if (phase !== "closing") return;
		// if the slide's end never arrives (motion reduced, tab hidden), close anyway
		const done = window.setTimeout(() => setPhase("closed"), reducedMotion() ? 0 : SLIDE_OUT_MS + 120);
		return () => window.clearTimeout(done);
	}, [phase]);

	const close = () => setPhase((p) => (p === "open" ? "closing" : p));

	return (
		<>
			{path !== "/buddy" && phase === "closed" && (
				<button type="button" className="buddy-launcher" aria-label="Ask your buddy" aria-haspopup="dialog" aria-controls="buddy-drawer" onClick={() => setPhase("open")}>
					<Mascot live />
					<span>Ask your buddy</span>
				</button>
			)}
			<dialog
				ref={ref}
				className={`buddy-drawer${phase === "closing" ? " is-closing" : ""}`}
				id="buddy-drawer"
				aria-labelledby="buddy-drawer-title"
				onKeyDown={(e) => {
					// Escape slides out instead of vanishing: taken here, as the browser doesn't always let a page cancel it later
					// (not from the History panel on top of it: that Escape closes only the panel)
					if (e.key !== "Escape" || e.defaultPrevented || (e.target as Element).closest("dialog") !== e.currentTarget) return;
					e.preventDefault();
					close();
				}}
				onCancel={(e) => {
					// React passes the History panel's own cancel up to here: leave that one to the panel
					if (e.target !== e.currentTarget) return;
					e.preventDefault();
					close();
				}}
				onClose={(e) => e.target === e.currentTarget && setPhase("closed")}
				onClick={(e) => e.target === ref.current && close()}
				onAnimationEnd={(e) => e.target === e.currentTarget && e.animationName === "buddy-drawer-out" && setPhase("closed")}
			>
				{phase !== "closed" && <DrawerBody path={path} close={close} />}
			</dialog>
		</>
	);
}

function DrawerBody({ path, close }: { path: string; close: () => void }) {
	const { page, prompts, pose } = pageFor(path);
	const chat = useBuddyChat(page);
	const mood = useBuddyMood(chat, pose, "");
	const user = useAuthStore((s) => s.user);
	const [history, setHistory] = useState(false);
	const [renaming, setRenaming] = useState(false);
	// the conversation's name, as in History: the one the student gave it, else its first question; a new one has none yet
	const current = chat.sessions.find((s) => s.id === chat.sessionId);
	const title = current?.title || current?.first || chat.items.find((i) => i.role === "user")?.content || "New conversation";

	return (
		<>
			<header className="buddy-drawer-heading">
				<div>
					<Mascot pose={mood.pose} live onPoke={mood.poke} />
					<h2 id="buddy-drawer-title">My Buddy</h2>
					{mood.reacting && (
						<span className="buddy-drawer-say" key={mood.line} aria-live="polite">
							{mood.line}
						</span>
					)}
				</div>
				<div>
					<button type="button" className="buddy-icon" aria-label="Close My Buddy" onClick={close}>
						×
					</button>
				</div>
			</header>
			<div className="buddy-drawer-bar">
				{renaming && current ? (
					<TitleEditor className="in-bar" session={current} onSave={(name) => void chat.rename(current.id, name)} onClose={() => setRenaming(false)} />
				) : (
					<p className="buddy-drawer-convo" title={title}>
						{title}
					</p>
				)}
				<div>
					{/* A conversation can be renamed once it is saved, after its first message */}
					{current && !renaming && (
						<button type="button" className="buddy-icon" aria-label="Rename conversation" title="Rename conversation" onClick={() => setRenaming(true)}>
							<Pencil size={15} strokeWidth={1.75} aria-hidden />
						</button>
					)}
					<button type="button" className="buddy-icon" aria-label="Conversation history" title="Conversation history" aria-haspopup="dialog" onClick={() => setHistory(true)}>
						<HistoryIcon size={17} strokeWidth={1.75} aria-hidden />
					</button>
					<button type="button" className="buddy-icon" aria-label="New conversation" title="New conversation" disabled={chat.busy || chat.items.length === 0} onClick={() => void chat.fresh()}>
						<SquarePen size={16} strokeWidth={1.75} aria-hidden />
					</button>
				</div>
			</div>
			<div data-buddy-body="">
				<div className="buddy-layout">
					<Room chat={chat} page={page} prompts={prompts} pose={mood.pose} onPoke={mood.poke} inDrawer name={user?.name.split(" ")[0] ?? ""} />
				</div>
			</div>
			<Panel title="Conversation history" open={history} onClose={() => setHistory(false)}>
				<HistoryList chat={chat} withNew={false} onDone={() => setHistory(false)} />
			</Panel>
		</>
	);
}
