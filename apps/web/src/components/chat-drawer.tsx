import { useEffect, useRef, useState } from "react";
import { RotateCcw, Send, X } from "lucide-react";
import { BuddyFace } from "@/components/fork/buddy";
import { Markdown } from "@/components/learn";
import { ProposalCard } from "@/components/plan-bits";
import { learnApi, streamChat, type ChatMessage, type Proposal } from "@/lib/learn";
import { iconButtonClass, inputClass, primaryButtonClass } from "@/lib/styles";

type Item = { key: string; role: "user" | "assistant"; content: string; proposals: Proposal[]; streaming?: boolean } | { key: string; role: "divider"; label: string };
type Message = Extract<Item, { role: "user" | "assistant" }>;

const dayLabel = (iso: string) => new Date(iso).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

const SUGGESTIONS = ["What should I do today?", "Why is DSA first in my plan?", "I have exams elsewhere next week, pause my plan", "Add a test on SQL joins", "How close am I to my goal?"];

const TOOL_LABEL: Record<string, string> = {
	get_plan: "reading your roadmap",
	get_mastery: "checking your mastery",
	explain_module: "looking up the module",
	find_topic: "finding the topic",
	list_goals: "listing goals",
	list_electives: "listing electives",
	memory_search: "remembering",
	memory_read: "remembering",
	memory_list: "remembering",
};

function fromMessages(messages: ChatMessage[]): Item[] {
	const out: Item[] = [];
	let session: number | null = null;
	for (const m of messages) {
		// each earlier conversation is closed and saved to memory; mark where a new one starts
		if (session !== null && m.session_id !== session) out.push({ key: `d-${m.session_id}`, role: "divider", label: `New chat · ${dayLabel(m.created_at)}` });
		session = m.session_id;
		const prev = out[out.length - 1];
		// one assistant reply can carry several proposals, stored as extra rows with no text
		if (m.role === "assistant" && !m.content && prev?.role === "assistant") {
			if (m.proposal) prev.proposals.push(m.proposal);
			continue;
		}
		out.push({ key: String(m.id), role: m.role, content: m.content, proposals: m.proposal ? [m.proposal] : [] });
	}
	return out;
}

/** The study buddy, docked on the right of every student page. */
export default function ChatDrawer() {
	const [open, setOpen] = useState(false);
	const [items, setItems] = useState<Item[]>([]);
	const [enabled, setEnabled] = useState(true);
	const [text, setText] = useState("");
	const [busy, setBusy] = useState(false);
	const [status, setStatus] = useState<string | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [loaded, setLoaded] = useState(false);
	const end = useRef<HTMLDivElement>(null);
	const seq = useRef(0);

	useEffect(() => {
		if (!open || loaded) return;
		learnApi
			.chat()
			.then((c) => {
				setItems(fromMessages(c.messages));
				setEnabled(c.enabled);
				setLoaded(true);
			})
			.catch((e: Error) => setError(e.message));
	}, [open, loaded]);

	useEffect(() => {
		end.current?.scrollIntoView({ block: "end" });
	}, [items, status]);

	const send = async (message: string) => {
		if (!message.trim() || busy) return;
		setText("");
		setError(null);
		setBusy(true);
		const n = ++seq.current;
		const reply: Message = { key: `a-new-${n}`, role: "assistant", content: "", proposals: [], streaming: true };
		setItems((xs) => [...xs, { key: `u-new-${n}`, role: "user", content: message, proposals: [] }, reply]);
		const patch = (fn: (r: Message) => Message) => setItems((xs) => xs.map((x) => (x.key === reply.key && x.role !== "divider" ? fn(x) : x)));
		try {
			await streamChat(message, (ev) => {
				if (ev.type === "text") {
					setStatus(null);
					patch((r) => ({ ...r, content: r.content + ev.data }));
				} else if (ev.type === "tool") setStatus(TOOL_LABEL[ev.data] ?? "preparing a preview");
				else if (ev.type === "proposal") patch((r) => ({ ...r, proposals: [...r.proposals, ev.data] }));
				else if (ev.type === "error") setError(ev.data);
			});
		} catch (e) {
			setError(e instanceof Error ? e.message : "The buddy could not answer");
		} finally {
			patch((r) => ({ ...r, streaming: false }));
			setStatus(null);
			setBusy(false);
		}
	};

	const fresh = async () => {
		const r = await learnApi.newChat().catch(() => null);
		if (!r) return;
		// keep the old conversation on screen; the buddy starts fresh below the line
		setItems((xs) => (xs.length === 0 || xs[xs.length - 1].role === "divider" ? xs : [...xs, { key: `d-${r.session_id}`, role: "divider", label: "New chat" }]));
	};

	return (
		<>
			{!open && (
				// FORK's "Ask your buddy" pill (docs/fork-redesign); the drawer itself is restyled in Phase 2
				<button
					type="button"
					onClick={() => setOpen(true)}
					className="fixed right-5 bottom-5 z-30 flex cursor-pointer items-center gap-2.5 rounded-full border border-fork-line bg-white py-1.5 pr-5 pl-1.5 font-fork text-[12px] font-semibold text-fork-ink shadow-[0_8px_24px_#191d2914] transition-shadow hover:shadow-[0_10px_28px_#191d2922] focus-visible:outline-2 focus-visible:outline-fork-deep"
				>
					<BuddyFace size={36} /> Ask your buddy
				</button>
			)}
			{open && (
				<aside aria-label="Study buddy chat" className="fixed inset-y-0 right-0 z-40 flex w-full flex-col border-l-[3px] border-map-ink bg-map-sea sm:w-[440px]">
					<header className="flex items-center justify-between gap-2 border-b-[3px] border-map-ink bg-map-paper px-4 py-3">
						<div>
							<p className="font-map-display text-2xl leading-none font-black text-map-route uppercase">Buddy</p>
							<p className="text-[10px] text-map-muted">Remembers you across chats. Changes are always shown before they happen.</p>
						</div>
						<div className="flex gap-1.5">
							<button type="button" onClick={() => void fresh()} title="New chat (this one is saved to memory)" aria-label="New chat" className={`${iconButtonClass} size-8`}>
								<RotateCcw size={14} />
							</button>
							<button type="button" onClick={() => setOpen(false)} aria-label="Close chat" className={`${iconButtonClass} size-8`}>
								<X size={14} />
							</button>
						</div>
					</header>
					<div className="flex-1 overflow-y-auto px-4 py-4">
						{!enabled ? (
							<p className="border-2 border-map-ink bg-map-paper p-3 text-xs">
								The buddy is off: the LLM isn't configured (LLM_MODEL, LLM_API_KEY, LLM_API_BASE). Everything else works without it.
							</p>
						) : (
							<div className="flex flex-col gap-3">
								{items.length === 0 && loaded && (
									<div className="flex flex-col gap-2">
										<p className="text-xs">Ask about your plan, or ask for a change. Try:</p>
										{SUGGESTIONS.map((s) => (
											<button
												key={s}
												type="button"
												onClick={() => void send(s)}
												className="cursor-pointer border-2 border-dashed border-map-ink/50 bg-map-paper/60 px-3 py-2 text-left text-xs hover:border-map-ink"
											>
												{s}
											</button>
										))}
									</div>
								)}
								{items.map((m) =>
									m.role === "divider" ? (
										<div key={m.key} className="my-1 flex items-center gap-2 text-[10px] font-bold tracking-wider text-map-muted uppercase">
											<span className="h-0 flex-1 border-t-2 border-dashed border-map-ink/30" />
											{m.label}
											<span className="h-0 flex-1 border-t-2 border-dashed border-map-ink/30" />
										</div>
									) : (
										<div key={m.key} className={`flex flex-col gap-2 ${m.role === "user" ? "items-end" : "items-start"}`}>
											{(m.content || m.streaming) && (
												<div className={`max-w-[92%] border-2 px-3 py-2 ${m.role === "user" ? "border-map-ink bg-map-ink text-map-paper" : "border-map-ink bg-map-paper"}`}>
													{m.role === "user" ? <p className="text-[13px] whitespace-pre-wrap">{m.content}</p> : <Markdown>{m.content || "…"}</Markdown>}
												</div>
											)}
											{m.proposals.map((p) => (
												<div key={p.id} className="w-full">
													<ProposalCard proposal={p} />
												</div>
											))}
										</div>
									),
								)}
								{status && <p className="text-[11px] text-map-muted italic">Buddy is {status}…</p>}
								{error && <p className="border-2 border-map-route bg-map-route/10 px-3 py-2 text-xs text-map-route">{error}</p>}
								<div ref={end} />
							</div>
						)}
					</div>
					{enabled && (
						<form
							onSubmit={(e) => {
								e.preventDefault();
								void send(text);
							}}
							className="flex gap-2 border-t-[3px] border-map-ink bg-map-paper p-3"
						>
							<input value={text} onChange={(e) => setText(e.target.value)} placeholder="Message Buddy…" className={inputClass} maxLength={4000} disabled={busy} />
							<button type="submit" disabled={busy || !text.trim()} aria-label="Send" className={`${primaryButtonClass} px-3`}>
								<Send size={16} />
							</button>
						</form>
					)}
				</aside>
			)}
		</>
	);
}
