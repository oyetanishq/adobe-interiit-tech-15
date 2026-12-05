/** The student's learning journey: onboarding, roadmap, practice, mastery and the buddy chat. */
import type { ResourceCard } from "@/lib/resources";
import { ApiError, type ExamPause, request } from "@/lib/api";
import type { GuidanceCatalogueItem } from "@/lib/guidance";
import type { Fit } from "@/lib/tracks";

const BASE_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8080";

// ── Shared ───────────────────────────────────────────────────────────────────

export type Importance = "MUST" | "SHOULD" | "COULD";

export interface PlanSummary {
	status: "fits" | "does_not_fit";
	mode: "full" | "compress";
	hard_date: string;
	finish_date: string | null;
	goal_hours: number;
	shortfall_hours: number;
	slack_hours: number;
	modules: number;
	cuts: number;
	/** The goal's modules a college course teaches before its date: studied there, not counted as goal work */
	in_courses_hours?: number;
	in_courses_modules?: number;
	/** Courses with units the roadmap can't fit before their exam, and how many hours are left out */
	semester_behind?: { course_id: string; name: string; hours: number }[];
}

// ── Onboarding ───────────────────────────────────────────────────────────────

export interface GoalOption {
	variant_id: string;
	name: string;
	skills: { skill_id: string; name: string; importance: Importance; required_level: number }[];
	/** A first small step: the earliest module of the goal's most necessary skill */
	first_experiment: { title: string; minutes: number; topic: string; skill: string } | null;
	/** A domain goal (docs/roadmap/domain-roadmaps.md, docs/roadmap/career-goals.md): its domain and hours, and whether it is a career
	 * goal (Data scientist, ...) or the domain's "Just the basics"; the tracks a student can add on top later */
	domain?: string;
	domain_name?: string;
	hours?: number;
	kind?: "goal" | "basics";
	goal_id?: string | null;
	goal_name?: string;
	description?: string;
	/** Names of the tracks suggested as add-ons for a career goal */
	suggested_tracks?: string[];
	tracks?: TrackOption[];
	/** Whether the question bank has a skill check for it; onboarding skips the check when not */
	has_check?: boolean;
}

export interface TrackOption {
	track_id: string;
	name: string;
	description: string;
	always_on: boolean;
	/** The hours it adds beyond the base track (for the base track: its own hours) */
	hours: number;
	topics: { topic_id: string; name: string }[];
}

/**
 * The listed goal a saved goal id is built on: "aiml:@data_scientist+nlp@1" -> "aiml:@data_scientist" (the career
 * goal), "sde:foundations+backend" -> "sde:foundations" (Just the basics). Ids that are not domain goals come back as they are.
 */
export function baseGoalId(goalId: string): string {
	if (!goalId.includes(":")) return goalId;
	const [domain, rest] = goalId.split(":", 2);
	const first = rest.split(";")[0].split("+")[0];
	return `${domain}:${first.startsWith("@") ? first : first.split("@")[0]}`;
}

/** The goal a saved goal id belongs to: its own entry, the career goal or basics it is built on, or its domain's. */
export function goalOf(goals: GoalOption[], goalId: string | null | undefined): GoalOption | undefined {
	if (!goalId) return undefined;
	return (
		goals.find((g) => g.variant_id === goalId) ??
		goals.find((g) => g.variant_id === baseGoalId(goalId)) ??
		goals.find((g) => g.domain && goalId.startsWith(`${g.domain}:`))
	);
}

/** The tracks in a domain goal id, in the order they were added, without their depth or the career goal
 * ("sde:foundations+backend" -> [foundations, backend]; "aiml:@data_scientist+nlp@1" -> [nlp]). */
export function tracksOf(goalId: string | null | undefined): string[] {
	if (!goalId || !goalId.includes(":")) return [];
	return goalId
		.split(":")[1]
		.split(";")[0]
		.split("+")
		.filter((t) => t && !t.startsWith("@"))
		.map((t) => t.split("@")[0]);
}

/** The onboarding screens, in order (FORK flow, docs/fork-redesign Phase 1). */
export type OnboardingScreen =
	| "identity"
	| "goals"
	| "domain-detail"
	| "career-compare"
	| "guidance-detail"
	| "diagnostic-intro"
	| "skills-setup"
	| "check-intro"
	| "diagnostic"
	| "check-done"
	| "results"
	| "preferences"
	| "practice-setup"
	| "week-setup"
	| "plan-build"
	| "first-week"
	| "first-action";

export type OverallLevel = "beginner" | "intermediate" | "advanced";

/** What the student told their buddy during onboarding */
export interface PreferenceNotes {
	learning?: string;
	practice?: string;
	avoid?: string[];
}

export interface OnboardingState {
	onboarded: boolean;
	today: string;
	/** Where the student left off; null on a first visit */
	screen: OnboardingScreen | null;
	has_profile: boolean;
	record: { cgpa: number | null; credits_earned: number; year: number; active_backlogs: { course_id: string; name: string }[] } | null;
	programme: { roll_no: string; programme: { name: string }; current_semester: number; admission_year: number } | null;
	settings: {
		goal_variant_id: string | null;
		/** A goal we guide but don't track ("guide:upsc_cse"), alone or beside the roadmap goal */
		guidance_goal: string | null;
		hard_date: string | null;
		mode: "full" | "compress";
		include_semester: boolean;
		weekday_minutes: number[];
		self_rating: Record<string, Rating>;
		overall_level: OverallLevel | null;
		/** 0 not explored … 4 can teach others; a missing skill is "not sure" */
		skill_confidence: Record<string, number>;
		learning_formats: string[];
		practice_types: string[];
		/** The template's practice settings: fb (feedback), dif, len (session length), mis (on a mistake), start */
		practice_style: Record<string, string>;
		preference_notes: PreferenceNotes;
		/** No roadmap tasks `before` days ahead of an exam and during it, none for `rest` days after, then back over `ramp` days */
		exam_pause: ExamPause;
		/** The student's own breaks; kind "exam" for their own exams (a class test, GATE), paused like the institute's */
		breaks: { from: string; to: string; kind?: "break" | "exam"; reason?: string }[];
	};
	goals: GoalOption[];
	guidance_goals: GuidanceCatalogueItem[];
	term: { term_id: string; teaching_start: string; endsem_end: string; courses: { course_id: string; name: string; credits: number }[] } | null;
	date_presets: { label: string; date: string }[];
}

export type Rating = "new" | "some" | "confident";

export interface SettingsUpdate {
	/** "" clears it (only before a roadmap exists) */
	goal_variant_id?: string;
	/** "" clears it */
	guidance_goal?: string;
	include_semester?: boolean;
	weekday_minutes?: number[];
	hard_date?: string;
	mode?: "full" | "compress";
	self_rating?: Record<string, Rating>;
	overall_level?: OverallLevel;
	skill_confidence?: Record<string, number>;
	learning_formats?: string[];
	practice_types?: string[];
	practice_style?: Record<string, string>;
	preference_notes?: PreferenceNotes;
	screen?: OnboardingScreen;
}

export interface DatePreview {
	full: PlanSummary;
	fit_options: { more_minutes_per_day: number | null; later_date: string | null } | null;
	compress: (PlanSummary & { note: string | null; shortened: number; dropped: number; cut_titles: string[] }) | null;
}

export interface Question {
	id: string;
	kind: "mcq" | "practical" | "written";
	software: string;
	topic_id: string;
	skill_id: string;
	title: string;
	difficulty: string | null;
	/** Coding tasks: the languages a student may use, e.g. ["cpp", "python"] */
	languages?: string[];
	statement_md: string;
	options: { id: string; text: string }[];
	/** A chapter (or a written debrief) of a SQL story case (docs/assessment/sql-game/sql-story-questions.md) */
	story?: StoryPlace | null;
}

export interface StoryPlace {
	case_id: string;
	case_title: string;
	/** A chapter: its number and the case's length */
	chapter?: number;
	chapters?: number;
	/** A written debrief: the chapter it follows */
	after_chapter?: number;
	/** A chapter's text for the case room (also in its statement) */
	story_md?: string;
	task_md?: string;
	columns?: string[];
	ordered_rows?: boolean;
	tables?: string[];
	concepts?: string[];
	/** e.g. "CTE + LAG" */
	concept_label?: string;
}

export interface StoryCase {
	case_id: string;
	title: string;
	topic_id: string;
	/** From the case's brief, for the folder on the list */
	case_no?: string | null;
	tagline?: string | null;
	org?: string | null;
	chapters: { id: string; chapter: number; title: string; level: number | null; state: "new" | "tried" | "solved"; clue: string | null }[];
	debriefs: { id: string; after_chapter: number | null; title: string; level: number | null; state: "new" | "done" }[];
	solved: number;
	/** The first chapter not solved yet */
	next: string | null;
	closed: boolean;
}

/** A story chapter's hints: those revealed so far (one more on request), and how many there are */
export interface StoryHints {
	shown: string[];
	total: number;
}

/** After a story chapter's run or submit that didn't match: what differs on the sample, the known mistake its
 * sample result is exactly (one of the chapter's traps), and the hints revealed so far */
export interface StoryHelp {
	diagnosis: string | null;
	nudge: string | null;
	hints: StoryHints | null;
}

/** The case room (docs/assessment/sql-game/sql-case-room.md): one case for one student, gated by what they have solved */
export interface CaseRoom {
	case_id: string;
	title: string;
	topic_id: string;
	/** For the window's caption, e.g. "Campus" */
	setting: string;
	intro_md: string;
	brief: CaseBrief;
	chapters: RoomChapter[];
	tables: RoomTable[];
	debriefs: StoryCase["debriefs"];
	solved: number;
	total: number;
	/** The first chapter not solved yet */
	next: string | null;
	closed: boolean;
	people: RoomPerson[];
	board: { items: BoardItem[]; links: { from: string; to: string; after: number | "v"; style: string }[] };
	/** Only once every chapter is solved */
	verdict: Verdict | null;
	score: { xp: number; max: number; rank: string | null; best_rank: string; rules: { base: number; hint: number; miss: number; floor: number } };
}

export interface CaseBrief {
	case_no?: string;
	tag?: string;
	tagline?: string;
	when?: string;
	lines?: string[];
	last?: string;
	org?: string;
	stamp?: string;
	facts?: [string, string][];
	objective?: string;
	cards?: { k: string; q: string }[];
}

export interface RoomChapter {
	id: string;
	chapter: number;
	title: string;
	short_title: string;
	level: number | null;
	concept: string;
	state: "new" | "tried" | "solved";
	open: boolean;
	tables: string[];
	clue: { title: string; text: string; note: string } | null;
	hints: string[];
	hints_total: number;
	/** Hints revealed before the chapter was solved: they cost score */
	hints_paid: number;
	misses: number;
	xp: number;
	seconds: number | null;
	solved_at: string | null;
}

export interface RoomTable {
	name: string;
	about: string;
	/** Released: an open chapter uses it */
	open: boolean;
	/** The chapter whose sample files hold it */
	file_from: string;
	columns: { name: string; meaning: string }[];
}

export interface RoomPerson {
	key: string;
	name: string;
	role: string;
	statement?: string | null;
	facts: string[];
	status: { text: string; tone: string };
	look: Record<string, string | boolean>;
}

export interface BoardItem {
	id: string;
	after: number | "v";
	kind: "photo" | "doc" | "note" | "log" | "receipt";
	x: number;
	y: number;
	w: number;
	tilt?: number;
	person?: string;
	cap?: string;
	sub?: string;
	head?: string;
	title?: string;
	body?: string;
	hand?: string;
	color?: string;
	rows?: string[][];
	lines?: string[];
	stamp: { text: string; tone: string } | null;
	ring: boolean;
}

export interface Verdict {
	culprit: string;
	question: string;
	name: string;
	short?: string;
	role?: string;
	intro: string;
	chain: { chapter: number; text: string }[];
	motive: string;
	motive_short?: string;
	timeline: { t: string; e: string }[];
}

export type Language = "cpp" | "python";

export interface DiagTopic {
	skill_id: string;
	topic_id: string;
	name: string;
	level: number;
	asked: number;
	correct: number;
	/** pass: three of three correct. miss: anything else. untested: no question could be asked */
	outcome: "pass" | "miss" | "untested" | null;
	stopped: boolean;
}

export interface DiagView {
	progress: {
		asked: number;
		max: number;
		topic: { skill_id: string; skill: string; topic_id: string; name: string; level: number } | null;
		finished: boolean;
		/** 1 for the first check, 2 for a second round, … */
		attempt: number;
		results: DiagTopic[];
	};
	question: Question | null;
	graded?: Graded;
}

/** The skill check's results, per goal skill: what the student said, what it found, what the roadmap does */
export interface DiagSummary {
	taken: boolean;
	finished: boolean;
	attempt: number;
	asked: number;
	correct: number;
	topics_passed: number;
	topics_tested: number;
	modules_skipped: number;
	minutes_skipped: number;
	modules_to_confirm: number;
	/** A check left early: how many of its skills were not reached yet, out of how many */
	skills_left: number;
	skills_total: number;
	/** Topics the check was in the middle of when it was left */
	topics_open: number;
	/** What the plan skips because of a course grade, and because of the check's answers: two different things */
	skipped_by_grade: { modules: number; minutes: number };
	skipped_by_check: { modules: number; minutes: number };
	skills: {
		skill_id: string;
		name: string;
		importance: Importance;
		said: number | null;
		said_label: string;
		started_at: string | null;
		start_why: string | null;
		tested: {
			topic_id: string;
			name: string;
			asked: number;
			correct: number;
			outcome: "pass" | "miss" | "untested" | null;
			state: TopicState;
			reason: string;
			/** The questions answered wrong: what was asked, what the student chose, and the right answer */
			missed: { question_id: string; prompt: string; chosen: string; answer: string; why: string }[];
		}[];
		found: string;
		skipped: { topic: string; module: string; minutes: number; basis: string }[];
		skipped_minutes: number;
		kept_to_confirm: number;
		starts_from_basics: string[];
	}[];
}

export interface Graded {
	correct: boolean;
	correct_option_id: string;
	explanation: string | null;
	/** false: saved as practice, not as evidence (a repeat, a rushed answer, a question seen as a worked example) */
	counted?: boolean;
	why?: string | null;
}

// ── Roadmap ──────────────────────────────────────────────────────────────────

export interface PlanEntry {
	kind: "semester" | "goal" | "one_shot" | "extra";
	/** Semester self-study blocks: an id to mark them done */
	block_id?: string;
	title: string;
	minutes: number;
	module_id?: string;
	modules?: string[];
	task_id?: string;
	unit_id?: string;
	course_id?: string;
	topic_id?: string | null;
	skill_id?: string | null;
	class?: Importance;
	part?: string;
	done: boolean;
}

export interface PlanDay {
	date: string;
	kind: string;
	minutes: { available: number; semester: number; goal: number };
	entries: PlanEntry[];
}

export interface Change {
	module_id: string;
	title: string;
	change: string;
	reason: string;
	from: string[] | null;
	to: string[] | null;
}

export interface TodayView {
	today: string;
	version: number;
	summary: PlanSummary;
	day: PlanDay | null;
	upcoming: PlanDay[];
	missed: (PlanEntry & { date: string })[];
	missed_count: number;
}

export interface UpdatePreview {
	new_scores: number;
	changed: boolean;
	current: PlanSummary;
	proposed: PlanSummary;
	changes: Change[];
	changes_total: number;
}

/** How a route's preview is stored (handoff F-078): applying sends this id, and only this preview is applied.
 * "impossible" comes with the reason in `note`; an apply refused with 412 means the roadmap changed since. */
export interface StoredPreview {
	proposal_id: number | null;
	status: "pending" | "impossible" | null;
	note: string | null;
	alternatives: Proposal["alternatives"];
}

/** The roadmap changed since this preview was made: make a fresh one */
export const isStale = (e: unknown) => e instanceof ApiError && e.status === 412;

// ── Mastery ──────────────────────────────────────────────────────────────────

export type Band = "LOW" | "DEVELOPING" | "READY" | "PROVISIONAL" | "UNKNOWN";
export type GapBand = "SMALL" | "MODERATE" | "LARGE" | "UNKNOWN";
/** The six states of a topic (docs/personalisation, "Topic mastery") */
export type TopicState = "unknown" | "provisional" | "learning" | "mastered" | "stuck" | "refresh";

/** One rule or check. pass null means the evidence is missing, which is not a fail. */
export interface Rule {
	id: string;
	label: string;
	pass: boolean | null;
	detail: string;
	/** A goal check backed by a timed set: its kind, and whether one can be started now */
	kind?: string | null;
	available?: boolean;
	minutes?: number;
}

export interface TopicMastery {
	topic_id: string;
	name: string;
	required_level: number;
	shown_level: number;
	demonstrated: boolean;
	weak: boolean;
	weak_grade: boolean;
	state: TopicState;
	state_label: string;
	basis: "check" | "grade" | "inferred" | null;
	/** One line: why the topic is in this state */
	reason: string;
	gateway: boolean;
	p: number | null;
	band: Band;
	/** Counted answers, and how many of them were correct */
	items: number;
	correct: number;
	/** Answers saved as practice only (repeats, rushed, seen as a worked example) */
	practice: number;
	mastered_at: string | null;
	next_check: string | null;
	first_module_skipped: boolean;
	hands_on: { tasks: number; passed: boolean };
	/** What the student has shown: picked the right answer, explained it (half the marks), done it (70% of the tests) */
	shown_by: ("recognise" | "explain" | "do")[];
	/** A wrong answer given as "certain" that no later written or hands-on answer has put right */
	misconception: boolean;
	/** The only hands-on pass is a level-3 task passed at once with no run first: an explain question follows */
	unverified: boolean;
	/** Answers marked "certain" on this topic, and how many were right */
	certain: { answers: number; right: number };
	/** Hands-on and written tasks the bank has for this topic (the list is at /practice/tasks/<topic>) */
	task_count: number;
	/** quiz questions for the topic; 0: nothing to practise yet */
	quiz_count: number;
	modules_total: number;
	modules_finished: number;
	modules_left_minutes: number;
	evidence: { source: string; level: number; detail: string; at: string | null }[];
}

export interface SkillMastery {
	skill_id: string;
	name: string;
	importance: Importance;
	required_level: number;
	weight: number;
	shown: number | null;
	gap: number | null;
	gap_band: GapBand;
	status: "unknown" | "in_progress" | "mastered" | "refresh";
	/** Coverage, prerequisites, retention, transfer */
	rules: Rule[];
	/** No hands-on task in the bank for this skill: a timed quiz is its transfer evidence */
	can_take_quiz: boolean;
	topics_demonstrated: number;
	topics_mastered: number;
	topics_provisional: number;
	topics: TopicMastery[];
	modules_total: number;
	modules_finished: number;
	minutes_left: number;
}

export interface MasteryView {
	goal: { variant_id: string; name: string };
	today: string;
	gap: number | null;
	gap_band: GapBand;
	unknown_skills: string[];
	skills: SkillMastery[];
	/** Topics only the student's other goals need (strategy B15); shared topics appear once, under skills */
	other_goal_topics?: (TopicMastery & { skill_name: string })[];
	outside_goal_topics?: (TopicMastery & { skill_name: string })[];
	/** Blocking links into the goal's topics: to start `to` you need `from` up to `level` */
	prerequisites?: { from: string; to: string; level: number; name: string; in_goal: boolean }[];
	ready: { ready: boolean; passed: number; total: number; checks: Rule[] };
	counts: { counted: number; practice: number; rechecks_due: number; stuck: number; misconceptions: number };
	/** How well the student judges what they know: answers marked "certain", and how many were right */
	confidence: { certain: number; right: number };
}

/** Each goal skill's share shown (0-1) on two real dates (GET /api/me/mastery/compare); null = no evidence yet */
export interface MasteryCompare {
	goal: { variant_id: string; name: string };
	/** The first day that can be picked (onboarding) and the last (today) */
	earliest: string;
	today: string;
	from: string;
	to: string;
	skills: { skill_id: string; name: string; importance: Importance; from: number | null; to: number | null }[];
}

/** Interest strength of a goal (handoff F-064): PRIMARY only for the goal the student confirmed, when it leads at 0.50 or more */
export interface GoalInterest {
	pi: number;
	band: "PRIMARY" | "EXPLORING";
}

/** One goal's readiness from the same evidence (GET /api/me/mastery/goals, strategy B15) */
export interface GoalReadiness {
	variant_id: string;
	name: string;
	gap: number | null;
	gap_band: GapBand;
	unknown_skills: string[];
	largest_gaps: { skill: string; shown: number; necessity: number }[];
	shares_skills_with_primary: number | null;
	interest: GoalInterest | null;
}

export interface ActiveGoal extends GoalReadiness {
	/** 0 is the primary goal */
	rank: number;
	primary: boolean;
	hard_date: string;
	/** Part of the weekly goal time */
	share: number;
	/** In the current roadmap: null when the roadmap was made before this goal was added */
	plan: { status: "fits" | "does_not_fit"; finish_date: string | null; goal_minutes: number; shortfall_minutes: number } | null;
}

export interface GoalsView {
	goals: ActiveGoal[];
	/** Goals not taken yet */
	options: GoalReadiness[];
	interest: { K: number; leader: string | null; last_pivot: { from: string; to: string; at: string } | null; rules: { weights: Record<string, number>; decay_days: number; primary_bar: number } };
}

// ── Timed sets ───────────────────────────────────────────────────────────────

export interface SetItem {
	question_id: string;
	title: string;
	topic: string;
	kind: string;
	software: string;
	status: "open" | "answered" | "grading";
	score: number | null;
	chosen: string | null;
}

export interface SetView {
	id: number;
	kind: string;
	title: string;
	/** What a pass is, in words */
	bar: string;
	/** What the set is for: a skill's name (a skill's timed quiz) or the goal's name */
	ref_name: string;
	minutes: number;
	started_at: string;
	seconds_left: number;
	finished: boolean;
	grading: boolean;
	result: { score: number; passed: boolean; solved?: number; summary: string } | null;
	items: SetItem[];
	/** A timed quiz while it runs: its questions, answered on the set's own page */
	questions: Question[];
	review?: { question_id: string; prompt: string; options: { id: string; text: string }[]; chosen: string | null; answer: string; correct: boolean; why: string }[];
}

export interface SetList {
	running: SetView | null;
	finished: { id: number; kind: string; title: string; finished_at: string; result: { score: number; passed: boolean; summary: string } }[];
}

// ── Practice ─────────────────────────────────────────────────────────────────

export interface TopicPractice {
	topic_id: string;
	name: string;
	skill_id: string;
	skill: string;
	mcq_count: number;
	items: { id: string; kind: string; software: string; languages?: string[]; title: string; difficulty: string | null; last: { score: number | null; status: string } | null; story?: StoryPlace | null }[];
}

// ── The Practice page: every question, searched and filtered (docs/assessment/practice-library.md) ─────

export type LibraryKind = "mcq" | "written" | "practical";
export type LibraryMineState = "new" | "tried" | "passed";
/** What a row's button does: open the item; review an MCQ met before; wait for the check holding it to end; or
 * nothing yet, since an MCQ the student hasn't met comes up only in a check */
export type LibraryAction = "open" | "review" | "sealed" | "check";

export interface LibraryItem {
	id: string;
	kind: LibraryKind;
	software: string;
	languages: string[];
	level: number | null;
	title: string;
	topic_id: string;
	topic_name: string;
	skill_id: string;
	skill_name: string;
	story: { case_id: string; case_title: string; chapter?: number | null } | null;
	in_goal: boolean;
	mine: { state: LibraryMineState; score: number | null; at: string | null; grading: boolean; example: boolean };
	action: LibraryAction;
}

export interface LibraryOption {
	id: string;
	name: string;
	count: number;
}

export interface Library {
	total: number;
	offset: number;
	limit: number;
	/** The scope applied: a student with no goal yet always gets "all" */
	scope: "goal" | "all";
	has_goal: boolean;
	items: LibraryItem[];
	/** Each topic on this page, for its header */
	topics: Record<string, { state: TopicState; state_label: string; mcq: number; mcq_new: number }>;
	/** For each filter, how many questions each choice would give with every other filter applied */
	facets: { kind: Record<string, number>; software: Record<string, number>; language: Record<string, number>; level: Record<string, number>; mine: Record<string, number>; skill: LibraryOption[]; topic: LibraryOption[] };
	/** The same counts over every topic, before scope, search and filters: the most each choice can ever show (its count's slot) */
	most: { kind: Record<string, number>; software: Record<string, number>; language: Record<string, number>; level: Record<string, number>; mine: Record<string, number> };
}

/** An MCQ the student has met: their answers, the right one and why */
export interface McqReview {
	answers: { option_id: string; correct: boolean; counted: boolean; at: string }[];
	correct_option_id: string;
	explanation: string | null;
	/** shown to them as a worked example */
	example: boolean;
}

export interface Quiz {
	quiz_id: string;
	topic_id: string;
	topic_name: string;
	skill_id: string;
	skill_name: string;
	questions: Question[];
	/** How many of the questions the student has never met: only those can count as evidence */
	new: number;
}

export interface QuizGraded extends Graded {
	finished: boolean;
	score: number | null;
	answered: number;
	total: number;
	/** With the last answer: where the topic stands now */
	topic?: { state: TopicState; state_label: string; reason: string; task_count: number } | null;
}

export interface QuestionDetail extends Question {
	topic_name: string;
	skill_name: string;
	grader: { available: boolean; reason?: string | null; formats?: string[]; max_size_mb?: number; rubric?: { id: string; label: string; marks: number; description?: string }[]; files?: { name: string; size?: number }[] } | null;
	attempts: { id: number; status: string; score: number | null; created_at: string }[];
	/** A SQL story chapter: its hints revealed so far */
	story_hints?: StoryHints | null;
	/** An MCQ, opened to review it: only one the student has met */
	review?: McqReview | null;
}

export interface AttemptView {
	id: number;
	/** A run from the editor: sample tests only, not counted as evidence */
	run?: boolean;
	status: "pending" | "graded" | "failed";
	stage?: string;
	detail?: string;
	score?: number | null;
	result?: GraderResult | null;
	/** Only the first full submit of a task is evidence */
	counted?: boolean;
	why?: string | null;
	/** A story chapter that didn't match yet */
	story_help?: StoryHelp | null;
}

export interface GraderResult {
	report?: {
		total_marks: number;
		obtained_marks: number;
		percentage: number;
		criteria: { id: string; label: string; max_marks: number; awarded_marks: number; status: string; explanation?: string }[];
		warnings?: string[];
		app?: { name: string; version: string };
	};
	feedback?: { overall?: string } | null;
	visual?: {
		kind?: string;
		language?: Language;
		compiler?: { compiled: boolean; version?: string; warnings?: string | string[] | number; diagnostics?: string };
		tests?: { id: string; group: string; verdict: string; time_ms?: number; visible: boolean; input?: string; expected?: string; actual?: string; note?: string }[];
		/** SQL: one entry per dataset; only the sample one carries rows */
		datasets?: SqlDataset[];
		/** Notebook: each code cell as it ran */
		cells?: NotebookCell[];
		completed?: boolean;
	} | null;
	error?: { code: string; message: string };
}

/** What the grader measured from a DWSIM, FreeCAD or OpenFOAM submission, drawn under the task (components/sim-result.tsx) */
export type SimVisual = FlowsheetVisual | CadVisual | CfdVisual;
/** A result's visual when it is one of these (the grader's `visual` is typed loosely for the others) */
export const simVisual = (v: unknown): SimVisual | null => {
	const kind = (v as { kind?: unknown } | null)?.kind;
	return kind === "flowsheet" || kind === "cad" || kind === "cfd" ? (v as SimVisual) : null;
};
export interface FlowsheetVisual {
	kind: "flowsheet";
	nodes: { id: string; label: string; type: "material_stream" | "energy_stream" | "unit_op"; subtype?: string | null; x: number; y: number }[];
	edges: { id: string; source: string; target: string }[];
	streams: { tag: string; temperature_c: number | null; pressure_kpa: number | null; mass_flow_kg_h: number | null; molar_flow_kmol_h: number | null; vapor_fraction: number | null; composition: Record<string, number> }[];
	unit_ops: { tag: string; type: string | null; details: Record<string, unknown> }[];
}
export interface CadVisual {
	kind: "cad";
	/** The grader's own path; the page asks the API for it (learnApi.previewUrl) */
	preview_url: string | null;
}
export interface ChartSeries {
	label: string;
	points: [number, number][];
	style?: "line" | "points";
}
export interface CfdVisual {
	kind: "cfd";
	solver: string | null;
	version: string | null;
	mesh: { cells: number | null; ok: boolean | null; max_non_orthogonality: number | null; max_skewness?: number | null; max_aspect_ratio?: number | null };
	run: { completed: boolean | null; converged: boolean | null; steps: number | null; wall_s: number | null; courant_max: number | null; final_residuals: Record<string, number>; message: string | null };
	/** Initial residual per field, by iteration or time step */
	residuals: Record<string, [number, number][]>;
	profiles: { name: string; x_label: string; y_label: string; series: ChartSeries[] }[];
}

export interface SqlTable {
	columns: string[];
	rows: unknown[][];
	total: number;
}

export interface SqlDataset {
	group: string;
	visible: boolean;
	verdict: string;
	time_ms?: number;
	note?: string | null;
	error?: string | null;
	expected?: SqlTable;
	actual?: SqlTable;
}

export interface NotebookCell {
	index: number | null;
	status: string;
	output: string;
	result?: string | null;
	error?: string | null;
	images?: string[];
}

export type PlaygroundTool = "cpp" | "python" | "sql" | "notebook";

export interface PlaygroundInfo {
	available: boolean;
	reason?: string;
	datasets: string[];
}

export type PlaygroundOutput =
	| {
			kind: "program";
			language: Language;
			version?: string;
			compiled: boolean;
			diagnostics: string;
			/** ok | runtime_error | time_limit | memory_limit | output_limit (null if it didn't compile) */
			status: string | null;
			exit_code?: number | null;
			signal?: number | null;
			time_ms?: number;
			memory_mb?: number;
			stdout: string;
			stderr: string;
	  }
	| {
			kind: "sql";
			version?: string;
			status: string;
			error: string | null;
			columns: string[];
			rows: unknown[][];
			truncated: boolean;
			statements: { sql: string; type: string; rows: number | null }[];
			time_ms?: number;
	  }
	| { kind: "notebook"; version?: string; completed: boolean; cells: NotebookCell[] };

export interface PlaygroundRun {
	status: "pending" | "done" | "failed";
	stage?: string;
	output?: PlaygroundOutput;
	error?: string;
}

// ── Checks (docs/assessment/mastery-checks.md): the ladder that replaced the quiz ─────

/** testout: after a strongly passed course, a short check that keeps the topic's modules off the roadmap when passed */
export type CheckPurpose = "daily" | "weekly" | "recheck" | "checkpoint" | "prove" | "practice" | "testout";
/** How sure the student was of an MCQ answer: 0 guessing, 1 fairly sure, 2 certain */
export type Confidence = 0 | 1 | 2;
/** How a written answer was entered, measured on the page: the share pasted in, and the typing speed */
export interface TypingSignals {
	paste_share: number;
	cps: number;
}
/** A written answer passes at half its marks; a hands-on task at 70% (api/answers.py) */
export const passMark = (kind: string) => (kind === "written" ? 0.5 : 0.7);

export interface CheckAsked {
	question_id: string;
	kind: "mcq" | "written" | "practical";
	/** 1 recognise, 2 explain, 3 do */
	rung: 1 | 2 | 3;
	title: string;
	level: number | null;
	score: number;
	counted: boolean;
	why?: string;
	chosen?: string;
	answer?: string;
	/** an MCQ's options, kept with the answer for the result screen */
	options?: { id: string; text: string }[];
	explanation?: string;
	criteria?: WrittenGrade["criteria"];
	feedback?: string;
	confidence?: Confidence;
	attempt_id?: number;
}
export interface Check {
	check_id: number;
	topic_id: string;
	topic_name: string;
	skill_id: string;
	skill_name: string;
	purpose: CheckPurpose;
	task_id: string | null;
	status: "open" | "grading" | "done" | "abandoned";
	rung: 1 | 2 | 3;
	estimate: number;
	budget_min: number;
	spent_min: number;
	/** rung -> why it had nothing to ask */
	skipped: Record<string, string>;
	ended: "done" | "struggling" | "time" | "no_items" | "stopped" | null;
	asked: CheckAsked[];
	item: Question | null;
	/** a practical waiting for the grader */
	attempt_id: number | null;
	/** show the "how sure are you?" buttons */
	confidence: boolean;
	error: string | null;
	result?: {
		score: number;
		shown_by: ("recognise" | "explain" | "do")[];
		/** the roadmap step this check was for is done */
		ticked: boolean;
		/** a test-out check: passed, and the course level it tested up to */
		tested_out?: boolean;
		level?: number;
		topic: { state: string; state_label: string; reason: string; estimate: number | null; misconception: boolean; task_count: number };
	};
}
export interface CheckStart {
	/** left out: the topic of `task_id`, a module */
	topic_id?: string;
	purpose?: CheckPurpose;
	task_id?: string;
	count?: number;
	/** a module's check: active minutes already spent on the module */
	activity_minutes?: number;
}

export interface WrittenGrade {
	score: number;
	feedback: string;
	criteria: { criterion: string; met: string; comment: string }[];
	/** With a marking guide: the points found, out of how many */
	points?: number;
	out_of?: number;
	counted?: boolean;
	why?: string | null;
}

// ── Chat ─────────────────────────────────────────────────────────────────────

export type RejectReason = "too_much_work" | "not_interested" | "already_know" | "wrong_time" | "other";

export interface Proposal {
	id: number;
	status: "pending" | "accepted" | "rejected" | "stale" | "impossible";
	label: string;
	before: PlanSummary;
	after: PlanSummary;
	changes: Change[];
	moved: number;
	note: string | null;
	/** The change's kind (the tool that made it), the reason given if it was turned down, and the lock it set */
	tool?: string | null;
	reject_reason?: RejectReason | null;
	lock_id?: number;
	/** Turned down as "I already know it", about one topic: the short check offered instead (B14) */
	check_offer?: { topic_id: string; name: string } | null;
	/** How much it moves the work planned for the next 14 days (handoff F-087) */
	disruption?: { score: number; band: "minor" | "moderate" | "major" } | null;
	alternatives: {
		fit_options?: { more_minutes_per_day: number | null; later_date: string | null };
		compress?: PlanSummary & { dropped: number; shortened: number; note: string | null };
		/** What the student can do when the checker refused the result (B15) */
		fixes?: string[];
	} | null;
}

export interface ChatMessage {
	id: number;
	session_id: number;
	role: "user" | "assistant";
	content: string;
	created_at: string;
	proposal: Proposal | null;
	/** "Where to learn it" lists the buddy found for this reply */
	cards?: ResourceCard[];
}

/** A past conversation, for My Buddy's History */
export interface ChatSession {
	id: number;
	started_at: string;
	last_at: string;
	messages: number;
	first: string;
	/** The name the student gave it; null shows `first` */
	title: string | null;
}

/** The longest name a conversation can be given */
export const CHAT_TITLE_MAX = 80;

export interface ChatView {
	enabled: boolean;
	session_id: number;
	/** The current conversation only; past ones are in `sessions` */
	messages: ChatMessage[];
	sessions: ChatSession[];
}

/** The page the buddy was opened from, sent with a message so "this" means that page */
export interface ChatPage {
	path: string;
	label: string;
	activity?: string;
}

/** How the student sounds in their message (api/feelings.py): "words" at once, "model" a moment later and final */
export type Feeling = "sad" | "stressed" | "frustrated" | "tired" | "confused" | "happy" | "neutral";
/** A helpline the buddy shows with its reply when a message suggests a crisis */
export type Helpline = { name: string; phone: string; alt: string; note: string };
export type ChatEvent =
	| { type: "text"; data: string }
	/** take back the text shown so far: it wrote a change out instead of making the card, and is asked again */
	| { type: "replace"; data: string }
	| { type: "tool"; data: string }
	| { type: "proposal"; data: Proposal }
	| { type: "resources"; data: ResourceCard }
	| { type: "mood"; data: { feeling: Feeling; source: "words" | "model" } }
	| { type: "support"; data: Helpline }
	| { type: "done"; data: unknown }
	| { type: "error"; data: string };

/** Sends a message and calls `onEvent` for each server-sent event as it arrives. */
export async function streamChat(message: string, onEvent: (e: ChatEvent) => void, page?: ChatPage): Promise<void> {
	let res: Response;
	try {
		res = await fetch(`${BASE_URL}/api/me/chat`, {
			method: "POST",
			credentials: "include",
			headers: { "Content-Type": "application/json" },
			body: JSON.stringify({ message, page }),
		});
	} catch {
		throw new ApiError(0, "Can't reach the server.");
	}
	if (!res.ok || !res.body) {
		const data = (await res.json().catch(() => null)) as { detail?: string } | null;
		throw new ApiError(res.status, data?.detail ?? `Request failed (${res.status})`);
	}
	const reader = res.body.getReader();
	const decoder = new TextDecoder();
	let buffer = "";
	for (;;) {
		const { value, done } = await reader.read();
		if (done) break;
		buffer += decoder.decode(value, { stream: true });
		let cut;
		while ((cut = buffer.indexOf("\n\n")) >= 0) {
			const block = buffer.slice(0, cut);
			buffer = buffer.slice(cut + 2);
			const type = /^event: (.*)$/m.exec(block)?.[1];
			const data = /^data: (.*)$/m.exec(block)?.[1];
			if (type && data !== undefined) onEvent({ type, data: JSON.parse(data) } as ChatEvent);
		}
	}
}

// ── Endpoints ────────────────────────────────────────────────────────────────

export const learnApi = {
	onboarding: () => request<OnboardingState>("/api/me/onboarding"),
	saveSettings: (body: SettingsUpdate) => request<{ status: string }>("/api/me/onboarding/settings", { method: "PUT", body }),
	previewDate: (hard_date: string) => request<DatePreview>("/api/me/onboarding/preview", { method: "POST", body: { hard_date } }),
	diagStart: () => request<DiagView>("/api/me/onboarding/diagnostic/start", { method: "POST" }),
	diagAnswer: (question_id: string, option_id: string, response_ms: number) =>
		request<DiagView>("/api/me/onboarding/diagnostic/answer", { method: "POST", body: { question_id, option_id, response_ms } }),
	diagRestart: () => request<DiagView>("/api/me/onboarding/diagnostic/restart", { method: "POST" }),
	/** The skill check as it stands; 404 when it was never started */
	diagGet: () => request<DiagView>("/api/me/onboarding/diagnostic"),
	diagSummary: () => request<DiagSummary>("/api/me/onboarding/diagnostic/summary"),
	finish: () => request<{ summary: PlanSummary | null; guidance_only?: boolean }>("/api/me/onboarding/finish", { method: "POST" }),

	planMap: () => request<unknown>("/api/me/plan/map"),
	today: () => request<TodayView>("/api/me/today"),
	done: (body: { module_id?: string; task_id?: string; unit_id?: string; spent_minutes?: number }) => request<{ status: string }>("/api/me/plan/done", { method: "POST", body }),
	/** Read-only: would an update change anything? (Home asks on every visit) */
	updatePreview: () => request<UpdatePreview>("/api/me/plan/update"),
	/** The update as a stored preview, to apply with applyUpdate */
	previewUpdate: () => request<UpdatePreview & StoredPreview>("/api/me/plan/update/preview", { method: "POST" }),
	applyUpdate: (proposal_id: number) => request<{ summary: PlanSummary }>("/api/me/plan/update", { method: "POST", body: { proposal_id } }),
	courseBlock: (block_id: string, done: boolean) => request<{ status: string }>("/api/me/plan/course-block", { method: "POST", body: { block_id, done } }),

	mastery: () => request<MasteryView>("/api/me/mastery"),
	/** Skill levels on two days (YYYY-MM-DD); left out, they are onboarding and today */
	masteryCompare: (start?: string, end?: string) => {
		const query = new URLSearchParams({ ...(start ? { start } : {}), ...(end ? { end } : {}) });
		return request<MasteryCompare>(`/api/me/mastery/compare${query.size ? `?${query}` : ""}`);
	},

	/** Every goal the student works towards: readiness, share, date, roadmap status and interest strength (B15) */
	masteryGoals: () => request<GoalsView>("/api/me/mastery/goals"),
	/** The student chose to look at a goal: a small interest signal, counted once a day per goal; never changes the goal */
	exploreGoal: (variant_id: string, what: "comparison" | "opportunities") => request<{ counted: boolean }>(`/api/me/goals/${encodeURIComponent(variant_id)}/explore`, { method: "POST", body: { what } }),

	sets: () => request<SetList>("/api/me/sets"),
	startSet: (kind: string, skill_id?: string) => request<SetView>("/api/me/sets", { method: "POST", body: { kind, skill_id } }),
	set: (id: number) => request<SetView>(`/api/me/sets/${id}`),
	/** response_ms: from the question being shown to this answer, so a rushed guess does not count */
	answerSet: (id: number, question_id: string, option_id: string, response_ms?: number) =>
		request<{ saved: boolean }>(`/api/me/sets/${id}/answer`, { method: "POST", body: { question_id, option_id, response_ms } }),
	finishSet: (id: number) => request<SetView>(`/api/me/sets/${id}/finish`, { method: "POST" }),

	practiceTopic: (id: string) => request<TopicPractice>(`/api/me/practice/topics/${encodeURIComponent(id)}`),
	/** Every question, searched and filtered: the Practice page's query string, passed on as it is */
	library: (query: URLSearchParams) => request<Library>(`/api/me/practice/library?${query}`),
	/** Answer a met MCQ again: saved as practice, never counted; the answer comes back at once */
	answerMcq: (id: string, option_id: string, response_ms: number) =>
		request<Graded & { review: McqReview }>(`/api/me/questions/${encodeURIComponent(id)}/mcq`, { method: "POST", body: { option_id, response_ms } }),
	/** The SQL story cases, each chapter with this student's state and the clues of solved ones */
	cases: () => request<StoryCase[]>("/api/me/practice/cases"),
	/** One case's room: chapters, tables, and what solving them has revealed */
	caseRoom: (caseId: string) => request<CaseRoom>(`/api/me/practice/cases/${encodeURIComponent(caseId)}`),
	/** A story chapter's next hint (it lowers the case score until the chapter is solved) */
	revealHint: (questionId: string) => request<StoryHints>(`/api/me/questions/${encodeURIComponent(questionId)}/hint`, { method: "POST" }),
	/** A task's downloadable file as text (the room's Peek reads a table's sample CSV) */
	fileText: async (id: string, name: string): Promise<string> => {
		const res = await fetch(`${BASE_URL}/api/me/questions/${encodeURIComponent(id)}/files/${encodeURIComponent(name)}`, { credentials: "include" });
		if (!res.ok) throw new ApiError(res.status, `Couldn't load ${name} (${res.status})`);
		return res.text();
	},
	/** Without `count`, the student's session length (onboarding's practice settings) decides */
	startQuiz: (topic_id: string, count?: number, task_id?: string) => request<Quiz>("/api/me/quiz", { method: "POST", body: { topic_id, count, task_id } }),
	answerQuiz: (quiz_id: string, question_id: string, option_id: string, response_ms: number) =>
		request<QuizGraded>(`/api/me/quiz/${quiz_id}/answer`, { method: "POST", body: { question_id, option_id, response_ms } }),
	question: (id: string) => request<QuestionDetail>(`/api/me/questions/${encodeURIComponent(id)}`),
	fileUrl: (id: string, name: string) => `${BASE_URL}/api/me/questions/${encodeURIComponent(id)}/files/${encodeURIComponent(name)}`,
	submit: async (id: string, file: File): Promise<{ attempt_id: number }> => {
		const form = new FormData();
		form.append("file", file);
		const res = await fetch(`${BASE_URL}/api/me/questions/${encodeURIComponent(id)}/submit`, { method: "POST", credentials: "include", body: form });
		const data = (await res.json().catch(() => null)) as { detail?: string; attempt_id?: number } | null;
		if (!res.ok) throw new ApiError(res.status, data?.detail ?? `Upload failed (${res.status})`);
		return data as { attempt_id: number };
	},
	code: (id: string, code: string, mode: "run" | "submit", language?: Language) =>
		request<{ attempt_id: number; mode: string }>(`/api/me/questions/${encodeURIComponent(id)}/code`, { method: "POST", body: { code, mode, language } }),
	attempt: (id: number) => request<AttemptView>(`/api/me/attempts/${id}`),
	/** A graded CAD submission's model, as STL */
	previewUrl: (attemptId: number) => `${BASE_URL}/api/me/attempts/${attemptId}/preview`,
	written: (id: string, text: string, signals?: TypingSignals) => request<WrittenGrade>(`/api/me/questions/${encodeURIComponent(id)}/written`, { method: "POST", body: { text, signals } }),

	/** Start a check, or pick up the open one for the same topic, purpose and task */
	startCheck: (body: CheckStart) => request<Check>("/api/me/checks", { method: "POST", body }),
	check: (id: number) => request<Check>(`/api/me/checks/${id}`),
	answerCheck: (
		id: number,
		body: { question_id: string; option_id?: string; response_ms?: number; confidence?: Confidence; text?: string; signals?: TypingSignals },
	) => request<Check>(`/api/me/checks/${id}/answer`, { method: "POST", body }),
	/** The check's practical was submitted on its task page */
	submitCheck: (id: number, attempt_id: number) => request<Check>(`/api/me/checks/${id}/submit`, { method: "POST", body: { attempt_id } }),
	finishCheck: (id: number) => request<Check>(`/api/me/checks/${id}/finish`, { method: "POST" }),

	playground: () => request<PlaygroundInfo>("/api/me/playground"),
	playgroundRun: (tool: PlaygroundTool, code: string, stdin: string, dataset: string) =>
		request<{ token: string }>("/api/me/playground/runs", { method: "POST", body: { tool, code, stdin, dataset } }),
	playgroundPoll: (token: string) => request<PlaygroundRun>(`/api/me/playground/runs/${encodeURIComponent(token)}`),

	chat: () => request<ChatView>("/api/me/chat"),
	newChat: () => request<{ session_id: number }>("/api/me/chat/new", { method: "POST" }),
	/** Clear buddy memory (Profile): what it remembers about the student and every conversation */
	forgetChat: () => request<{ status: string }>("/api/me/chat", { method: "DELETE" }),
	renameChat: (id: number, title: string) => request<{ id: number; title: string | null }>(`/api/me/chat/sessions/${id}`, { method: "PATCH", body: { title } }),
	openChat: (id: number) => request<{ session_id: number; messages: ChatMessage[] }>(`/api/me/chat/sessions/${id}/open`, { method: "POST" }),
	decide: (id: number, accept: boolean, reject?: { reason?: RejectReason; rule_out?: boolean }) =>
		request<{ status: string; reason?: RejectReason | null; lock?: { id: number; course_id: string } | null; check_offer?: Proposal["check_offer"] }>(`/api/me/proposals/${id}`, { method: "POST", body: { accept, ...reject } }),
	/** A change that doesn't fit, with one of its own alternatives, as one new card (B15) */
	withFit: (id: number, fit: Fit) => request<Proposal>(`/api/me/proposals/${id}/fit`, { method: "POST", body: fit }),
	/** Let a course the student ruled out back into later previews */
	releaseLock: (id: number) => request<void>(`/api/me/locks/${id}`, { method: "DELETE" }),
};

// ── Formatting ───────────────────────────────────────────────────────────────

export const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

export function hm(minutes: number): string {
	const h = Math.floor(minutes / 60);
	const m = Math.round(minutes % 60);
	if (!h) return `${m}m`;
	return m ? `${h}h ${m}m` : `${h}h`;
}

export function fmtDate(iso: string | null | undefined): string {
	if (!iso) return "—";
	const d = new Date(`${iso.slice(0, 10)}T00:00:00`);
	return d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

export function fmtDay(iso: string): string {
	const d = new Date(`${iso.slice(0, 10)}T00:00:00`);
	return d.toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" });
}
