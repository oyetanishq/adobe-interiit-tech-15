/**
 * "Ask your buddy" on every page: the template's buddy-launcher and buddy-drawer (my-buddy.js open()). The drawer
 * knows the page it was opened from, so "this" means that page. Under its
 * heading, a bar names the current conversation, with History and New conversation beside it.
 */
import { useEffect, useRef, useState } from "react";
import { useLocation } from "react-router";
import { History as HistoryIcon, SquarePen } from "lucide-react";
import { HistoryList, Mascot, Panel, Room } from "@/components/buddy/chat";
import { pageFor, useBuddyChat } from "@/components/buddy/use-chat";
import { useAuthStore } from "@/store/auth";

export default function BuddyDrawer() {
	const path = useLocation().pathname;
	const [open, setOpen] = useState(false);
	const ref = useRef<HTMLDialogElement>(null);

	useEffect(() => {
		const d = ref.current;
		if (!d) return;
		if (open && !d.open) d.showModal();
		if (!open && d.open) d.close();
	}, [open]);

	return (
		<>
			{path !== "/buddy" && !open && (
				<button type="button" className="buddy-launcher" aria-label="Ask your buddy" aria-haspopup="dialog" aria-controls="buddy-drawer" onClick={() => setOpen(true)}>
					<Mascot />
					<span>Ask your buddy</span>
				</button>
			)}
			<dialog ref={ref} className="buddy-drawer" id="buddy-drawer" aria-labelledby="buddy-drawer-title" onClose={(e) => e.target === e.currentTarget && setOpen(false)} onClick={(e) => e.target === ref.current && setOpen(false)}>
				{open && <DrawerBody path={path} close={() => setOpen(false)} />}
			</dialog>
		</>
	);
}

function DrawerBody({ path, close }: { path: string; close: () => void }) {
	const { page, prompts, pose } = pageFor(path);
	const chat = useBuddyChat(page);
	const user = useAuthStore((s) => s.user);
	const [history, setHistory] = useState(false);
	// the conversation's first question names it, as in History; a new one has none yet
	const title = chat.sessions.find((s) => s.id === chat.sessionId)?.first || chat.items.find((i) => i.role === "user")?.content || "New conversation";

	return (
		<>
			<header className="buddy-drawer-heading">
				<div>
					<Mascot />
					<h2 id="buddy-drawer-title">My Buddy</h2>
				</div>
				<div>
					<button type="button" className="buddy-icon" aria-label="Close My Buddy" onClick={close}>
						×
					</button>
				</div>
			</header>
			<div className="buddy-drawer-bar">
				<p className="buddy-drawer-convo" title={title}>
					{title}
				</p>
				<div>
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
					<Room chat={chat} page={page} prompts={prompts} pose={pose} inDrawer name={user?.name.split(" ")[0] ?? ""} />
				</div>
			</div>
			<Panel title="Conversation history" open={history} onClose={() => setHistory(false)}>
				<HistoryList chat={chat} withNew={false} onDone={() => setHistory(false)} />
			</Panel>
		</>
	);
}
