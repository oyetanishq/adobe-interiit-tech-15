import { request } from "@/lib/api";
import type { Proposal } from "@/lib/learn";

export type Depth = "basics" | "working" | "full";
export const DEPTH_IDS: Record<number, Depth> = { 1: "basics", 2: "working", 3: "full" };

/** A topic of the career goal, with why it is there (from job postings and syllabi) */
export interface GoalTopicView {
	topic_id: string;
	name: string;
	importance: "MUST" | "SHOULD" | "COULD";
	why: string;
	source: string;
}

/** A goal the student can switch to: a career goal of the domain, or Just the basics */
export interface GoalChoice {
	variant_id: string;
	goal_id: string | null;
	name: string;
	description: string;
	hours: number;
	kind: "goal" | "basics";
	current: boolean;
}

export interface TrackView {
	track_id: string;
	name: string;
	description: string;
	always_on: boolean;
	/** the base of a track-only goal (Just the basics): always in, can't be removed */
	locked: boolean;
	on: boolean;
	/** on: 1 Basics, 2 Working, 3 Full */
	depth: number | null;
	depth_label: string | null;
	/** how much of it the rest of the roadmap already has */
	covered: "full" | "partly" | "none";
	suggested: boolean;
	topics: { topic_id: string; name: string }[];
	/** on: the hours removing it would take out; off: the hours adding it in full would bring in */
	hours: number;
	new_topics: number;
	/** each depth that takes different topics, with the hours it adds on top of the rest of the roadmap */
	options: { depth: number; label: string; hours: number; new_topics: number; topics: number }[];
}

/** The student's career goal and the tracks on top of it (GET /api/me/tracks, api/domain_goal.summary). */
export interface TracksView {
	goal_id: string;
	domain: string;
	domain_name: string;
	name: string;
	kind: "goal" | "basics";
	goal: { goal_id: string; name: string; description: string; hours: number; suggested_tracks: string[]; topics: GoalTopicView[] } | null;
	goals: GoalChoice[];
	tracks: TrackView[];
	added_topics: { topic_id: string; name: string }[];
	removed_topics: { topic_id: string; name: string }[];
	topics: number;
	hours: number;
}

export type TrackOp = "add_track" | "remove_track" | "add_topic" | "remove_topic" | "set_goal";

/** What to change as well when the change alone doesn't fit by the target date */
export type Fit = { kind: "later_date"; date: string } | { kind: "more_minutes"; minutes: number } | { kind: "compress" };

export const tracksApi = {
	get: () => request<TracksView>("/api/me/tracks"),
	/** A preview card for the change; nothing changes until the student applies it (POST /api/me/proposals/{id}) */
	preview: (op: TrackOp, ref: string, fit?: Fit, depth?: Depth) => request<Proposal>("/api/me/tracks/preview", { method: "POST", body: { op, ref, fit, depth } }),
};
