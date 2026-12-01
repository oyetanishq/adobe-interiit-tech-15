import { useEffect } from "react";

/**
 * Active time, measured in the browser (strategy B7, B11).
 *
 * Activity clock: time an activity is open (its drawer or check) with the tab visible. Time between two
 * interactions counts when the gap is 5 minutes or less; a longer gap is idle and counts not at all. Hidden-tab
 * time never counts. The total is kept per activity in localStorage, so several sittings add up, and is sent as
 * `spent_minutes` when the activity is finished (the server caps it to 1–180 minutes), then cleared.
 *
 * Question clock: when a set of questions was shown, for `response_ms` (the rapid-guess rule in api/answers.py).
 */

const IDLE_MS = 5 * 60 * 1000;
const THROTTLE_MS = 5000;
const STORE = "kibo.active-time";
const EVENTS = ["pointerdown", "pointermove", "keydown", "wheel", "scroll", "touchstart", "focus"] as const;

type Clock = { ms: number; last: number | null }; // last: the latest interaction while visible, or null
const running = new Map<string, Clock>();
let installed = false;
let lastSeen = 0;

function read(): Record<string, number> {
	try {
		const raw = JSON.parse(localStorage.getItem(STORE) ?? "{}") as unknown;
		return raw && typeof raw === "object" ? (raw as Record<string, number>) : {};
	} catch {
		return {};
	}
}

function write(key: string, ms: number | null) {
	try {
		const all = read();
		if (ms === null) delete all[key];
		else all[key] = Math.round(ms);
		localStorage.setItem(STORE, JSON.stringify(all));
	} catch {
		/* storage blocked: the clock still runs for this page */
	}
}

const visible = () => typeof document === "undefined" || document.visibilityState === "visible";

/** Add the time since the last interaction when it was not an idle gap, and move the mark to now */
function credit(key: string, c: Clock, now: number, keepMark = true) {
	if (c.last !== null && now - c.last <= IDLE_MS) c.ms += now - c.last;
	c.last = keepMark && visible() ? now : null;
	write(key, c.ms);
}

function onActivity() {
	const now = Date.now();
	if (now - lastSeen < THROTTLE_MS || !visible()) return;
	lastSeen = now;
	running.forEach((c, key) => credit(key, c, now));
}

function onVisibility() {
	const now = Date.now();
	running.forEach((c, key) => {
		if (visible()) c.last = now;
		else credit(key, c, now, false); // the time up to hiding counts, the hidden time does not
	});
}

function install() {
	if (installed || typeof window === "undefined") return;
	installed = true;
	for (const e of EVENTS) window.addEventListener(e, onActivity, { passive: true, capture: true });
	document.addEventListener("visibilitychange", onVisibility);
	window.addEventListener("pagehide", () => running.forEach((c, key) => credit(key, c, Date.now(), false)));
}

/** Start (or resume) an activity's clock */
export function startClock(key: string) {
	install();
	if (running.has(key)) return;
	running.set(key, { ms: read()[key] ?? 0, last: visible() ? Date.now() : null });
}

/** Pause it: the time so far is kept for the next sitting */
export function stopClock(key: string) {
	const c = running.get(key);
	if (!c) return;
	credit(key, c, Date.now(), false);
	running.delete(key);
}

/** Active milliseconds so far, this sitting included */
export function activeMs(key: string): number {
	const c = running.get(key);
	if (!c) return read()[key] ?? 0;
	const now = Date.now();
	return c.ms + (c.last !== null && visible() && now - c.last <= IDLE_MS ? now - c.last : 0);
}

/** Active minutes to send with a finish, or undefined when nothing was measured */
export function activeMinutes(key: string): number | undefined {
	const ms = activeMs(key);
	return ms >= 1000 ? Math.round(ms / 6000) / 10 : undefined;
}

/** After the finish was recorded: start from zero */
export function clearClock(key: string) {
	const c = running.get(key);
	if (c) {
		c.ms = 0;
		c.last = visible() ? Date.now() : null;
	}
	write(key, null);
}

/** Run an activity's clock while this component shows it (null: no activity open) */
export function useActiveClock(key: string | null) {
	useEffect(() => {
		if (!key) return;
		startClock(key);
		return () => stopClock(key);
	}, [key]);
}

// ---------------------------------------------------------------- question timing

const shown = new Map<string, number>();

/** Questions under this key are on screen now */
export function questionsShown(key: string) {
	shown.set(key, performance.now());
}

/**
 * Response time per question for a form that shows several questions at once and sends them together: the time
 * from the questions being shown to the answers being sent, split evenly. Undefined when not stamped.
 */
export function splitResponseMs(key: string, count: number): number | undefined {
	const at = shown.get(key);
	if (at === undefined || count < 1) return undefined;
	return Math.round((performance.now() - at) / count);
}
