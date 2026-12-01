/**
 * The Opportunities catalogue (routes/opportunities.py): curated programmes, competitions, projects and virtual
 * labs, and the student's saved bookmarks. Items open in the Catalogue tab itself, so there is no per-item route.
 */

import { request } from "@/lib/api";

export type Domain = "sde" | "product" | "chemical";

export interface OpportunitySource {
	name: string;
	url?: string;
	/** When the source's details were last checked, as YYYY-MM-DD */
	checked: string;
}

export interface OpportunityWindow {
	kind: "ongoing" | "announced" | "annual";
	note?: string;
	/** For annual windows: the opening and closing month (1-12) */
	months?: [number, number];
	confirmed?: { opens: string; closes: string; starts: string; ends: string };
}

export interface OpportunityEligibility {
	year?: number;
	branch?: string;
	cgpa?: number;
	age?: number;
	team?: [number, number];
	organizerCheck?: boolean;
	note?: string;
}

/** Minutes: preparation once, then a weekly load for some weeks */
export interface OpportunityEffort {
	prep: number;
	weekly: number;
	weeks: number;
}

export type FitMode = "act" | "prepare" | "later";

/** How well an item fits this student (api/opportunity_fit.py). Every sentence comes from the numbers beside it. */
export interface OpportunityMatch {
	mode: FitMode;
	/** Share (0-1) of what is left for the goal that this item works on; 0 outside the goal's domain */
	fit: number;
	/** Share (0-1) of the required levels shown so far, over the skills that can be measured; null when none can */
	readiness: number | null;
	time: { needed_minutes: number; free_minutes: number | null; borrowed_minutes: number; fits: boolean | null };
	cycle: { opens: string; closes: string; starts: string; ends: string; confidence: "confirmed" | "estimated" | "ongoing" } | null;
	builds: { skill_id: string; name: string; share: number }[];
	skills: { skill_id: string; name: string; required: number; ratio: number | null; tracked: boolean; minutes_left: number }[];
	/** pass is null when the student has to confirm it themselves */
	eligibility: { label: string; detail: string; pass: boolean | null }[];
	eligible: boolean;
	stale: boolean;
	why: string;
	reasons: string[];
	next: string[];
}

export interface OpportunityItem {
	id: string;
	name: string;
	domain: Domain;
	domain_label: string;
	type: string;
	location: string;
	about: string;
	/** Skill levels (1-3) needed to take part */
	required: Record<string, number>;
	/** Skills it builds */
	exercises: string[];
	effort: OpportunityEffort;
	eligibility?: OpportunityEligibility;
	window: OpportunityWindow;
	source: OpportunitySource;
	saved: boolean;
	/** Null until the student has a goal and an academic record */
	match: OpportunityMatch | null;
}

export interface ExamPeriod {
	name: string;
	/** YYYY-MM-DD, both days included */
	start: string;
	end: string;
}

export interface OpportunitiesCatalogue {
	domains: Record<string, string>;
	items: OpportunityItem[];
	/** The catalogue domain of the student's roadmap goal, or null when none fits */
	goal_domain: Domain | null;
	/** Exam periods from the academic calendar, oldest first */
	exams: ExamPeriod[];
}

export const opportunitiesApi = {
	catalogue: () => request<OpportunitiesCatalogue>("/api/me/opportunities"),
	save: (id: string) =>
		request<void>(`/api/me/opportunities/${encodeURIComponent(id)}/saved`, { method: "POST" }),
	unsave: (id: string) =>
		request<void>(`/api/me/opportunities/${encodeURIComponent(id)}/saved`, { method: "DELETE" }),
};
