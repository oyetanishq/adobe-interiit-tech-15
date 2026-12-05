/** My Buddy's conversation state and the page-aware helpers, shared by the page and the drawer (./chat.tsx). */
import type { ResourceCard } from "@/lib/resources";
import { useCallback, useEffect, useRef, useState } from "react";
import type { Pose } from "@/lib/buddy";
import { CHAT_TITLE_MAX, learnApi, streamChat, type ChatMessage, type ChatPage, type ChatSession, type Feeling, type Helpline, type Proposal } from "@/lib/learn";

/** The intent guard's one short question (api/intent.py): its options are sent back as the student's answer */
export type Clarify = { question: string; options: { intent: string; label: string }[] };
type ClarifyEvent = { type: "clarify"; data: Clarify };
export type Item = { key: string; role: "user" | "assistant"; content: string; proposals: Proposal[]; cards?: ResourceCard[]; streaming?: boolean; clarify?: Clarify; support?: Helpline };
/** What the buddy is doing between the question and its reply (./chat.tsx draws it as the orb + a line) */
export type ReplyStatus = { phase: "working" | "composing" } | { phase: "searching" | "weaving"; detail: string };

const THINKING: ReplyStatus = { phase: "working" };
const WRITING: ReplyStatus = { phase: "composing" };

const TOOL_LABEL: Record<string, string> = {
	get_plan: "Reading your roadmap…",
	get_mastery: "Checking your skills…",
	explain_module: "Looking up the module…",
	find_topic: "Finding the topic…",
	list_goals: "Listing goals…",
	list_electives: "Listing electives…",
	memory_search: "Remembering…",
	memory_read: "Remembering…",
	memory_list: "Remembering…",
	get_my_calendar: "Checking your calendar…",
	add_calendar_item: "Adding it to your calendar…",
	get_notifications: "Looking at my notes to you…",
	remember_this: "Saving that to memory…",
	forget_this: "Forgetting that…",
	find_resources: "Finding where to learn it…",
	lighter_day: "Making today lighter…",
};

/** Sent on window when the buddy added something to the calendar, so an open Calendar page reloads */
export const CALENDAR_CHANGED = "calendar-changed";

function fromMessages(messages: ChatMessage[]): Item[] {
	const out: Item[] = [];
	for (const m of messages) {
		const prev = out[out.length - 1];
		// one reply can carry several change previews, stored as extra rows with no text
		if (m.role === "assistant" && !m.content && prev?.role === "assistant") {
			if (m.proposal) prev.proposals.push(m.proposal);
			continue;
		}
		out.push({ key: String(m.id), role: m.role, content: m.content, proposals: m.proposal ? [m.proposal] : [], cards: m.cards ?? [] });
	}
	return out;
}

/** Sent on window when a conversation is renamed, so every open copy of the list shows the new name */
const RENAMED = "buddy-chat-renamed";

/** Sent on window when a conversation was started elsewhere (the bell's "Reply in chat"), so open chats reload */
export const CHAT_STARTED = "buddy-chat-started";

/** The current conversation, the past ones, and the actions on them */
export function useBuddyChat(page?: ChatPage) {
	const [items, setItems] = useState<Item[]>([]);
	const [sessions, setSessions] = useState<ChatSession[]>([]);
	const [sessionId, setSessionId] = useState<number | null>(null);
	const [enabled, setEnabled] = useState(true);
	const [loaded, setLoaded] = useState(false);
	const [busy, setBusy] = useState(false);
	const [status, setStatus] = useState<ReplyStatus | null>(null);
	const [error, setError] = useState<string | null>(null);
	/** The student is writing a message (the buddy listens) */
	const [typing, setTyping] = useState(false);
	/** How the student sounded in their last message (./mood shows it), until they send another; never stored */
	const [feeling, setFeeling] = useState<Exclude<Feeling, "neutral"> | null>(null);
	const seq = useRef(0);

	const load = useCallback(async () => {
		const c = await learnApi.chat();
		setItems(fromMessages(c.messages));
		setSessions(c.sessions);
		setSessionId(c.session_id);
		setEnabled(c.enabled);
		setLoaded(true);
	}, []);

	useEffect(() => {
		let live = true;
		learnApi.chat().then(
			(c) => {
				if (!live) return;
				setItems(fromMessages(c.messages));
				setSessions(c.sessions);
				setSessionId(c.session_id);
				setEnabled(c.enabled);
				setLoaded(true);
			},
			(e: Error) => live && setError(e.message),
		);
		return () => {
			live = false;
		};
	}, []);

	// The page and the floating buddy each hold the list: a rename in one is applied in the other
	useEffect(() => {
		const onRenamed = (e: Event) => {
			const { id, title } = (e as CustomEvent<{ id: number; title: string | null }>).detail;
			setSessions((all) => all.map((s) => (s.id === id ? { ...s, title } : s)));
		};
		window.addEventListener(RENAMED, onRenamed);
		return () => window.removeEventListener(RENAMED, onRenamed);
	}, []);

	// The bell's "Reply in chat" started a new conversation on the server: show it
	useEffect(() => {
		const onStarted = () => void load().catch((e: Error) => setError(e.message));
		window.addEventListener(CHAT_STARTED, onStarted);
		return () => window.removeEventListener(CHAT_STARTED, onStarted);
	}, [load]);

	const send = async (message: string) => {
		if (!message.trim() || busy) return;
		setError(null);
		setBusy(true);
		setStatus(THINKING);
		setFeeling(null);
		const n = ++seq.current;
		const reply: Item = { key: `a-new-${n}`, role: "assistant", content: "", proposals: [], streaming: true };
		setItems((xs) => [...xs, { key: `u-new-${n}`, role: "user", content: message, proposals: [] }, reply]);
		const patch = (fn: (r: Item) => Item) => setItems((xs) => xs.map((x) => (x.key === reply.key ? fn(x) : x)));
		let addedToCalendar = false;
		try {
			await streamChat(
				message,
				(raw) => {
					const ev = raw as typeof raw | ClarifyEvent;
					if (ev.type === "clarify") patch((r) => ({ ...r, clarify: ev.data }));
					else if (ev.type === "text") {
						if (ev.data.trim()) setStatus(WRITING);
						patch((r) => ({ ...r, content: r.content + ev.data }));
					} else if (ev.type === "replace") {
						setStatus(THINKING);
						patch((r) => ({ ...r, content: ev.data }));
					} else if (ev.type === "tool") {
						if (ev.data === "add_calendar_item") addedToCalendar = true;
						const detail = TOOL_LABEL[ev.data];
						setStatus(detail ? { phase: "searching", detail } : { phase: "weaving", detail: "Preparing a preview…" });
					}
					else if (ev.type === "resources") patch((r) => ({ ...r, cards: [...(r.cards ?? []), ev.data] }));
					else if (ev.type === "mood") setFeeling(ev.data.feeling === "neutral" ? null : ev.data.feeling);
					else if (ev.type === "support") patch((r) => ({ ...r, support: ev.data }));
					else if (ev.type === "proposal") {
						patch((r) => ({ ...r, proposals: [...r.proposals, ev.data] }));
						setStatus(WRITING);
					}
					else if (ev.type === "error") setError(ev.data);
				},
				page?.label ? page : undefined,
			);
		} catch (e) {
			setError(e instanceof Error ? e.message : "Your buddy couldn’t answer");
		} finally {
			patch((r) => ({ ...r, streaming: false }));
			if (addedToCalendar) window.dispatchEvent(new Event(CALENDAR_CHANGED));
			setStatus(null);
			setBusy(false);
			void learnApi.chat().then((c) => setSessions(c.sessions), () => undefined);
		}
	};

	/** Start a new conversation; the one left is saved to memory */
	const fresh = async () => {
		const r = await learnApi.newChat();
		setFeeling(null);
		setSessionId(r.session_id);
		setItems([]);
		void learnApi.chat().then((c) => setSessions(c.sessions), () => undefined);
	};

	/** Reopen a past conversation and continue it */
	const reopen = async (id: number) => {
		const r = await learnApi.openChat(id);
		setFeeling(null);
		setSessionId(r.session_id);
		setItems(fromMessages(r.messages));
		void learnApi.chat().then((c) => setSessions(c.sessions), () => undefined);
	};

	/** Rename a conversation; an empty name brings back its first question. Shown at once, undone if the save fails. */
	const rename = async (id: number, title: string) => {
		const name = title.trim().replace(/\s+/g, " ").slice(0, CHAT_TITLE_MAX) || null;
		const before = sessions.find((s) => s.id === id)?.title ?? null;
		const set = (value: string | null) => window.dispatchEvent(new CustomEvent(RENAMED, { detail: { id, title: value } }));
		set(name);
		try {
			const r = await learnApi.renameChat(id, name ?? "");
			set(r.title);
		} catch {
			set(before);
		}
	};

	return { items, sessions, sessionId, enabled, loaded, busy, status, error, typing, setTyping, feeling, send, fresh, reopen, rename, load };
}
export type BuddyChat = ReturnType<typeof useBuddyChat>;

/** The page the buddy is opened from: its name, suggested questions and the buddy's pose (buddy-guidance.js) */
export function pageFor(path: string): { page: ChatPage | undefined; prompts: string[]; pose: Pose; line: string } {
	const general = ["What should I learn next?", "Help me plan a lighter week", "Can I finish my goal earlier?"];
	const quiz = path.match(/^\/practice\/quiz\/([^/?]+)/);
	const task = path.match(/^\/practice\/q\/([^/?]+)/);
	if (path === "/" || path === "")
		return { page: { path: "/", label: "Dashboard" }, prompts: ["What should I do today?", "Help me plan a lighter week", "How am I doing this week?"], pose: "welcoming", line: "Ready when you are." };
	if (path.startsWith("/journey")) return { page: { path, label: "My Journey" }, prompts: ["What should I learn next?", "Why is this first on my roadmap?", "I already know this topic"], pose: "exploring", line: "Here’s a place to start." };
	if (path.startsWith("/mastery")) return { page: { path, label: "Mastery" }, prompts: ["What skills should I work on?", "How close am I to my goal?", "Which topic is weakest?"], pose: "thinking", line: "Let’s check the details." };
	if (quiz) return { page: { path, label: "Practice quiz", activity: decodeURIComponent(quiz[1]) }, prompts: ["How did I do in my practice?", "Help me revise the tricky part", "I already know this topic"], pose: "focused", line: "One question at a time." };
	if (task) return { page: { path, label: "Hands-on task", activity: decodeURIComponent(task[1]) }, prompts: ["Explain this task", "Help me get started", "Why did my answer fail?"], pose: "explaining", line: "Let’s work through a small example." };
	if (path.startsWith("/playground")) return { page: { path, label: "Playground" }, prompts: ["Explain this error", "What should I try next?", "Give me a small exercise"], pose: "curious", line: "Ready when you are." };
	if (path.startsWith("/semester")) return { page: { path, label: "Semester Planning" }, prompts: ["What SGPA do I need for my target CGPA?", "Which electives fit my goal?", "What are my exam dates?"], pose: "thinking", line: "Let’s check what fits your semester." };
	if (path === "/transcript") return { page: { path, label: "Transcript" }, prompts: ["What SGPA do I need for my target CGPA?", "How are my backlogs affecting my plan?", "Which electives fit my goal?"], pose: "thinking", line: "Let’s look at your transcript." };
	if (path.startsWith("/profile")) return { page: { path, label: "Profile" }, prompts: ["What SGPA do I need for my target CGPA?", "Which electives fit my goal?", "How are my backlogs affecting my plan?"], pose: "thinking", line: "Let’s check what fits your semester." };
	return { page: undefined, prompts: general, pose: "welcoming", line: "Ready when you are." };
}

