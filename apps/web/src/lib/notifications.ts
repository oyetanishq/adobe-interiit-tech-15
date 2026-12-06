/** The bell: what the buddy said first (docs/community/proactive-buddy.md, api/routes/notifications.py). */
import { request } from "@/lib/api";
import type { Proposal } from "@/lib/learn";

export type Voice = "quiet" | "normal" | "chatty";

export interface BuddyChip {
	id: string;
	label: string;
	opens_chat: boolean;
}

export interface BuddyNotification {
	id: number;
	family: "calendar" | "goal" | "missed" | "mood" | "stuck" | "recheck" | "win" | "mcp" | "record" | "data";
	kind: "nudge" | "question" | "suggestion";
	body: string;
	chips: BuddyChip[];
	href: string | null;
	status: "unread" | "read" | "answered" | "dismissed";
	answer: string | null;
	created_at: string;
	proposal: Proposal | null;
}

export interface Inbox {
	items: BuddyNotification[];
	unread: number;
	voice: Voice;
	data_version: number; // moves when an admin's edit was re-processed (lib/data-version.ts)
	last_change: string | null; // that edit, in words
}

export const VOICES: { id: Voice; label: string; hint: string }[] = [
	{ id: "quiet", label: "Quiet", hint: "1 a day" },
	{ id: "normal", label: "Normal", hint: "up to 3 a day" },
	{ id: "chatty", label: "Chatty", hint: "up to 5 a day" },
];

/** Sent on window when the student changes the buddy's voice, so the bell and Profile agree. */
export const VOICE_CHANGED = "buddy-voice-changed";

export const notificationsApi = {
	list: () => request<Inbox>("/api/me/notifications"),
	readAll: () => request<{ status: string }>("/api/me/notifications/read", { method: "POST" }),
	dismiss: (id: number) => request<{ status: string }>(`/api/me/notifications/${id}/dismiss`, { method: "POST" }),
	answer: (id: number, chip: string) => request<BuddyNotification>(`/api/me/notifications/${id}/answer`, { method: "POST", body: { chip } }),
	replyInChat: (id: number) => request<{ session_id: number }>(`/api/me/notifications/${id}/chat`, { method: "POST" }),
	setVoice: (voice: Voice) => request<{ voice: Voice }>("/api/me/notifications/voice", { method: "PUT", body: { voice } }),
	checkNow: () => request<{ made: number }>("/api/me/notifications/check", { method: "POST" }),
};
