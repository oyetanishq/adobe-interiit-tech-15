/**
 * Semester Planning's drafts on this device, ported from the template (lib/semester/storage.ts): one draft per term
 * (shortlist, hidden classes, preference order) and when the "next semester" pop-up may show again.
 */
import { useCallback, useMemo, useSyncExternalStore } from "react";
import type { Draft } from "./model";

type Saved = { drafts: Record<string, Draft>; remindAfter: number };
const EMPTY: Saved = { drafts: {}, remindAfter: 0 };
const CHANGE = "semester-plan-changed";
const keyFor = (userId: number) => `kibo:semester:v1:${userId}`;

function codes(value: unknown): value is string[] {
	return Array.isArray(value) && value.every((code) => typeof code === "string");
}

function decode(raw: string): Saved {
	try {
		const value = JSON.parse(raw) as Partial<Saved>;
		const drafts = Object.fromEntries(
			Object.entries(value?.drafts ?? {}).filter(
				([, draft]) =>
					draft &&
					codes(draft.shortlist) &&
					codes(draft.hidden) &&
					(draft.overloads === undefined || codes(draft.overloads)) &&
					draft.order &&
					typeof draft.order === "object" &&
					!Array.isArray(draft.order) &&
					Object.values(draft.order).every(codes) &&
					(!draft.locked ||
						(typeof draft.locked.at === "string" &&
							Number.isFinite(draft.locked.credits) &&
							Array.isArray(draft.locked.groups) &&
							draft.locked.groups.every((group) => group && typeof group.id === "string" && typeof group.name === "string" && codes(group.codes)))),
			),
		);
		return { drafts, remindAfter: typeof value?.remindAfter === "number" ? value.remindAfter : 0 };
	} catch {
		return EMPTY;
	}
}

export function useSemesterStore(userId: number) {
	const key = keyFor(userId);
	const subscribe = useCallback(
		(notify: () => void) => {
			const byDevice = (event: StorageEvent) => {
				if (event.key === key || event.key === null) notify();
			};
			window.addEventListener("storage", byDevice);
			window.addEventListener(CHANGE, notify);
			return () => {
				window.removeEventListener("storage", byDevice);
				window.removeEventListener(CHANGE, notify);
			};
		},
		[key],
	);
	const snapshot = useCallback(() => {
		try {
			return localStorage.getItem(key) ?? "";
		} catch {
			return "";
		}
	}, [key]);
	const raw = useSyncExternalStore(subscribe, snapshot, () => "");
	const stored = useMemo(() => decode(raw), [raw]);
	const write = useCallback(
		(change: (saved: Saved) => Saved) => {
			try {
				const previous = decode(localStorage.getItem(key) ?? "");
				const next = change(previous);
				if (next === previous) return "unchanged";
				localStorage.setItem(key, JSON.stringify(next));
				window.dispatchEvent(new Event(CHANGE));
				return "saved";
			} catch {
				return "failed";
			}
		},
		[key],
	);
	const update = (id: string, fallback: Draft, edit: (draft: Draft) => Draft) =>
		write((saved) => {
			const previous = saved.drafts[id] ?? fallback;
			const next = edit(previous);
			return next === previous ? saved : { ...saved, drafts: { ...saved.drafts, [id]: next } };
		});
	const snooze = useCallback((until: number) => write((saved) => ({ ...saved, remindAfter: until })), [write]);
	return { stored, update, snooze };
}

export const draftId = (term: string) => `account:${term}`;
