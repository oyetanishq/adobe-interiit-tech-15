/**
 * Study Together: a circle's scheduled video calls (routes/circle_calls.py, docs/community/circle-video-calls.md).
 * Types, API calls, and the small time helpers the session cards and the call page share.
 */
import { BASE_URL, request } from "@/lib/api";
import type { Person } from "@/lib/circles";

export type SessionStatus = "upcoming" | "open" | "live" | "ended" | "cancelled";

export interface CallSession {
	id: number;
	circle_id: number;
	title: string;
	agenda: string;
	starts_at: string;
	ends_at: string;
	minutes: number;
	opens_at: string;
	closes_at: string;
	status: SessionStatus;
	transcript_on: boolean;
	created_by: Person | null;
	can_edit: boolean;
	in_call: Person[];
	started_at: string | null;
	ended_at: string | null;
	summary_state: SummaryState | null;
}

export type SummaryState = "running" | "done" | "failed" | "skipped";

export interface ActionItem {
	index: number;
	who: number | null;
	who_name: string | null;
	what: string;
	due: string | null;
	added: boolean;
}

export interface SessionDetail extends CallSession {
	people: (Person & { seconds: number; transcribed: boolean })[];
	summary: {
		state: SummaryState;
		note: string;
		summary_md: string;
		decisions: string[];
		action_items: ActionItem[];
		topics: { key: string; label: string }[];
		transcribed: number;
		attended: number;
	} | null;
	transcript: { ms: number; at: string; who: string; user_id: number | null; text: string; chat: boolean }[];
}

export interface JoinInfo {
	url: string;
	token: string;
	room: string;
	server_time: string;
	started_at: string;
	ends_at: string;
	closes_at: string;
	me: Person;
	transcribe: boolean;
	transcript_on: boolean;
	can_end: boolean;
	blocked: number[];
	session: CallSession;
}

export interface ChatMessage {
	id: number;
	author: Person | null;
	body: string;
	sent_at: string;
}

export interface Segment {
	seq: number;
	start_ms: number;
	end_ms: number;
	text: string;
}

export type SessionDraft = { title: string; agenda: string; starts_at: string; minutes: number; transcript_on: boolean };

const base = (cid: number, sid?: number) => `/api/circles/${cid}/sessions${sid ? `/${sid}` : ""}`;

export const callsApi = {
	list: (cid: number) => request<{ sessions: CallSession[]; calls_enabled: boolean; server_time: string }>(base(cid)),
	get: (cid: number, sid: number) => request<SessionDetail>(base(cid, sid)),
	create: (cid: number, d: SessionDraft) => request<CallSession>(base(cid), { method: "POST", body: d }),
	edit: (cid: number, sid: number, d: SessionDraft) => request<CallSession>(base(cid, sid), { method: "PATCH", body: d }),
	cancel: (cid: number, sid: number) => request<void>(base(cid, sid), { method: "DELETE" }),
	token: (cid: number, sid: number, transcribe: boolean) => request<JoinInfo>(`${base(cid, sid)}/token`, { method: "POST", body: { transcribe } }),
	consent: (cid: number, sid: number, transcribe: boolean) => request<{ transcribe: boolean }>(`${base(cid, sid)}/consent`, { method: "POST", body: { transcribe } }),
	end: (cid: number, sid: number) => request<void>(`${base(cid, sid)}/end`, { method: "POST" }),
	messages: (cid: number, sid: number) => request<ChatMessage[]>(`${base(cid, sid)}/messages`),
	send: (cid: number, sid: number, body: string) => request<ChatMessage>(`${base(cid, sid)}/messages`, { method: "POST", body: { body } }),
	segments: (cid: number, sid: number, segments: Segment[]) => request<{ saved: number }>(`${base(cid, sid)}/segments`, { method: "POST", body: { segments } }),
	retrySummary: (cid: number, sid: number) => request<{ state: string }>(`${base(cid, sid)}/summary`, { method: "POST" }),
	addAction: (cid: number, sid: number, index: number) => request<{ calendar_item_id: number; date: string }>(`${base(cid, sid)}/actions/${index}/calendar`, { method: "POST" }),
	deleteTranscript: (cid: number, sid: number) => request<void>(`${base(cid, sid)}/transcript`, { method: "DELETE" }),
};

/** Send the last transcript lines while the page is closing: a keepalive request outlives the page. */
export function sendSegmentsOnExit(cid: number, sid: number, segments: Segment[]) {
	if (!segments.length) return;
	void fetch(`${BASE_URL}${base(cid, sid)}/segments`, {
		method: "POST",
		credentials: "include",
		keepalive: true,
		headers: { "Content-Type": "application/json" },
		body: JSON.stringify({ segments }),
	}).catch(() => {});
}

export const callPath = (cid: number, sid: number) => `/study-circles/${cid}/call/${sid}`;

/** "in 2h 10m", "in 4m", "now", from milliseconds until the time. */
export function untilText(ms: number): string {
	if (ms <= 30_000) return "now";
	const m = Math.round(ms / 60_000);
	if (m < 60) return `in ${m}m`;
	const h = Math.floor(m / 60);
	if (h < 48) return `in ${h}h${m % 60 ? ` ${m % 60}m` : ""}`;
	return `in ${Math.round(h / 24)} days`;
}

/** "Thu 4 Dec · 18:30 – 19:30" in the viewer's own timezone. */
export function whenText(s: Pick<CallSession, "starts_at" | "ends_at">): string {
	const a = new Date(s.starts_at);
	const b = new Date(s.ends_at);
	const day = a.toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short" });
	const t = (d: Date) => d.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" });
	return `${day} · ${t(a)} – ${t(b)}`;
}

/** "1:05:09" or "05:09", for timers. */
export function clockText(ms: number): string {
	const s = Math.max(0, Math.floor(ms / 1000));
	const h = Math.floor(s / 3600);
	const mm = String(Math.floor((s % 3600) / 60)).padStart(2, "0");
	const ss = String(s % 60).padStart(2, "0");
	return h ? `${h}:${mm}:${ss}` : `${mm}:${ss}`;
}

/** A datetime-local input's value ("2026-12-04T18:30") for a Date, in local time; and back to an ISO string with the offset. */
export function toLocalInput(d: Date): string {
	const p = (n: number) => String(n).padStart(2, "0");
	return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
}
export const fromLocalInput = (v: string) => new Date(v).toISOString();
