import { useCallback, useMemo, useSyncExternalStore } from "react";
import type { DemoId } from "./catalogue";
import type { Decisions } from "./radar";

export interface ChangeEntry {
	id: string;
	date: string;
	title: string;
	reason: string;
}

export interface OpportunityState {
	revision: number;
	decisions: Decisions;
	log: ChangeEntry[];
	date?: string;
	improved?: boolean;
	weakCheck?: boolean;
}

export const EMPTY_STATE: OpportunityState = { revision: 0, decisions: {}, log: [] };
const changeEvent = "opportunity-decisions-changed";
const memory = new Map<string, string>();
const keyFor = (account: number, demo?: DemoId) => `lb_opportunities_v1:${account}:${demo ?? "student"}`;

function snapshot(key: string) {
	const fallback = memory.get(key);
	if (fallback !== undefined) return fallback;
	try {
		return localStorage.getItem(key) ?? "";
	} catch {
		return "";
	}
}

function decode(raw: string): OpportunityState {
	if (!raw) return EMPTY_STATE;
	try {
		const data = JSON.parse(raw) as OpportunityState;
		return data && Number.isInteger(data.revision) && data.decisions && Array.isArray(data.log) ? data : EMPTY_STATE;
	} catch {
		return EMPTY_STATE;
	}
}

export function useOpportunityState(account: number, demo?: DemoId) {
	const key = keyFor(account, demo);
	const subscribe = useCallback(
		(notify: () => void) => {
			const onStorage = (event: StorageEvent) => {
				if (event.key === key || event.key === null) notify();
			};
			window.addEventListener("storage", onStorage);
			window.addEventListener(changeEvent, notify);
			return () => {
				window.removeEventListener("storage", onStorage);
				window.removeEventListener(changeEvent, notify);
			};
		},
		[key],
	);
	const getSnapshot = useCallback(() => snapshot(key), [key]);
	const raw = useSyncExternalStore(subscribe, getSnapshot);
	const state = useMemo(() => decode(raw), [raw]);
	const update = useCallback(
		(edit: (current: OpportunityState) => OpportunityState) => {
			const current = decode(snapshot(key));
			const edited = edit(current);
			if (edited === current) return false;
			const serialized = JSON.stringify({ ...edited, revision: current.revision + 1 });
			try {
				localStorage.setItem(key, serialized);
				memory.delete(key);
			} catch {
				memory.set(key, serialized);
			}
			window.dispatchEvent(new Event(changeEvent));
			return true;
		},
		[key],
	);
	return [state, update] as const;
}
