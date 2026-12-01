/** Project Studio (routes/studio.py, docs/fork-redesign Phase 6): projects, professors and openings, and the email draft to apply. */
import type { GoalFit } from "@/lib/acads";
import { request } from "@/lib/api";

export interface SkillUse {
	skill_id: string;
	name: string;
	/** One of the student's goal skills */
	in_goal: boolean;
}

export interface Prerequisite {
	course_id: string;
	name: string;
	/** By the student's record: passed (true), not passed (false), or unknown (null: no grade yet, or the record can't say) */
	passed: boolean | null;
	detail?: string;
}

export interface PersonRef {
	id: string;
	name: string;
	role: string;
	department: string;
	email: string;
}

interface Common {
	id: string;
	skills: SkillUse[];
	/** How many of the student's goal skills it uses */
	goal_skills: number;
	/** Goal fit (api/fit.item_fit): the share of what is left for the goal in the goal skills it uses, as the
	 * Opportunities page works it out. null with no goal */
	fit: GoalFit | null;
	prerequisites: Prerequisite[];
}

export interface Project extends Common {
	/** A project idea a professor offers, or a funded project at the institute that takes student assistants */
	kind: "project" | "institutional";
	title: string;
	description: string;
	overview: string;
	type: string;
	difficulty: string;
	weeks: number;
	hours: number;
	lab: string;
	software: string[];
	tags: string[];
	professors: PersonRef[];
	deliverables: string[];
	resources: string[];
	roadmap: [string, string][];
	positions?: number;
	sponsor?: string;
	funding?: string;
	duration?: string;
}

export interface Professor extends Common {
	name: string;
	role: string;
	department: string;
	email: string;
	interests: string[];
	overview: string;
	education: string[];
	prep: string;
	/** Ids of the projects they offer or lead */
	projects: string[];
}

export interface Opening extends Common {
	kind: "internship" | "research";
	title: string;
	organisation: string;
	location: string;
	duration: string;
	stipend: string;
	apply_by: string;
	description: string;
	overview: string;
	tags: string[];
	eligibility: string;
	documents: string[];
	contact: { name: string; email: string };
}

export interface StudioStudent {
	name: string;
	email: string;
	programme: string | null;
	semester: number | null;
	roll_no: string | null;
}

export interface StudioView {
	student: StudioStudent;
	goal: string | null;
	projects: Project[];
	professors: Professor[];
	openings: Opening[];
	placeholder: boolean;
}

export type StudioItem = { type: "project"; item: Project } | { type: "professor"; item: Professor } | { type: "opening"; item: Opening };

export const studioApi = {
	view: () => request<StudioView>("/api/me/studio"),
};

/** Every item in one list, to search and to open by id */
export function allItems(view: StudioView): StudioItem[] {
	return [
		...view.projects.map((item) => ({ type: "project" as const, item })),
		...view.professors.map((item) => ({ type: "professor" as const, item })),
		...view.openings.map((item) => ({ type: "opening" as const, item })),
	];
}

export const titleOf = (x: StudioItem) => (x.type === "professor" ? x.item.name : x.item.title);
export const hrefOf = (x: StudioItem) => `/opportunities/${x.item.id}`;

/** "Dr. Ananya Mehta" -> "AM" */
export function initials(name: string): string {
	const words = name.replace(/^(Dr|Prof|Mr|Ms|Mrs)\.?\s+/i, "").split(/\s+/).filter(Boolean);
	return ((words[0]?.[0] ?? "") + (words.length > 1 ? words[words.length - 1][0] : "")).toUpperCase();
}

const mailto = (to: string[], subject: string, body: string) => `mailto:${to.join(",")}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`;
const names = (xs: string[]) => (xs.length < 2 ? xs.join("") : `${xs.slice(0, -1).join(", ")} and ${xs[xs.length - 1]}`);

function intro(s: StudioStudent): string {
	const where = [s.semester ? `a semester ${s.semester} student` : "a student", s.programme ? `of ${s.programme}` : ""].filter(Boolean).join(" ");
	return `I am ${s.name}, ${where}${s.roll_no ? ` (roll number ${s.roll_no})` : ""}.`;
}

function signature(s: StudioStudent): string {
	return `Thank you for your time.\n\nRegards,\n${s.name}\n${s.email}`;
}

function passed(x: { prerequisites: Prerequisite[] }): string {
	const done = x.prerequisites.filter((p) => p.passed === true).map((p) => p.name);
	return done.length ? `I have completed ${names(done)}.\n\n` : "";
}

/** Who to write to for an item, and the email draft to apply: the student adds their own reasons and attachments */
export function application(x: StudioItem, s: StudioStudent): { to: string[]; names: string; href: string } {
	if (x.type === "project") {
		const p = x.item;
		const to = p.professors.map((q) => q.email);
		const who = p.professors.map((q) => q.name);
		const role = p.kind === "institutional" ? " as a student assistant" : "";
		const body = `Dear ${names(who)},\n\n${intro(s)} I would like to apply for "${p.title}"${role}.\n\n[A line or two on why this project interests you, and anything related you have done.]\n\n${passed(p)}I have attached my CV and transcript, and would be glad to meet at a time that suits you.\n\n${signature(s)}`;
		return { to, names: names(who), href: mailto(to, `Application: ${p.title}`, body) };
	}
	if (x.type === "professor") {
		const p = x.item;
		const body = `Dear ${p.name},\n\n${intro(s)} I am interested in your work on ${names(p.interests.slice(0, 2).map((i) => i.toLowerCase()))}, and would like to ask whether you take students for projects.\n\n[What drew you to ${p.name}’s work, and one question about it.]\n\nI have attached my CV and transcript.\n\n${signature(s)}`;
		return { to: [p.email], names: p.name, href: mailto([p.email], `Working with your group: ${s.name}`, body) };
	}
	const o = x.item;
	const docs = o.documents.length ? `I have attached: ${o.documents.join("; ")}.\n\n` : "";
	const body = `Dear ${o.contact.name},\n\n${intro(s)} I would like to apply for the ${o.title} at ${o.organisation}.\n\n[A line or two on why this interests you, and anything related you have done.]\n\n${passed(o)}${docs}${signature(s)}`;
	return { to: [o.contact.email], names: o.contact.name, href: mailto([o.contact.email], `Application: ${o.title}`, body) };
}
