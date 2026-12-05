/**
 * Study Circles (routes/circles.py, docs/community/study-circles.md): types, API calls, and the live connection that keeps an
 * open circle up to date. Changes are always sent with the API; the socket only brings other people's changes in.
 */
import { useEffect, useRef, useState } from "react";
import { ApiError, BASE_URL, request } from "@/lib/api";

export type Goal = "academic" | "career" | "both" | "project";
export type Visibility = "open" | "private";
export type LinkKind = "notes" | "past_questions" | "revision" | "project" | "video" | "other";

export const GOALS: Record<Goal, string> = { career: "Career prep", academic: "Coursework", project: "Projects", both: "Coursework + career" };
export const LINK_KINDS: Record<LinkKind, string> = {
	notes: "Notes",
	past_questions: "Past questions",
	revision: "Revision sheet",
	project: "Project reference",
	video: "Video",
	other: "Other",
};

export interface Person {
	id: number;
	name: string;
	avatar: number | null;
	semester?: number | null;
}

export interface Member extends Person {
	role: "owner" | "member";
	joined_at: string;
}

export interface SkillItem {
	key: string;
	label: string;
	group: string;
	source?: "mastery" | "grade" | "you";
	detail?: string;
	hidden?: boolean;
}

export type Skills = { offer: SkillItem[]; need: SkillItem[] };

export interface CircleSummary {
	id: number;
	name: string;
	about: string;
	goal: Goal;
	size: number;
	visibility: Visibility;
	color: number;
	members: Member[];
	open_seats: number;
	my_role: "owner" | "member" | null;
	open_doubts: number;
	links: number;
	last_post: { author: string | null; body: string; doubt: boolean; created_at: string } | null;
	created_at: string;
}

export interface Reason {
	/** close: a member knows a topic close to one you need (related topics, docs/roadmap/shared-skills.md) */
	kind: "helps_you" | "you_help" | "close" | "semester";
	text: string;
}

export interface Discovered extends CircleSummary {
	match: { score: number; reasons: Reason[]; helps_you: number; you_help: number; close?: number };
	request: "pending" | "declined" | null;
}

export interface Home {
	circles: CircleSummary[];
	invites: { circle: CircleSummary; invited_by: string | null; expires_at: string }[];
	requests: { circle: CircleSummary; created_at: string }[];
}

export interface Pair {
	user_id: number;
	they_help: { key: string; label: string }[];
	you_help: { key: string; label: string }[];
	/** What you need that they know something close to: a weaker match, shown apart */
	they_know_close?: { key: string; label: string; via: string; via_label: string }[];
}

export interface CircleDetail extends Omit<CircleSummary, "members"> {
	members: (Member & { skills: Skills })[];
	pairs: Pair[];
	blocked: number[];
	me: number;
	requests?: (Person & { note: string; created_at: string })[];
	invites?: (Person & { expires_at: string })[];
}

export interface Post {
	id: number;
	parent_id: number | null;
	author: Person | null;
	body: string;
	doubt: boolean;
	topic: { key: string; label: string; group: string } | null;
	solved_at: string | null;
	solved_by: string | null;
	replies: number;
	last_reply_at: string | null;
	created_at: string;
	edited_at: string | null;
}

export interface Link {
	id: number;
	title: string;
	url: string;
	kind: LinkKind;
	note: string;
	topic: { key: string; label: string; group: string } | null;
	author: Person | null;
	created_at: string;
}

export type CircleDraft = { name: string; about: string; goal: Goal; size: number; visibility: Visibility };

const base = (id: number) => `/api/circles/${id}`;

export const circlesApi = {
	home: () => request<Home>("/api/circles"),
	discover: (goal?: Goal) => request<Discovered[]>(`/api/circles/discover${goal ? `?goal=${goal}` : ""}`),
	create: (d: CircleDraft) => request<CircleSummary>("/api/circles", { method: "POST", body: d }),
	get: (id: number) => request<CircleDetail>(base(id)),
	edit: (id: number, d: Partial<CircleDraft>) => request<CircleSummary>(base(id), { method: "PATCH", body: d }),
	remove: (id: number) => request<void>(base(id), { method: "DELETE" }),
	leave: (id: number) => request<void>(`${base(id)}/leave`, { method: "POST" }),
	removeMember: (id: number, uid: number) => request<void>(`${base(id)}/members/${uid}`, { method: "DELETE" }),
	ask: (id: number, note: string) => request<void>(`${base(id)}/requests`, { method: "POST", body: { note } }),
	withdraw: (id: number) => request<void>(`${base(id)}/requests`, { method: "DELETE" }),
	answerRequest: (id: number, uid: number, accept: boolean) => request<void>(`${base(id)}/requests/${uid}`, { method: "POST", body: { accept } }),
	people: (id: number, q: string) => request<Person[]>(`${base(id)}/people?q=${encodeURIComponent(q)}`),
	invite: (id: number, uid: number) => request<void>(`${base(id)}/invites`, { method: "POST", body: { user_id: uid } }),
	cancelInvite: (id: number, uid: number) => request<void>(`${base(id)}/invites/${uid}`, { method: "DELETE" }),
	answerInvite: (id: number, accept: boolean) => request<void>(`${base(id)}/invite`, { method: "POST", body: { accept } }),
	feed: (id: number, show: "all" | "open" | "solved" = "all", before?: number) =>
		request<{ posts: Post[]; more: boolean }>(`${base(id)}/posts?show=${show}${before ? `&before=${before}` : ""}`),
	thread: (id: number, pid: number) => request<{ post: Post; replies: Post[] }>(`${base(id)}/posts/${pid}`),
	send: (id: number, body: string, doubt: boolean, topic: string | null) => request<Post>(`${base(id)}/posts`, { method: "POST", body: { body, doubt, topic } }),
	reply: (id: number, pid: number, body: string) => request<Post>(`${base(id)}/posts/${pid}/replies`, { method: "POST", body: { body } }),
	changePost: (id: number, pid: number, change: { doubt?: boolean; solved?: boolean; topic?: string | null }) =>
		request<Post>(`${base(id)}/posts/${pid}`, { method: "PATCH", body: change }),
	deletePost: (id: number, pid: number) => request<void>(`${base(id)}/posts/${pid}`, { method: "DELETE" }),
	links: (id: number) => request<Link[]>(`${base(id)}/links`),
	addLink: (id: number, l: { title: string; url: string; kind: LinkKind; note: string; topic: string | null }) => request<Link>(`${base(id)}/links`, { method: "POST", body: l }),
	removeLink: (id: number, lid: number) => request<void>(`${base(id)}/links/${lid}`, { method: "DELETE" }),
	mySkills: () => request<{ skills: Skills; catalogue: SkillItem[] }>("/api/circles/me/skills"),
	changeSkill: (key: string, side: "offer" | "need", action: "add" | "hide" | "reset") =>
		request<{ skills: Skills }>("/api/circles/me/skills", { method: "PUT", body: { key, side, action } }),
	block: (id: number, uid: number) => request<{ blocked: boolean }>(`${base(id)}/members/${uid}/block`, { method: "POST" }),
	report: (id: number, r: { member_id?: number; post_id?: number; note: string }) => request<void>(`${base(id)}/reports`, { method: "POST", body: r }),
};

export type LiveEvent =
	| { type: "post" | "post_update"; post: Post }
	| { type: "reply"; reply: Post; post: Post }
	| { type: "post_deleted"; id: number; parent_id: number | null; post?: Post }
	| { type: "members" | "requests" | "links" | "circle" | "removed" }
	| { type: "session"; id: number }; // a Study Together session changed: refetch the sessions

export type LiveState = "connecting" | "live" | "offline" | "closed";

/**
 * Keeps a websocket open to one circle and hands each event to `onEvent`. It reconnects after a drop (waiting a
 * little longer each time, up to 15 s) and calls `onReconnect` so the page can fetch what it missed. A 4403 close
 * means you're not in the circle (any more): it stops for good.
 */
export function useCircleLive(circleId: number, onEvent: (e: LiveEvent) => void, onReconnect: () => void): LiveState {
	const [state, setState] = useState<LiveState>("connecting");
	const handlers = useRef({ onEvent, onReconnect });
	useEffect(() => {
		handlers.current = { onEvent, onReconnect };
	});
	useEffect(() => {
		let ws: WebSocket | null = null;
		let stopped = false;
		let tries = 0;
		let retry: ReturnType<typeof setTimeout> | undefined;
		let ping: ReturnType<typeof setInterval> | undefined;
		// An empty BASE_URL means the api is behind this page's own address (deploy/ec2: Caddy sends /api to it)
		const base = BASE_URL ? BASE_URL.replace(/^http/, "ws") : `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}`;
		const url = `${base}/api/circles/${circleId}/live`;
		const open = () => {
			setState("connecting");
			ws = new WebSocket(url);
			ws.onopen = () => {
				if (tries > 0) handlers.current.onReconnect();
				tries = 0;
				setState("live");
				ping = setInterval(() => ws?.readyState === WebSocket.OPEN && ws.send("ping"), 25000);
			};
			ws.onmessage = (m) => {
				try {
					handlers.current.onEvent(JSON.parse(m.data as string) as LiveEvent);
				} catch {
					/* not an event */
				}
			};
			ws.onclose = (e) => {
				clearInterval(ping);
				if (stopped) return;
				if (e.code === 4403) {
					setState("closed");
					return;
				}
				setState("offline");
				tries += 1;
				retry = setTimeout(open, Math.min(15000, 1000 * 2 ** Math.min(tries, 4)));
			};
		};
		open();
		return () => {
			stopped = true;
			clearTimeout(retry);
			clearInterval(ping);
			ws?.close();
		};
	}, [circleId]);
	return state;
}

/** "now", "5m", "3h", "Yesterday", "Mon", or "12 Nov". */
export function ago(iso: string, now = Date.now()): string {
	const t = new Date(iso);
	const s = Math.max(0, (now - t.getTime()) / 1000);
	if (s < 60) return "now";
	if (s < 3600) return `${Math.floor(s / 60)}m`;
	if (s < 86400) return `${Math.floor(s / 3600)}h`;
	if (s < 2 * 86400) return "Yesterday";
	if (s < 7 * 86400) return t.toLocaleDateString(undefined, { weekday: "short" });
	return t.toLocaleDateString(undefined, { day: "numeric", month: "short" });
}

export function firstName(name: string | null | undefined): string {
	return (name ?? "Someone").split(/\s+/)[0];
}

/** Each circle's accent: a soft wash, the ring's line, and a deeper ink for small text. */
export const TONES = [
	{ wash: "light-dark(#e6f1fc, #1b2228)", line: "light-dark(#9cc7ee, #274763)", ink: "light-dark(#28567f, #80b1df)" }, // sky
	{ wash: "light-dark(#e8f3ec, #1c231e)", line: "light-dark(#9fcbb0, #2e4f3c)", ink: "light-dark(#2f6b4b, #76b390)" }, // sage
	{ wash: "light-dark(#f6ecdf, #272119)", line: "light-dark(#dfbb8f, #583f1c)", ink: "light-dark(#7a5126, #c89b6f)" }, // sand
	{ wash: "light-dark(#eeeaf8, #24212a)", line: "light-dark(#b9addf, #524671)", ink: "light-dark(#4f4386, #aca3ee)" }, // lilac
	{ wash: "light-dark(#fbe9ea, #291f20)", line: "light-dark(#e5a9ad, #6b393e)", ink: "light-dark(#8a3940, #e58b8e)" }, // rose
	{ wash: "light-dark(#e4f4f3, #192322)", line: "light-dark(#93cdc8, #204f4b)", ink: "light-dark(#24635e, #78b5af)" }, // teal
];

export const tone = (color: number) => TONES[((color % TONES.length) + TONES.length) % TONES.length];

/** An API error's message, or a general one. */
export const message = (e: unknown) => (e instanceof ApiError ? e.message : "Something went wrong. Try again.");
