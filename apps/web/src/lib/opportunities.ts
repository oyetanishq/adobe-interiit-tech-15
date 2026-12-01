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

export interface OpportunityItem {
	id: string;
	name: string;
	domain: Domain;
	domain_label: string;
	type: string;
	location: string;
	about: string;
	eligibility?: OpportunityEligibility;
	window: OpportunityWindow;
	source: OpportunitySource;
	saved: boolean;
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
