import { useCallback, useMemo, useSyncExternalStore } from "react";
import { readRewards, type RewardState } from "./streak-rewards";

const CHANGE = "fork:streak-rewards-change";
const serverSnapshot = () => "";
const noop = () => {};

export function useStreakRewards(userId?: number) {
	const key = userId == null ? "" : `fork:streak-rewards:v1:${userId}`;
	const subscribe = useCallback((notify: () => void) => {
		if (!key) return noop;
		const changedElsewhere = (event: StorageEvent) => { if (event.key === key || event.key === null) notify(); };
		const changedHere = (event: Event) => { if ((event as CustomEvent<string>).detail === key) notify(); };
		window.addEventListener("storage", changedElsewhere);
		window.addEventListener(CHANGE, changedHere);
		return () => {
			window.removeEventListener("storage", changedElsewhere);
			window.removeEventListener(CHANGE, changedHere);
		};
	}, [key]);
	const snapshot = useCallback(() => {
		try { return key ? localStorage.getItem(key) ?? "" : ""; }
		catch { return ""; }
	}, [key]);
	const raw = useSyncExternalStore(subscribe, snapshot, serverSnapshot);
	const state = useMemo(() => readRewards(raw), [raw]);

	const write = useCallback(async (edit: (previous: RewardState) => RewardState) => {
		if (!key) return "failed";
		function update() {
			const previous = readRewards(localStorage.getItem(key) ?? "");
			const next = edit(previous);
			if (next === previous) return "unchanged" as const;
			localStorage.setItem(key, JSON.stringify(next));
			window.dispatchEvent(new CustomEvent(CHANGE, { detail: key }));
			return "saved" as const;
		}
		try { return navigator.locks ? await navigator.locks.request(key, update) : update(); }
		catch { return "failed"; }
	}, [key]);

	return { state, write };
}
