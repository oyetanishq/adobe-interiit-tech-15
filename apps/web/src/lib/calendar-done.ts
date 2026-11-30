import type { ClassBlock } from "./calendar";

const PREFIX = "lb_calendar_done:";

export const classDoneKey = (date: string, cls: Pick<ClassBlock, "course_id" | "start">) =>
	`class:${date}:${cls.course_id}:${cls.start}`;

export const eventDoneKey = (id: number) => `event:${id}`;

export function loadCalendarDone(userId?: number): Set<string> {
	if (!userId) return new Set();
	try {
		const raw = localStorage.getItem(`${PREFIX}${userId}`);
		if (!raw) return new Set();
		const parsed = JSON.parse(raw);
		return Array.isArray(parsed) ? new Set(parsed.filter((v): v is string => typeof v === "string")) : new Set();
	} catch {
		return new Set();
	}
}

export function saveCalendarDone(userId: number | undefined, set: Set<string>): void {
	if (!userId) return;
	try {
		localStorage.setItem(`${PREFIX}${userId}`, JSON.stringify([...set].slice(-500)));
	} catch {
		// ignore storage quota errors
	}
}

export function toggleCalendarDone(userId: number | undefined, key: string): { next: Set<string>; done: boolean } {
	const next = loadCalendarDone(userId);
	const done = !next.has(key);
	if (done) next.add(key);
	else next.delete(key);
	saveCalendarDone(userId, next);
	return { next, done };
}
