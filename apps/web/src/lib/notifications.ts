import { clock, type CalendarDay, type CalendarItem, type RoadmapEntry } from "@/lib/calendar";
import { classDoneKey, eventDoneKey } from "@/lib/calendar-done";

export type ReminderKind = "class" | "task" | "event";

export interface TimedReminder {
	key: string;
	doneKey?: string;
	kind: ReminderKind;
	title: string;
	subtitle: string;
	start: number;
	end: number;
	item?: CalendarItem;
}

export interface LiveAlert {
	id: string;
	doneKey?: string;
	heading: string;
	title: string;
	time: string;
	kind: ReminderKind;
	date: string;
	item?: CalendarItem;
}

export function currentMinutes(now = new Date()): number {
	return now.getHours() * 60 + now.getMinutes();
}

export function extractTimedReminders(today: string, day: CalendarDay | undefined, doneSet?: Set<string>): TimedReminder[] {
	if (!day) return [];
	const out: TimedReminder[] = [];
	for (const c of day.classes) {
		const doneKey = classDoneKey(today, c);
		if (doneSet?.has(doneKey)) continue;
		out.push({
			key: doneKey,
			doneKey,
			kind: "class",
			title: c.title,
			subtitle: `${c.course_id} · ${c.kind}`,
			start: c.start,
			end: c.end,
		});
	}
	for (const item of day.items) {
		if (item.all_day || item.start === null || item.minutes === null) continue;
		if (item.kind === "task" && item.done) continue;
		const doneKey = item.kind === "event" ? eventDoneKey(item.id) : undefined;
		if (doneKey && doneSet?.has(doneKey)) continue;
		out.push({
			key: `${item.kind}:${today}:${item.id}:${item.start}`,
			doneKey,
			kind: item.kind,
			title: item.title,
			subtitle: item.kind === "task" ? "Scheduled task" : "Scheduled event",
			start: item.start,
			end: item.start + item.minutes,
			item: item.kind === "task" ? item : undefined,
		});
	}
	return out.sort((a, b) => a.start - b.start || a.end - b.end);
}

export function pendingRoadmapTasks(day: CalendarDay | undefined): RoadmapEntry[] {
	if (!day) return [];
	return day.roadmap.filter((entry) => !entry.done);
}

export function reminderStatus(r: TimedReminder, nowMin: number): { label: string; state: "now" | "soon" | "upcoming" | "past" } {
	if (nowMin >= r.start && nowMin < r.end) return { label: "Now", state: "now" };
	const diff = r.start - nowMin;
	if (diff > 0 && diff <= 10) return { label: `In ${diff}m`, state: "soon" };
	if (diff > 10 && diff <= 60) return { label: `In ${diff}m`, state: "upcoming" };
	if (diff > 60) return { label: clock(r.start), state: "upcoming" };
	return { label: "Earlier", state: "past" };
}

export function timeRangeLabel(start: number, end: number): string {
	return `${clock(start)} – ${clock(end)}`;
}

const STORAGE_PREFIX = "lb_notified:";

export function loadNotifiedKeys(userId: number): Set<string> {
	try {
		const raw = sessionStorage.getItem(`${STORAGE_PREFIX}${userId}`);
		if (!raw) return new Set();
		const parsed = JSON.parse(raw);
		return Array.isArray(parsed) ? new Set(parsed.filter((v): v is string => typeof v === "string")) : new Set();
	} catch {
		return new Set();
	}
}

export function saveNotifiedKeys(userId: number, keys: Set<string>): void {
	try {
		sessionStorage.setItem(`${STORAGE_PREFIX}${userId}`, JSON.stringify([...keys].slice(-200)));
	} catch {
		// ignore storage errors
	}
}
