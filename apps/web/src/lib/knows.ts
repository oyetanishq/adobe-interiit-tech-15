/** What Kibo knows (/api/me/knows, strategy B8): the open learner model, and the corrections the student can make. */
import { BASE_URL, request } from "@/lib/api";
import type { GoalInterest, PreferenceNotes, Proposal, SettingsUpdate } from "@/lib/learn";

/** CURRENT a valid fact · STALE may be out of date (still used) · CONFLICT two sources disagree · UNKNOWN nothing yet */
export type FactState = "CURRENT" | "STALE" | "CONFLICT" | "UNKNOWN";
/** Where a fact came from */
export type FactSource = "you" | "you_accepted" | "student" | "asked" | "buddy" | "default" | "institute" | "admin" | "rules";

/** Strategy B16 (F-083): VERIFIED a named source, nothing hedges it · ASSUMED not checked · PLACEHOLDER stand-in data ·
 * STALE out of its dates, not checked for months, or disputed */
export type OfficialStatus = "VERIFIED" | "ASSUMED" | "PLACEHOLDER" | "STALE";

/** F-049: F = exp(−age/180) from the day it was last checked; UNDATED when no one has said */
export interface Freshness {
	checked: string | null;
	age_days: number | null;
	score: number | null;
	band: "RECENT" | "REVIEW_SOON" | "REVIEW_NOW" | "UNDATED";
	label: string;
}

/** Whether a rule holds for the current term: a hard yes/no, UNKNOWN when its file gives no dates */
export interface Validity {
	status: "VALID" | "BLOCK" | "UNKNOWN";
	valid_from: string | null;
	valid_to: string | null;
	note: string | null;
}

/** An institute rule Kibo uses, with where it comes from and whether it still holds */
export interface OfficialRule {
	key: string;
	label: string;
	value: string;
	note: string;
	state: FactState;
	official_status: OfficialStatus;
	can_assert: boolean;
	freshness: Freshness;
	validity: Validity;
	version: string | null;
}

/** A consent scope (strategy B17): on or off, whether that is Kibo's default, and what it means */
export interface ConsentScope {
	scope: "memory" | "proactive" | "mood";
	granted: boolean;
	explicit: boolean;
	updated_at: string | null;
	retention_days?: number | null;
	label: string;
	on: string;
	off: string;
	default: string;
}

export interface Fact<V = unknown> {
	key: string;
	label: string;
	value: V;
	source: FactSource;
	date: string | null;
	state: FactState;
	note: string | null;
	/** goal: the goal id and the goals to choose from; hard_date: the mode; buddy voice / sleep: where it is set */
	variant_id?: string | null;
	options?: { id: string; name: string }[];
	mode?: "full" | "compress";
	link?: string;
	/** goal: its interest strength (F-064); goals: which goal the student's interest now leans to, when not the primary */
	interest?: GoalInterest | null;
	leader?: string | null;
	/** official facts (the record): how sure and how fresh */
	official_status?: OfficialStatus;
	freshness?: Freshness;
}

export interface EvidenceAnswer {
	source: string;
	source_label: string;
	correct: boolean;
	date: string;
}

export interface EvidenceTopic {
	topic_id: string;
	name: string;
	state: FactState;
	status: string;
	status_label: string;
	reason: string;
	estimate: number | null;
	counted: number;
	practice: number;
	answers: EvidenceAnswer[];
	can_practise: boolean;
	can_claim: boolean;
}

export interface EvidenceSkill {
	skill_id: string;
	name: string;
	importance: "MUST" | "SHOULD" | "COULD";
	status: "unknown" | "in_progress" | "mastered" | "refresh";
	state: FactState;
	self_rating: { value: number; label: string } | null;
	conflict: string | null;
	topics: EvidenceTopic[];
}

export interface MemoryFact {
	id: number;
	text: string;
	date: string;
	source: FactSource;
	state: FactState;
}

export interface MemoryNote {
	note_id: string;
	type: string;
	archived: boolean;
	facts: MemoryFact[];
}

export interface ProfileSection {
	key: "life_context" | "communication_style" | "autonomy";
	label: string;
	text: string;
	is_default: boolean;
	source: FactSource;
	date: string | null;
	state: FactState;
}

export interface RecordCourse {
	course_id: string;
	name: string;
	semester: number;
	grade: string;
	status: string;
	source: FactSource;
}

export interface LearnerModel {
	today: string;
	stale_after_days: number;
	goal: Fact[];
	evidence: EvidenceSkill[];
	preferences: Fact[];
	memory: { notes: MemoryNote[]; profile: ProfileSection[] };
	record: { facts: Fact[]; courses: RecordCourse[] } | null;
	rules: OfficialRule[];
	privacy: ConsentScope[];
}

/** The preferences this page corrects (the onboarding answers); the goal, date and time go through a preview */
export type PreferenceUpdate = Pick<SettingsUpdate, "overall_level" | "skill_confidence" | "learning_formats" | "practice_types" | "practice_style"> & { preference_notes?: PreferenceNotes };

export type GoalChange = { tool: "change_goal"; args: { variant_id: string } } | { tool: "change_deadline"; args: { date: string; mode?: "full" | "compress" } } | { tool: "set_hours"; args: Record<string, number> } | { tool: "claim_known"; args: { topic_id: string } } | { tool: "set_goals"; args: { goals: GoalPick[] } } | { tool: "add_break"; args: { from: string; to: string; reason?: string; kind?: "break" | "exam" } } | { tool: "lighter_day"; args: Record<string, never> } | { tool: "focus_topic"; args: { topic_id: string } } | { tool: "move_course_module"; args: { module_id: string; half: "before" | "after" } };

/** One of the student's other goals (strategy B15), best first */
export interface GoalPick {
	variant_id: string;
	hard_date?: string;
	share?: number;
}

/** The "Other goals" fact's value */
export interface OtherGoal {
	variant_id: string;
	name: string;
	rank: number;
	share: number;
	hard_date: string;
	interest: GoalInterest | null;
}

export const knowsApi = {
	get: () => request<LearnerModel>("/api/me/knows"),
	/** A preview the student accepts or rejects on the usual card; nothing changes until then */
	propose: (change: GoalChange) => request<Proposal>("/api/me/knows/propose", { method: "POST", body: change }),
	savePreferences: (update: PreferenceUpdate) => request<{ status: string }>("/api/me/knows/preferences", { method: "PUT", body: update }),
	editFact: (id: number, text: string) => request<{ status: string }>(`/api/me/knows/memory/facts/${id}`, { method: "PUT", body: { text } }),
	deleteFact: (id: number) => request<{ status: string; note_removed: boolean }>(`/api/me/knows/memory/facts/${id}`, { method: "DELETE" }),
	/** text null puts back the default */
	editSection: (key: ProfileSection["key"], text: string | null) => request<{ status: string }>(`/api/me/knows/memory/profile/${key}`, { method: "PUT", body: { text } }),
	/** The student's own choice; never changed for them */
	setConsent: (scope: ConsentScope["scope"], granted: boolean) => request<{ status: string; scopes: ConsentScope[]; blanked: number }>(`/api/me/knows/consents/${scope}`, { method: "PUT", body: { granted } }),
	/** Everything Kibo keeps about the student, as JSON */
	exportData: () => request<Record<string, unknown>>("/api/me/knows/export"),
};

/** An assistant the student connected to Kibo's MCP server (docs/mcp/README.md, api/routes/mcp_tokens.py) */
export interface McpToken {
	id: number;
	name: string;
	/** "read", or "read" and "propose": propose stores previews the student accepts in Kibo, never applies them */
	scopes: ("read" | "propose")[];
	created_at: string;
	last_used_at: string | null;
}

/**
 * Where an assistant connects: the api's own /mcp. A deployed build calls the api on the page's own address (an empty
 * VITE_API_URL, deploy/ec2/compose.prod.yml), so the address is the page's; an assistant needs it whole.
 */
export const MCP_URL = `${BASE_URL || (typeof window === "undefined" ? "" : window.location.origin)}/mcp`;

/** Whether that address is this computer's: then only an assistant running here can reach it */
export const MCP_IS_LOCAL = /^https?:\/\/(localhost|127\.0\.0\.1|\[::1\])(:|\/|$)/.test(MCP_URL);

export const mcpApi = {
	list: () => request<McpToken[]>("/api/me/mcp-tokens"),
	/** The token comes back this once; Kibo keeps only its hash */
	make: (name: string, propose: boolean) => request<McpToken & { token: string }>("/api/me/mcp-tokens", { method: "POST", body: { name, propose } }),
	/** Deletes the token: the assistant's next call is refused */
	revoke: (id: number) => request<void>(`/api/me/mcp-tokens/${id}`, { method: "DELETE" }),
};
