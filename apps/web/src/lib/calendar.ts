/** The Calendar (routes/calendar.py, docs/fork-redesign Phase 5). Times are minutes after midnight. */
import { request } from "@/lib/api";

export interface ClassBlock {
	course_id: string;
	title: string;
	day: string;
	start: number;
	end: number;
	kind: "lecture" | "tutorial" | "lab" | string;
}

export interface RoadmapEntry {
	id: string;
	title: string;
	minutes: number;
	kind: string; // goal, one_shot, extra (a test), semester (course self-study)
	category: string;
	done: boolean;
	route: string;
	check: boolean;
}

export interface CalendarItem {
	id: number;
	kind: "event" | "task";
	title: string;
	date: string;
	all_day: boolean;
	start: number | null;
	minutes: number | null;
	done: boolean;
	notes: string;
}

/** A Study Together call of one of the student's circles (routes/calendar.py, docs/community/circle-video-calls.md) */
export interface CircleCall {
	id: number;
	circle_id: number;
	circle: string;
	color: number;
	title: string;
	start: number;
	minutes: number;
	status: "upcoming" | "open" | "live" | "ended" | "cancelled";
}

export interface CalendarDay {
	date: string;
	classes: ClassBlock[];
	academic: { title: string; kind: "exam" | "break" | "term" }[];
	roadmap: RoadmapEntry[];
	items: CalendarItem[];
	circle_sessions: CircleCall[];
}

export interface CalendarView {
	today: string;
	routine: { bedtime: number; wake: number };
	weekly_classes: number;
	timetable_placeholder: boolean;
	days: CalendarDay[];
}

export type ItemDraft = Omit<CalendarItem, "id" | "done">;

export const calendarApi = {
	range: (start?: string, end?: string) => request<CalendarView>(`/api/me/calendar${start && end ? `?start=${start}&end=${end}` : ""}`),
	add: (item: ItemDraft) => request<CalendarItem>("/api/me/calendar/items", { method: "POST", body: item }),
	edit: (id: number, item: ItemDraft) => request<CalendarItem>(`/api/me/calendar/items/${id}`, { method: "PUT", body: item }),
	tick: (id: number, done: boolean) => request<CalendarItem>(`/api/me/calendar/items/${id}/done`, { method: "POST", body: { done } }),
	remove: (id: number) => request<void>(`/api/me/calendar/items/${id}`, { method: "DELETE" }),
	routine: (bedtime: number, wake: number) => request<{ bedtime: number; wake: number }>("/api/me/calendar/routine", { method: "PUT", body: { bedtime, wake } }),
};

// ── dates (plain YYYY-MM-DD days, read as local days) ──
const day = (key: string) => new Date(`${key}T00:00:00`);
export const keyOf = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
export const addDays = (key: string, n: number) => {
	const d = day(key);
	d.setDate(d.getDate() + n);
	return keyOf(d);
};
export const addMonths = (key: string, n: number) => {
	const d = day(key);
	d.setDate(1);
	d.setMonth(d.getMonth() + n);
	return keyOf(d);
};
/** Monday to Sunday of the week a day falls in */
export const weekOf = (key: string) => {
	const d = day(key);
	const monday = addDays(key, -((d.getDay() + 6) % 7));
	return Array.from({ length: 7 }, (_, i) => addDays(monday, i));
};
export const weekdayName = (key: string, style: "short" | "long" = "short") => day(key).toLocaleDateString("en-GB", { weekday: style });
export const format = (key: string, options: Intl.DateTimeFormatOptions) => day(key).toLocaleDateString("en-GB", options);
/** 540 → "9:00 am" (the template's clock) */
export function clock(minutes: number): string {
	const m = ((minutes % 1440) + 1440) % 1440;
	const h = Math.floor(m / 60);
	return `${h % 12 || 12}:${String(m % 60).padStart(2, "0")} ${h < 12 ? "am" : "pm"}`;
}
export const timeField = (minutes: number) => `${String(Math.floor(minutes / 60)).padStart(2, "0")}:${String(minutes % 60).padStart(2, "0")}`;
export const fromTimeField = (value: string) => {
	const [h, m] = value.split(":").map(Number);
	return h * 60 + m;
};
