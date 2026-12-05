/**
 * Interview Studio's API (apps/api/src/api/routes/interview.py, docs/assessment/ai-interviewer.md): five kinds of mock
 * interview, each question marked against a guide written before any interview ran. The page never sees a guide,
 * an answer key or a follow-up before it is asked.
 */
import { ApiError, BASE_URL, request } from "@/lib/api";
import type { TypingSignals } from "@/lib/learn";

export type Mode = "resume" | "hr" | "jd" | "opportunity" | "dsa";
export type DsaLevel = "rising" | "easy" | "medium" | "hard";
export type TurnKind = "item" | "mcq" | "written" | "practical";
export type TurnStatus = "waiting" | "open" | "follow_up" | "answered" | "skipped" | "not_asked";

export interface Band {
	key: "strong" | "good" | "developing" | "not_yet";
	label: string;
}

export interface InterviewOpportunity {
	id: string;
	name: string;
	type: string | null;
	domain: string | null;
	format: string;
	required: Record<string, number>;
}

export interface PastInterview {
	id: number;
	mode: Mode;
	track: string | null;
	track_label: string;
	opportunity: string | null;
	status: "review" | "running" | "finished";
	created_at: string;
	finished_at: string | null;
	score: number | null;
	signal: { key: string; label: string } | null;
	total: number;
}

export interface InterviewCatalogue {
	llm: boolean;
	grader: boolean;
	default_track: string;
	tracks: { id: string; name: string; questions: number }[];
	competencies: Record<string, string>;
	opportunities: InterviewOpportunity[];
	skills: { id: string; name: string; domain: string }[];
	/** The DSA round's choices: null when the bank has no coding problems */
	dsa: DsaCatalogue | null;
	history: PastInterview[];
}

export interface DsaCatalogue {
	skill: string;
	topics: { id: string; name: string; levels: Record<Exclude<DsaLevel, "rising">, number> }[];
	levels: DsaLevel[];
	counts: number[];
	/** each problem's time: at least, at most */
	minutes: [number, number];
	defaults: DsaOptions;
}

export interface DsaOptions {
	topics: string[];
	level: DsaLevel;
	count: number;
	minutes: number;
	explain: boolean;
}

interface Keyed {
	key: string;
}
export interface Claim extends Keyed {
	quote: string;
	skill_id: string | null;
}
export interface ResumeReading {
	kind: "resume";
	projects: (Keyed & { name: string; techs: (Keyed & { name: string; skill_id: string | null })[]; claims: Claim[] })[];
	experience: (Keyed & { org: string; role: string | null; claims: Claim[] })[];
	skills: (Keyed & { name: string; skill_id: string | null })[];
	dropped: { value: string; why: string }[];
	track: string;
}
export interface JdReading {
	kind: "jd";
	title: (Keyed & { quote: string }) | null;
	must: Claim[];
	nice: Claim[];
	competencies: (Keyed & { quote: string; competency: string })[];
	seniority: string;
	dropped: { value: string; why: string }[];
	track: string;
	manual?: boolean;
}
export type Reading = ResumeReading | JdReading;

export interface Shown {
	title: string;
	round: string;
	round_label: string;
	statement_md: string;
	lead_in: string | null;
	time_s: number | null;
	kind: TurnKind;
	options?: { id: string; text: string }[];
	question_id?: string;
	software?: string;
	languages?: string[];
	link?: string;
	/** A DSA problem: its time is a hard limit; which problem of the round; its level */
	timed?: boolean;
	problem?: number;
	level?: string;
	/** "Explain your solution": the task it explains, and the code the student submitted for it */
	explains?: string;
	code?: string | null;
	language?: string | null;
}

export interface TurnLine {
	position: number;
	kind: TurnKind;
	round: string;
	status: TurnStatus;
	title: string | null;
}

export interface Current extends TurnLine {
	shown: Shown;
	follow_up: string | null;
	opened_at: string;
	/** A hands-on task: the hints given so far, and what each of the three costs (a share of the task's score) */
	hints?: Hint[];
	hint_costs?: number[];
}

export interface Hint {
	n: number;
	text: string;
	cost: number;
}

export interface Delivery {
	words: number;
	i: number;
	we: number;
	seconds: number | null;
	first_input_s: number | null;
	pasted: boolean;
	notes: string[];
}

export interface ReportTurn {
	position: number;
	kind: TurnKind;
	round: string;
	group: string;
	title: string;
	why: string;
	status: TurnStatus;
	score: number | null;
	band: Band | null;
	earned: { id: string; earns: string; quote: string; after_follow_up?: boolean; partly?: boolean }[];
	missed: { id: string; earns: string }[];
	feedback: string;
	follow_up: string | null;
	correct: boolean | null;
	explanation: string | null;
	question_id: string | null;
	topic_id: string | null;
	delivery: Delivery | null;
	/** A coding or other hands-on task: how it went */
	task: TaskNotes | null;
	/** Not asked, and why (an explanation of a problem with nothing submitted); null for one not reached */
	not_asked?: string | null;
}

export interface TaskNotes {
	percentage: number | null;
	language: string | null;
	submits: number | null;
	passed: number | null;
	tests: number | null;
	/** seconds after the problem opened that the best submission was sent */
	best_at_s: number | null;
	/** the hints asked for, what they took off, and the best submission's score before that */
	hints: string[];
	hint_penalty: number | null;
	raw_score: number | null;
	seconds: number | null;
	limit_s: number | null;
	level: string | null;
}

export interface Report {
	score: number | null;
	band: Band | null;
	signal: { key: "ready" | "close" | "practise" | "none"; label: string; why: string };
	rounds: { key: string; label: string; score: number | null; band: Band | null; answered: number; skipped?: number }[];
	turns: ReportTurn[];
	competencies: { key: string; label: string; score: number | null; band: Band | null }[];
	skills: { skill_id: string; name: string; score: number | null; band: Band | null }[];
	claims: { quote: string; quoted: boolean; skill: string; verdict: "held_up" | "partly" | "not_shown" | "not_asked"; label: string; detail: string; position: number }[];
	must: { skill_id: string; name: string; quote: string; score: number | null; state: "shown" | "partly" | "not_shown" | "not_tested" }[];
	delivery: { answers: number; words: number; i: number; we: number; pasted: number };
	next: { kind: "topic" | "competency" | "rehearse"; text: string; link?: string; titles?: string[] }[];
}

export interface InterviewView {
	id: number;
	mode: Mode;
	track: string | null;
	track_label: string;
	status: "review" | "running" | "finished";
	opportunity_id: string | null;
	opportunity?: { id: string; name: string; type: string; format: string };
	input_name: string | null;
	created_at: string;
	parse: Reading | null;
	skills?: Record<string, string>;
	/** A DSA round: what the student chose */
	options?: DsaOptions & { topic_names: string[] };
	current?: Current;
	position?: number;
	total?: number;
	turns?: TurnLine[];
	llm?: boolean;
	result?: Report;
	task?: { state: "not_submitted" | "grading" | "graded"; score?: number };
	/** the hint just given */
	hint?: Hint;
}

export interface StartInput {
	mode: Mode;
	track?: string;
	opportunity_id?: string;
	text?: string;
	title?: string;
	skills?: string[];
	file?: File;
	dsa?: DsaOptions;
}

/** Starting sends a form: a resume may be a PDF, read on the server and never sent anywhere else. */
async function start(input: StartInput): Promise<InterviewView> {
	const form = new FormData();
	form.set("mode", input.mode);
	if (input.track) form.set("track", input.track);
	if (input.opportunity_id) form.set("opportunity_id", input.opportunity_id);
	if (input.text) form.set("text", input.text);
	if (input.title) form.set("title", input.title);
	if (input.skills?.length) form.set("skills", input.skills.join(","));
	if (input.file) form.set("file", input.file);
	if (input.dsa) {
		const d = input.dsa;
		if (d.topics.length) form.set("topics", d.topics.join(","));
		form.set("level", d.level);
		form.set("count", String(d.count));
		form.set("minutes", String(d.minutes));
		form.set("explain", String(d.explain));
	}
	let res: Response;
	try {
		res = await fetch(`${BASE_URL}/api/me/interview/sessions`, { method: "POST", credentials: "include", body: form });
	} catch {
		throw new ApiError(0, "Can't reach the server. Is the API running?");
	}
	if (!res.ok) {
		const data = (await res.json().catch(() => null)) as { detail?: unknown } | null;
		throw new ApiError(res.status, typeof data?.detail === "string" ? data.detail : `Couldn’t start (${res.status})`);
	}
	return res.json() as Promise<InterviewView>;
}

const at = (sid: number, pos: number, what: string) => `/api/me/interview/sessions/${sid}/turns/${pos}/${what}`;

export type AnswerSignals = TypingSignals & { first_input_ms?: number; spoken_share?: number };

export const interviewApi = {
	catalogue: () => request<InterviewCatalogue>("/api/me/interview"),
	start,
	confirm: (sid: number, remove: string[], track?: string) => request<InterviewView>(`/api/me/interview/sessions/${sid}/confirm`, { method: "POST", body: { remove, track } }),
	get: (sid: number) => request<InterviewView>(`/api/me/interview/sessions/${sid}`),
	answer: (sid: number, pos: number, text: string, signals?: AnswerSignals) => request<InterviewView>(at(sid, pos, "answer"), { method: "POST", body: { text, signals } }),
	followUp: (sid: number, pos: number, text: string | null) => request<InterviewView>(at(sid, pos, "follow-up"), { method: "POST", body: { text } }),
	choose: (sid: number, pos: number, option_id: string, response_ms: number) => request<InterviewView>(at(sid, pos, "choose"), { method: "POST", body: { option_id, response_ms } }),
	/** Has the task been submitted? `final`: a timed problem's time is up, so nothing submitted scores 0 */
	task: (sid: number, pos: number, final = false) => request<InterviewView>(at(sid, pos, "task") + (final ? "?final=true" : ""), { method: "POST" }),
	skip: (sid: number, pos: number) => request<InterviewView>(at(sid, pos, "skip"), { method: "POST" }),
	/** A hint on the open task, written for the code as it stands; it costs its share of the task's score */
	hint: (sid: number, pos: number, code: string, language?: string) => request<InterviewView>(at(sid, pos, "hint"), { method: "POST", body: { code, language } }),
	finish: (sid: number) => request<InterviewView>(`/api/me/interview/sessions/${sid}/finish`, { method: "POST" }),
	remove: (sid: number) => request<void>(`/api/me/interview/sessions/${sid}`, { method: "DELETE" }),
};

export const MODES: { id: Mode; title: string; text: string; icon: string }[] = [
	{ id: "resume", title: "Resume grill", text: "Upload your resume. Every question is about something on it, and each claim is checked.", icon: "notebook" },
	{ id: "hr", title: "HR round", text: "Introduce yourself, why this field, and behavioural questions for your track.", icon: "chat" },
	{ id: "jd", title: "Job description", text: "Paste a JD. The interview tests the skills it asks for, with a hands-on task.", icon: "hourglass" },
	{ id: "opportunity", title: "An opportunity", text: "Practise the selection round of an opportunity you’re aiming for.", icon: "compass" },
	{ id: "dsa", title: "DSA round", text: "Timed coding problems in an editor, graded by hidden tests. Then explain your code out loud.", icon: "terminal" },
];

export const DSA_LEVEL_LABEL: Record<DsaLevel, string> = { rising: "Getting harder", easy: "Easy", medium: "Medium", hard: "Hard" };

/** The HR tracks (api/interview/items.py TRACKS) */
export const TRACKS: Record<string, string> = { sde: "Software engineering", aiml: "AI & machine learning", chemical: "Chemical core", finance: "Finance", business: "Business" };

export const pct = (x: number | null | undefined) => (x === null || x === undefined ? "–" : `${Math.round(x * 100)}%`);
