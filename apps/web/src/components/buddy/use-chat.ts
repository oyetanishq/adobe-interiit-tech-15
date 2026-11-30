/** My Buddy's conversation state and the page-aware helpers, shared by the page and the drawer (./chat.tsx). */
import { useCallback, useEffect, useRef, useState } from "react";
import type { Pose } from "@/lib/buddy";
import { learnApi, streamChat, type ChatMessage, type ChatPage, type ChatSession, type Proposal } from "@/lib/learn";

export type Item = { key: string; role: "user" | "assistant"; content: string; proposals: Proposal[] };
export type ReplyStatus =
	| { phase: "working" | "composing" }
	| { phase: "searching" | "weaving"; detail: string };

const THINKING: ReplyStatus = { phase: "working" };
const WRITING: ReplyStatus = { phase: "composing" };

const TOOL_LABEL: Record<string, string> = {
	get_plan: "Reading your roadmap…",
	get_mastery: "Checking your skills…",
	explain_module: "Looking up the module…",
	find_topic: "Finding the topic…",
	list_goals: "Listing goals…",
	list_electives: "Listing electives…",
	get_record: "Reading your academic record…",
	get_term_courses: "Checking your semester courses…",
	get_course: "Looking up the course…",
	get_calendar: "Checking your calendar…",
	get_progress: "Reviewing your recent progress…",
	cpi_what_if: "Checking your CPI target…",
	memory_search: "Remembering…",
	memory_read: "Remembering…",
	memory_list: "Remembering…",
};

function fromMessages(messages: ChatMessage[]): Item[] {
	const out: Item[] = [];
	for (const m of messages) {
		const prev = out[out.length - 1];
		// one reply can carry several change previews, stored as extra rows with no text
		if (m.role === "assistant" && !m.content && prev?.role === "assistant") {
			if (m.proposal) prev.proposals.push(m.proposal);
			continue;
		}
		out.push({ key: String(m.id), role: m.role, content: m.content, proposals: m.proposal ? [m.proposal] : [] });
	}
	return out;
}

/** The current conversation, the past ones, and the actions on them */
export function useBuddyChat(page?: ChatPage) {
	const [items, setItems] = useState<Item[]>([]);
	const [sessions, setSessions] = useState<ChatSession[]>([]);
	const [sessionId, setSessionId] = useState<number | null>(null);
	const [enabled, setEnabled] = useState(true);
	const [loaded, setLoaded] = useState(false);
	const [switching, setSwitching] = useState(false);
	const [status, setStatus] = useState<ReplyStatus | null>(null);
	const [error, setError] = useState<string | null>(null);
	const seq = useRef(0);
	const mounted = useRef(false);
	const activeTurn = useRef<AbortController | null>(null);
	const busy = status !== null;
	const ready = loaded && enabled && !switching;

	const load = useCallback((signal?: AbortSignal) => {
		void learnApi.chat().then(
			(c) => {
				if (signal?.aborted || !mounted.current) return;
				setItems(fromMessages(c.messages));
				setSessions(c.sessions);
				setSessionId(c.session_id);
				setEnabled(c.enabled);
				setLoaded(true);
			},
			(e: Error) => {
				if (!signal?.aborted && mounted.current) setError(e.message);
			},
		);
	}, []);

	useEffect(() => {
		mounted.current = true;
		const initialLoad = new AbortController();
		load(initialLoad.signal);
		return () => {
			mounted.current = false;
			initialLoad.abort();
			activeTurn.current?.abort();
			activeTurn.current = null;
		};
	}, [load]);

	const refreshSessions = () => {
		void learnApi.chat().then((c) => {
			if (mounted.current) setSessions(c.sessions);
		}, () => undefined);
	};

	const send = async (message: string) => {
		if (!message.trim() || !ready || activeTurn.current) return;
		const turn = new AbortController();
		activeTurn.current = turn;
		setError(null);
		setStatus(THINKING);
		const n = ++seq.current;
		const reply: Item = { key: `a-new-${n}`, role: "assistant", content: "", proposals: [] };
		setItems((xs) => [...xs, { key: `u-new-${n}`, role: "user", content: message, proposals: [] }, reply]);
		const patch = (fn: (r: Item) => Item) => setItems((xs) => xs.map((x) => (x.key === reply.key ? fn(x) : x)));
		try {
			await streamChat(
				message,
				(ev) => {
					if (turn.signal.aborted) return;
					if (ev.type === "text") {
						if (ev.data.trim()) setStatus(WRITING);
						patch((r) => ({ ...r, content: r.content + ev.data }));
					} else if (ev.type === "tool") {
						const detail = TOOL_LABEL[ev.data];
						setStatus(detail ? { phase: "searching", detail } : { phase: "weaving", detail: "Preparing a preview…" });
					} else if (ev.type === "proposal") {
						patch((r) => ({ ...r, proposals: [...r.proposals, ev.data] }));
						setStatus(WRITING);
					} else if (ev.type === "error") {
						setError(ev.data);
					}
				},
				page?.label ? page : undefined,
				turn.signal,
			);
		} catch (e) {
			if (!turn.signal.aborted) setError(e instanceof Error ? e.message : "Your buddy couldn’t answer.");
		} finally {
			if (!turn.signal.aborted) {
				activeTurn.current = null;
				setItems((xs) => xs.filter((item) => item.key !== reply.key || item.content.trim() || item.proposals.length));
				setStatus(null);
				refreshSessions();
			}
		}
	};

	/** Reopen a conversation or save the current one and start fresh. */
	const selectConversation = async (id?: number) => {
		if (!loaded || activeTurn.current || switching) return;
		setSwitching(true);
		setError(null);
		try {
			const r = id === undefined ? { ...(await learnApi.newChat()), messages: [] } : await learnApi.openChat(id);
			if (!mounted.current) return;
			setSessionId(r.session_id);
			setItems(fromMessages(r.messages));
			refreshSessions();
		} catch (e) {
			if (mounted.current) setError(e instanceof Error ? e.message : "Couldn’t open your conversation.");
		} finally {
			if (mounted.current) setSwitching(false);
		}
	};

	const retryLoad = () => {
		setError(null);
		load();
	};

	return { items, sessions, sessionId, enabled, loaded, busy, ready, switching, status, error, send, fresh: () => selectConversation(), reopen: selectConversation, retryLoad };
}
export type BuddyChat = ReturnType<typeof useBuddyChat>;

/** The page the buddy is opened from: its name, suggested questions and the buddy's pose (buddy-guidance.js) */
export function pageFor(path: string): { page: ChatPage | undefined; prompts: string[]; pose: Pose; line: string } {
	const general = ["What should I learn next?", "Help me plan a lighter week", "Can I finish my goal earlier?"];
	const quiz = path.match(/^\/practice\/quiz\/([^/?]+)/);
	const task = path.match(/^\/practice\/q\/([^/?]+)/);
	if (path === "/" || path === "")
		return { page: { path: "/", label: "Dashboard" }, prompts: ["What should I do today?", "Help me plan a lighter week", "How am I doing this week?"], pose: "welcoming", line: "Ready when you are." };
	if (path === "/calendar") return { page: { path, label: "Calendar" }, prompts: ["Help me plan a lighter week", "Make more room for revision"], pose: "thinking", line: "What would you like to change?" };
	if (path === "/semester" || path.startsWith("/semester/")) {
		const coursePage = path.includes("/course/");
		const label = coursePage ? "Course details" : path.endsWith("/preferences") ? "Semester preferences" : "Semester Planning";
		return { page: { path, label }, prompts: ["Which electives fit my goal?", "Help me compare my elective options", "How might an overload affect my week?"], pose: "thinking", line: "Let’s see what fits your semester." };
	}
	if (path.startsWith("/journey")) return { page: { path, label: "My Journey" }, prompts: ["What should I learn next?", "Why is this first on my roadmap?", "I already know this topic"], pose: "exploring", line: "Here’s a place to start." };
	if (path.startsWith("/mastery")) return { page: { path, label: "My Growth" }, prompts: ["What skills should I work on?", "How close am I to my goal?", "Which topic is weakest?"], pose: "thinking", line: "Let’s check the details." };
	if (quiz) return { page: { path, label: "Practice quiz", activity: decodeURIComponent(quiz[1]) }, prompts: ["How did I do in my practice?", "Help me revise the tricky part", "I already know this topic"], pose: "focused", line: "One question at a time." };
	if (task) return { page: { path, label: "Hands-on task", activity: decodeURIComponent(task[1]) }, prompts: ["Explain this task", "Help me get started", "Why did my answer fail?"], pose: "explaining", line: "Let’s work through a small example." };
	if (path.startsWith("/playground")) return { page: { path, label: "Playground" }, prompts: ["Explain this error", "What should I try next?", "Give me a small exercise"], pose: "curious", line: "Ready when you are." };
	if (path.startsWith("/profile")) return { page: { path, label: "Profile" }, prompts: ["What SPI do I need for my target CPI?", "Which electives fit my goal?", "How are my backlogs affecting my plan?"], pose: "thinking", line: "Let’s check what fits your semester." };
	return { page: undefined, prompts: general, pose: "welcoming", line: "Ready when you are." };
}

