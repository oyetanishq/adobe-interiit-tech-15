/**
 * A student's data version (docs/data-control/README.md): it moves when an admin's edit to their record, scores or
 * courses has been re-processed. The bell's poll reports it; when it moves, the pages that only show data (Home,
 * Journey, Mastery, Transcript...) load again, and a toast says what changed. Pages with work in progress (a check,
 * a quiz, an interview) are left alone.
 */
import { create } from "zustand";
import { toast } from "@/lib/toast";

/** Pages that only show data: safe to load again under the student's eyes. */
export const REFRESHABLE = ["/", "/journey", "/mastery", "/goal", "/transcript", "/semester", "/calendar", "/profile", "/practice"];

interface DataVersion {
	version: number | null; // null until the first poll
	bumps: number; // how many times it moved since this page loaded: what the pages are keyed on
	seen: (version: number, lastChange: string | null) => void;
}

export const useDataVersion = create<DataVersion>((set, get) => ({
	version: null,
	bumps: 0,
	seen: (version, lastChange) => {
		const prev = get().version;
		if (prev === version) return;
		if (prev === null || version < prev) return set({ version }); // the first poll, or another account
		set((s) => ({ version, bumps: s.bumps + 1 }));
		toast(lastChange ? `Updated by your admin: ${lastChange}` : "Your data was updated by your admin");
	},
}));
