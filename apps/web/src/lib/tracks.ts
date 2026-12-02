import { request } from "@/lib/api";
import type { Proposal } from "@/lib/learn";

/** The student's domain and its tracks (GET /api/me/tracks, api/domain_goal.summary). */
export interface TracksView {
	goal_id: string;
	domain: string;
	domain_name: string;
	name: string;
	tracks: {
		track_id: string;
		name: string;
		description: string;
		always_on: boolean;
		on: boolean;
		topics: { topic_id: string; name: string }[];
		/** on: the hours removing it would take out; off: the hours adding it would bring in */
		hours: number;
		new_topics: number;
	}[];
	added_topics: { topic_id: string; name: string }[];
	removed_topics: { topic_id: string; name: string }[];
	topics: number;
	hours: number;
}

export type TrackOp = "add_track" | "remove_track" | "add_topic" | "remove_topic";

/** What to change as well when the change alone doesn't fit by the target date */
export type Fit = { kind: "later_date"; date: string } | { kind: "more_minutes"; minutes: number } | { kind: "compress" };

export const tracksApi = {
	get: () => request<TracksView>("/api/me/tracks"),
	/** A preview card for the change; nothing changes until the student applies it (POST /api/me/proposals/{id}) */
	preview: (op: TrackOp, ref: string, fit?: Fit) => request<Proposal>("/api/me/tracks/preview", { method: "POST", body: { op, ref, fit } }),
};
