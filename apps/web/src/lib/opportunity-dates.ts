/**
 * Date arithmetic for the Window timeline, ported from the template (lib/opportunities/radar.ts). Dates are
 * YYYY-MM-DD strings read as UTC, so a day never shifts with the viewer's time zone.
 */
import type { OpportunityWindow } from "@/lib/opportunities";

const DAY = 86_400_000;
const asDate = (date: string) => new Date(`${date}T00:00:00Z`);
const iso = (date: Date) => date.toISOString().slice(0, 10);

export const today = () => iso(new Date());
export const daysBetween = (from: string, to: string) => (asDate(to).getTime() - asDate(from).getTime()) / DAY;
export const addDays = (date: string, days: number) => iso(new Date(asDate(date).getTime() + days * DAY));
export const monthStart = (date: string, offset = 0) => {
	const d = asDate(date);
	return iso(new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + offset, 1)));
};
export const dateLabel = (date: string, options: Intl.DateTimeFormatOptions = { day: "numeric", month: "short" }) =>
	asDate(date).toLocaleDateString("en-GB", { ...options, timeZone: "UTC" });
export const fullDate = (date: string) => dateLabel(date, { day: "numeric", month: "short", year: "numeric" });
export const laterDate = (a: string, b: string) => (a > b ? a : b);
export const earlierDate = (a: string, b: string) => (a < b ? a : b);

export interface Cycle {
	opens: string;
	closes: string;
	confidence: "confirmed" | "estimated" | "ongoing";
}

/**
 * The application windows around `from`: one rolling window for year-round items, none for announced ones, and for
 * annual ones the typical months of five years (last year to three years ahead), using confirmed dates where known.
 */
export function cyclesFor(window: OpportunityWindow, from: string): Cycle[] {
	if (window.kind === "announced") return [];
	if (window.kind === "ongoing") return [{ opens: from, closes: addDays(from, 55), confidence: "ongoing" }];
	if (!window.months) return window.confirmed ? [{ opens: window.confirmed.opens, closes: window.confirmed.closes, confidence: "confirmed" }] : [];
	const [openMonth, closeMonth] = window.months;
	const year = Number(from.slice(0, 4));
	return Array.from({ length: 5 }, (_, i): Cycle => {
		const y = year - 1 + i;
		if (window.confirmed?.opens.startsWith(`${y}-`)) return { opens: window.confirmed.opens, closes: window.confirmed.closes, confidence: "confirmed" };
		const opens = iso(new Date(Date.UTC(y, openMonth - 1, 1)));
		const closes = iso(new Date(Date.UTC(y + Number(closeMonth < openMonth), closeMonth, 0)));
		return { opens, closes, confidence: "estimated" };
	});
}

/** One cycle in words: "23 Aug – 1 Oct 2027", "Mar 2027 – Apr 2027 (typical)", or the item's own note */
export function cycleLabel(window: OpportunityWindow, cycle?: Cycle): string {
	if (window.kind === "announced") return window.note ?? "Dates to be announced";
	if (window.kind === "ongoing") return "Open year-round";
	if (cycle?.confidence === "confirmed") return `${dateLabel(cycle.opens)} – ${fullDate(cycle.closes)}`;
	if (!cycle) return "Next cycle to be announced";
	const format: Intl.DateTimeFormatOptions = { month: "short", year: "numeric" };
	const start = dateLabel(cycle.opens, format);
	const end = dateLabel(cycle.closes, format);
	return `${start === end ? start : `${start} – ${end}`} (typical)`;
}
