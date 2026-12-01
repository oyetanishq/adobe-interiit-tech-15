/**
 * The Opportunities tabs' data and wording: one load of the catalogue shared by the Catalogue and Window timeline
 * tabs, with saved bookmarks kept in step with the API, plus how dates, windows, eligibility and team sizes read,
 * and the card art for each kind of opportunity.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import type { ForkIllustration } from "@/lib/fork-illustrations";
import {
	opportunitiesApi,
	type FitMode,
	type OpportunitiesCatalogue,
	type OpportunityEffort,
	type OpportunityEligibility,
	type OpportunityItem,
	type OpportunityWindow,
} from "@/lib/opportunities";
import { toast } from "@/lib/toast";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** "2027-08-23" as "23 Aug 2027"; anything unexpected is shown as it came */
export function dateLabel(iso: string): string {
	const [year, month, day] = iso.split("-").map(Number);
	if (!year || !month || !day) return iso;
	return `${day} ${MONTHS[month - 1]} ${year}`;
}

/** When it runs, in one line: year-round, a confirmed pair of dates, a typical pair of months, or the note */
export function windowLabel(window: OpportunityWindow): string {
	if (window.kind === "ongoing") return "Open year-round";
	if (window.kind === "announced") return window.note ?? "Dates to be announced";
	if (window.confirmed) return `${dateLabel(window.confirmed.opens)} – ${dateLabel(window.confirmed.closes)}`;
	if (!window.months) return "Next cycle to be announced";
	const [opens, closes] = window.months;
	return opens === closes ? `Typically ${MONTHS[opens - 1]}` : `Typically ${MONTHS[opens - 1]} – ${MONTHS[closes - 1]}`;
}

/** The eligibility object as short lines; an empty one is an open door */
export function eligibilityLines(eligibility: OpportunityEligibility | undefined): string[] {
	if (!eligibility) return ["Open to all students."];
	const lines: string[] = [];
	if (eligibility.year) lines.push(`Year ${eligibility.year} or above`);
	if (eligibility.branch) lines.push(`${eligibility.branch} branch`);
	if (eligibility.cgpa) lines.push(`CGPA ${eligibility.cgpa} or above`);
	if (eligibility.age) lines.push(`${eligibility.age} or older`);
	if (eligibility.team) {
		const [least, most] = eligibility.team;
		lines.push(least === most ? `Teams of ${least}` : `Teams of ${least}–${most}`);
	}
	if (eligibility.organizerCheck) lines.push("The organiser confirms final eligibility.");
	if (eligibility.note) lines.push(eligibility.note);
	return lines.length ? lines : ["Open to all students."];
}

export const MODE_LABEL: Record<FitMode, string> = { act: "Act now", prepare: "Prepare first", later: "Not now" };

/** 0.218 as "22%" */
export const percent = (share: number) => `${Math.round(share * 100)}%`;

/** Minutes as hours: "30 min", "2.5 h", "190 h" */
export function hoursLabel(minutes: number): string {
	if (minutes < 60) return `${minutes} min`;
	const hours = minutes / 60;
	return `${hours >= 10 || Number.isInteger(hours) ? Math.round(hours) : hours.toFixed(1)} h`;
}

/** "2 h/week × 3 weeks · 1 h prep" */
export function effortLabel({ prep, weekly, weeks }: OpportunityEffort): string {
	return `${hoursLabel(weekly)}/week × ${weeks} ${weeks === 1 ? "week" : "weeks"}${prep ? ` · ${hoursLabel(prep)} prep` : ""}`;
}

/**
 * The For you picks, as the template's recommend() has them: an "act now" item first, then the best-fitting items of
 * other kinds, three at most. Only items in the goal's domain that the student is eligible for and that build
 * something still left.
 */
export function recommend(items: OpportunityItem[]): OpportunityItem[] {
	const ranked = items
		.filter((item) => item.match && item.match.fit > 0 && item.match.eligible)
		.sort((a, b) => b.match!.fit - a.match!.fit || a.id.localeCompare(b.id));
	const picks: OpportunityItem[] = [];
	const act = ranked.find((item) => item.match!.mode === "act");
	if (act) picks.push(act);
	for (const item of ranked) {
		if (picks.length === 3) break;
		if (!picks.some((pick) => pick.type === item.type)) picks.push(item);
	}
	return picks;
}

/** Team size in a few words */
export function teamLabel([least, most]: [number, number]): string {
	return least === most ? `${least} people` : `${least}–${most} people`;
}

/** The template's art for each kind of opportunity (public/fork/growth/icons) */
export const CARD_ART: Record<string, ForkIllustration> = {
	"Open-source programme": "branch",
	"Open-source project": "computation",
	"Coding competition": "practice",
	Hackathon: "prototype",
	"Institute project": "teammate",
	"Case competition": "inquiry",
	"Portfolio project": "prototype",
	"Design competition": "materials",
	"Virtual lab": "computation",
};

/** Whole days from one YYYY-MM-DD to another */
export function daysBetween(from: string, to: string): number {
	return (Date.parse(to) - Date.parse(from)) / 86_400_000;
}

export interface OpportunitiesState {
	data: OpportunitiesCatalogue | null;
	error: string | null;
	/** The item whose bookmark is being saved, if any */
	busy: string | null;
	toggleSaved: (item: OpportunityItem) => void;
}

/** Load the catalogue once `enabled` turns true, and keep bookmarks in step with the API */
export function useOpportunities(enabled: boolean): OpportunitiesState {
	const [data, setData] = useState<OpportunitiesCatalogue | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [busy, setBusy] = useState<string | null>(null);
	const started = useRef(false);

	useEffect(() => {
		if (!enabled || started.current) return;
		started.current = true;
		opportunitiesApi.catalogue().then(setData, (err: unknown) => setError(err instanceof Error ? err.message : "Couldn’t load the catalogue"));
	}, [enabled]);

	const mark = (id: string, saved: boolean) =>
		setData((current) => current && { ...current, items: current.items.map((row) => (row.id === id ? { ...row, saved } : row)) });

	const toggleSaved = useCallback(
		(item: OpportunityItem) => {
			if (busy) return;
			const next = !item.saved;
			setBusy(item.id);
			mark(item.id, next);
			(next ? opportunitiesApi.save(item.id) : opportunitiesApi.unsave(item.id))
				.catch((err: unknown) => {
					mark(item.id, !next);
					toast(err instanceof Error ? err.message : "Couldn’t update that bookmark");
				})
				.finally(() => setBusy(null));
		},
		[busy],
	);

	return { data, error, busy, toggleSaved };
}
