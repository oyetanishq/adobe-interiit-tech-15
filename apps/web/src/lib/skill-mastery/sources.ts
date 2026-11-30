import type { StudentProfile } from "@/lib/api";
import type { OnboardingState } from "@/lib/learn";
import { CATALOGUE, type Skill as OpportunitySkill } from "@/lib/opportunities/catalogue";
import type { Decisions } from "@/lib/opportunities/radar";
import type { TransferCredit } from "@/lib/transfer-credits";
import type { Catalogue } from "./catalogue";

export const EXPERIENCE_TYPES = {
	project: "Project",
	resume: "Résumé experience",
	coding: "Coding activity",
	training: "Previous learning",
	familiarity: "Skill familiarity",
} as const;

export type ExperienceKind = keyof typeof EXPERIENCE_TYPES;
export type Experience = { id: string; track: string; skill: string; kind: ExperienceKind; title: string; url?: string };
export type EvidenceSource = {
	id: string;
	kind: "course" | "transfer" | "onboarding" | "opportunity" | ExperienceKind;
	title: string;
	detail: string;
	semester?: number;
	url?: string;
};
type Subject = { domain?: string; skill?: string };
export type StartingPoint = {
	courses: EvidenceSource[];
	transfers: EvidenceSource[];
	onboarding: EvidenceSource[];
	projects: EvidenceSource[];
	bySkill: ReadonlyMap<string, EvidenceSource[]>;
	byDomain: ReadonlyMap<string, EvidenceSource[]>;
};

export const normalizeSubject = (name: string) => name.toLowerCase().replace(/[&]/g, " and ").replace(/[^a-z0-9+#]+/g, " ").trim();

const SDE_COURSES: [string[], Subject][] = [
	[["computer programming", "intro to programming", "introduction to programming", "programming fundamentals"], { domain: "Programming" }],
	[["python programming", "programming in python", "programming data structures and algorithms using python"], { skill: "python_core_programming" }],
	[["c programming", "programming in c"], { skill: "c_and_memory_basics" }],
	[["data structures", "data structures and algorithms", "design and analysis of algorithms"], { domain: "Data structures and algorithms" }],
	[["object oriented programming"], { domain: "Programming" }],
	[["software engineering", "software engineering principles"], { domain: "Software engineering" }],
	[["operating systems", "operating system", "introduction to operating systems"], { skill: "computer_systems_intro" }],
	[["computer networks", "data communication and computer networks"], { skill: "networking_fundamentals" }],
	[["dbms", "database management systems", "database systems", "introduction to databases"], { skill: "databases_and_sql" }],
	[["web development", "web technologies"], { domain: "Web development" }],
];
const AIML_COURSES: [string[], Subject][] = [
	[["linear algebra", "introduction to linear algebra"], { skill: "linear_algebra_core" }],
	[["probability and statistics", "statistics", "calculus", "engineering mathematics"], { domain: "Math & statistics" }],
	[["python programming", "programming in python", "python for data science"], { skill: "python_programming" }],
	[["database management systems", "dbms", "sql"], { skill: "sql_databases" }],
	[["machine learning", "introduction to machine learning"], { skill: "ml_fundamentals" }],
	[["deep learning"], { domain: "Deep learning" }],
	[["natural language processing"], { domain: "NLP & LLMs" }],
];

const RATING_DOMAINS: Record<string, Record<string, string>> = {
	sde: {
		programming: "Programming", dsa: "Data structures and algorithms", ood: "Programming",
		version_control_tooling: "Software engineering", backend_delivery: "Software engineering",
		databases_sql: "Systems and databases", operating_systems: "Operating systems",
		networks: "Computer networks", web_backend: "Web development",
	},
	aiml: { programming: "Python & data", databases_sql: "Python & data", ml: "Classical ML", deep_learning: "Deep learning", nlp: "NLP & LLMs" },
};

const PROJECT_DOMAINS: Partial<Record<OpportunitySkill, string>> = {
	programming: "Programming", version_control_tooling: "Software engineering", dsa: "Data structures and algorithms",
	web_backend: "Web development", backend_delivery: "Software engineering",
};

function subjectFor(catalogue: Catalogue, track: string, name: string): Subject | undefined {
	const normalized = normalizeSubject(name);
	const rules = track === "aiml" ? AIML_COURSES : SDE_COURSES;
	const match = rules.find(([names]) => names.includes(normalized))?.[1];
	if (match) return match;
	const exact = catalogue.skills.find((skill) => normalizeSubject(skill.label) === normalized);
	const domain = catalogue.domains.find((label) => normalizeSubject(label) === normalized);
	return exact ? { skill: exact.id } : domain ? { domain } : undefined;
}

export function studySources(profile?: StudentProfile): EvidenceSource[] {
	const current = profile?.profile?.current_semester;
	return (profile?.record?.semesters ?? [])
		.filter((term) => current === undefined || term.semester <= current)
		.flatMap(({ semester, courses }) => {
			const recorded = courses.filter((course) => course.course_id && course.status !== "not chosen" && (course.row_id != null || course.grade));
			return recorded.map((course) => ({
				id: `course:${semester}:${course.course_id}:${course.attempt}`,
				kind: "course" as const,
				title: course.name,
				detail: `Semester ${semester}${course.grade ? ` · Grade ${course.grade}` : course.status === "in progress" ? " · In progress" : ""}`,
				semester,
			}));
		})
		.sort((a, b) => (b.semester ?? 0) - (a.semester ?? 0));
}

export function buildStartingPoint(catalogue: Catalogue, track: string, profile: StudentProfile | undefined, setup: OnboardingState | undefined, credits: TransferCredit[], experience: Experience[], decisions: Decisions): StartingPoint {
	const courses = studySources(profile);
	const transfers = credits.map(({ id, course, provider }): EvidenceSource => ({ id: `transfer:${id}`, kind: "transfer", title: course, detail: provider }));
	const onboarding: EvidenceSource[] = [];
	const projects: EvidenceSource[] = [];
	const bySkill = new Map<string, EvidenceSource[]>();
	const byDomain = new Map<string, EvidenceSource[]>();
	const add = (source: EvidenceSource, subject?: Subject) => {
		const skill = subject?.skill ? catalogue.byId.get(subject.skill) : undefined;
		const domain = skill?.domain ?? subject?.domain;
		if (skill) bySkill.set(skill.id, [...(bySkill.get(skill.id) ?? []), source]);
		if (domain && catalogue.byDomain.has(domain)) byDomain.set(domain, [...(byDomain.get(domain) ?? []), source]);
	};
	for (const course of [...courses, ...transfers]) add(course, subjectFor(catalogue, track, course.title));
	const confidence = setup?.settings.skill_confidence ?? {};
	const ratings = setup?.settings.self_rating ?? {};
	const labels = new Map(setup?.goals.flatMap((goal) => goal.skills.map((skill) => [skill.skill_id, skill.name] as const)));
	for (const id of new Set([...Object.keys(ratings), ...Object.keys(confidence)])) {
		const reported = confidence[id] === undefined ? ratings[id] === "some" || ratings[id] === "confident" : confidence[id] > 0;
		if (!reported) continue;
		const name = labels.get(id) ?? catalogue.byId.get(id)?.label;
		const domain = RATING_DOMAINS[track]?.[id];
		const subject = catalogue.byId.has(id) ? { skill: id } : domain ? { domain } : name ? subjectFor(catalogue, track, name) : undefined;
		const source: EvidenceSource = { id: `onboarding:${id}`, kind: "onboarding", title: name ?? domain ?? id.replaceAll("_", " "), detail: "Familiarity reported during onboarding" };
		onboarding.push(source);
		add(source, subject);
	}
	for (const entry of experience) {
		if (entry.track !== track) continue;
		add({ ...entry, detail: `${EXPERIENCE_TYPES[entry.kind]} · Added by you` }, { skill: entry.skill });
	}
	if (track === "sde") for (const item of CATALOGUE) {
		const outcome = decisions[item.id]?.outcome;
		if (!outcome || outcome.status === "registered" || !outcome.link || item.demo) continue;
		const url = experienceUrl(outcome.link);
		if (!url) continue;
		const source: EvidenceSource = { id: `opportunity:${item.id}`, kind: "opportunity", title: item.name, detail: "Outcome logged in Opportunities", url };
		projects.push(source);
		const domains = new Set(item.exercises.flatMap((skill) => PROJECT_DOMAINS[skill] ?? []));
		for (const domain of domains) add(source, { domain });
	}
	return { courses, transfers, onboarding, projects, bySkill, byDomain };
}

export const isStudy = (source: EvidenceSource) => source.kind === "course" || source.kind === "transfer" || source.kind === "training";

export function experienceUrl(raw: string): string | undefined {
	try {
		const url = new URL(raw);
		if ((url.protocol === "https:" || url.protocol === "http:") && !url.username && !url.password) return url.href;
	} catch { /* The form reports invalid URLs and stored links are optional. */ }
}
