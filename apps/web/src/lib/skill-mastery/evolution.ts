import type { Plan } from "@/components/journey-map/plan";
import type { StudentProfile } from "@/lib/api";
import type { MasteryView, OnboardingState, TopicMastery } from "@/lib/learn";
import type { Catalogue, Track } from "./catalogue";
import { progressFor, type ProgressBySkill } from "./progress";
import type { EvidenceSource, StartingPoint } from "./sources";

export type CapabilityAxis = {
	domain: string;
	label: string;
	color: string;
};

export type CapabilityStage = {
	id: string;
	semester: number;
	label: string;
	shortLabel: string;
	current?: boolean;
	planned?: boolean;
	coverage: number[];
};

const TRACK_AXES: Record<string, CapabilityAxis[]> = {
	sde: [
		{ domain: "Programming", label: "Programming", color: "#4175d6" },
		{ domain: "Data structures and algorithms", label: "DSA", color: "#4175d6" },
		{ domain: "Software engineering", label: "Software engineering", color: "#4175d6" },
		{ domain: "Operating systems", label: "Operating systems", color: "#4175d6" },
		{ domain: "Computer networks", label: "Networking", color: "#4175d6" },
		{ domain: "Systems and databases", label: "Databases", color: "#4175d6" },
	],
	aiml: [
		{ domain: "Math & statistics", label: "Math & statistics", color: "#4175d6" },
		{ domain: "Python & data", label: "Python & data", color: "#4175d6" },
		{ domain: "Classical ML", label: "Classical ML", color: "#4175d6" },
		{ domain: "Deep learning", label: "Deep learning", color: "#4175d6" },
		{ domain: "NLP & LLMs", label: "NLP & LLMs", color: "#4175d6" },
		{ domain: "MLOps & ML systems", label: "MLOps", color: "#4175d6" },
	],
};

const SKILL_TO_DOMAIN: Record<string, Record<string, string>> = {
	sde: {
		programming: "Programming",
		ood: "Programming",
		dsa: "Data structures and algorithms",
		discrete_maths: "Data structures and algorithms",
		version_control_tooling: "Software engineering",
		backend_delivery: "Software engineering",
		web_backend: "Software engineering",
		system_design: "Software engineering",
		service_resilience: "Software engineering",
		backend_caching: "Software engineering",
		event_processing: "Software engineering",
		api_operations: "Software engineering",
		operating_systems: "Operating systems",
		networks: "Computer networks",
		databases_sql: "Systems and databases",
	},
	aiml: {
		discrete_maths: "Math & statistics",
		aptitude: "Math & statistics",
		programming: "Python & data",
		databases_sql: "Python & data",
		ml: "Classical ML",
		deep_learning: "Deep learning",
		nlp: "NLP & LLMs",
		mlops: "MLOps & ML systems",
		backend_delivery: "MLOps & ML systems",
	},
};

export function evolutionSubtitle(track: Track): string {
	if (track.id === "sde") return "Your evolution as a software engineer";
	if (track.id === "aiml") return "Your evolution as an ML engineer";
	return `Your evolution in ${track.label.toLowerCase()}`;
}

export function axesForTrack(trackId: string, catalogue: Catalogue): CapabilityAxis[] {
	const preset = TRACK_AXES[trackId];
	if (preset) return preset;
	return catalogue.domains.slice(0, 6).map((domain) => ({ domain, label: domain, color: "#4175d6" }));
}

function gradeWeight(detail: string): number {
	const match = /Grade\s+([A-Za-z][+-]?)/i.exec(detail);
	if (!match) return detail.toLowerCase().includes("in progress") ? 0.35 : 0.6;
	const g = match[1].toUpperCase();
	if (g === "S" || g === "A+" || g === "A" || g === "AA" || g === "EX") return 1;
	if (g === "A-" || g === "AB") return 0.9;
	if (g === "B+" || g === "B" || g === "BB") return 0.8;
	if (g === "B-" || g === "BC" || g === "C+") return 0.68;
	if (g === "C" || g === "CC" || g === "C-") return 0.55;
	if (g === "D" || g === "DD" || g === "P") return 0.4;
	if (g === "F" || g === "E") return 0.1;
	return 0.6;
}

function topicCapability(topic: TopicMastery): number {
	if (topic.p !== null) return Math.round(Math.max(0, Math.min(1, topic.p)) * 100);
	if (topic.shown_level > 0) return Math.round(Math.min(1, topic.shown_level / Math.max(1, topic.required_level)) * 100);
	if (topic.demonstrated) return 85;
	if (topic.modules_finished > 0) return Math.round((topic.modules_finished / Math.max(1, topic.modules_total)) * 55);
	return 0;
}

function courseCapabilityThrough(entries: EvidenceSource[], semester: number): number {
	const byCourse = new Map<string, number>();
	for (const entry of entries) {
		if (entry.kind !== "course" || entry.semester === undefined || entry.semester > semester) continue;
		const key = entry.title.trim().toLowerCase();
		const weight = gradeWeight(entry.detail);
		byCourse.set(key, Math.max(byCourse.get(key) ?? 0, weight));
	}
	if (!byCourse.size) return 0;
	const sum = [...byCourse.values()].reduce((acc, w) => acc + w, 0);
	// Each graded domain course builds foundational capability in that domain (never scaled against total college courses).
	return Math.min(55, Math.round(sum * 24));
}

function catalogueCapability(catalogue: Catalogue, domain: string, progress: ProgressBySkill): number {
	const members = catalogue.byDomain.get(domain) ?? [];
	if (!members.length) return 0;
	let total = 0;
	for (const skill of members) {
		const p = progressFor(progress, skill.id);
		if (p.status === "demonstrated") total += 100;
		else if (p.status === "assessed") {
			const scores = (p.topics ?? []).map(topicCapability).filter((v) => v > 0);
			total += scores.length ? scores.reduce((a, b) => a + b, 0) / scores.length : 60;
		} else if (p.status === "studied") total += 28;
		else if (p.status === "self-reported") total += 16;
	}
	return Math.round(total / members.length);
}

function extraEvidenceFloor(entries: EvidenceSource[], trackId: string, domain: string, setup?: OnboardingState): number {
	const map = SKILL_TO_DOMAIN[trackId] ?? {};
	const confidence = setup?.settings.skill_confidence ?? {};
	const ratings = setup?.settings.self_rating ?? {};
	let ratingScore = 0;
	for (const [skillId, mapped] of Object.entries(map)) {
		if (mapped !== domain) continue;
		const conf = confidence[skillId];
		if (conf !== undefined && conf > 0) {
			ratingScore = Math.max(ratingScore, Math.min(35, Math.round(conf * 12)));
		} else if (ratings[skillId] === "confident") {
			ratingScore = Math.max(ratingScore, 30);
		} else if (ratings[skillId] === "some") {
			ratingScore = Math.max(ratingScore, 15);
		}
	}
	const nonCourse = entries.filter((e) => e.kind !== "course" && e.kind !== "onboarding");
	const projectBoost = Math.min(35, nonCourse.length * 15);
	return Math.min(45, Math.max(ratingScore, projectBoost));
}

export function buildAccountEvolution({
	track,
	catalogue,
	progress,
	mastery,
	profile,
	setup,
	starting,
	plan,
}: {
	track: Track;
	catalogue: Catalogue;
	progress: ProgressBySkill;
	mastery?: MasteryView;
	profile?: StudentProfile;
	setup?: OnboardingState;
	starting?: StartingPoint;
	plan?: Plan;
}): { axes: CapabilityAxis[]; stages: CapabilityStage[]; defaultFrom: string; defaultTo: string } {
	const axes = axesForTrack(track.id, catalogue);
	const skillMap = SKILL_TO_DOMAIN[track.id] ?? {};

	// Collect semester numbers from 1 up to current semester
	const recordedSems = (profile?.record?.semesters ?? []).map((s) => s.semester);
	const currentSemester = profile?.profile?.current_semester ?? setup?.programme?.current_semester ?? (recordedSems.length ? Math.max(...recordedSems) : 1);
	const minSemester = recordedSems.length ? Math.min(1, ...recordedSems) : 1;
	const semesters: number[] = [];
	for (let s = Math.max(1, minSemester); s <= Math.max(1, currentSemester); s++) semesters.push(s);

	// Group live BKT mastery topics by capability domain
	const topicsByDomain = new Map<string, TopicMastery[]>();
	for (const skill of mastery?.skills ?? []) {
		const domain = skillMap[skill.skill_id];
		if (!domain) continue;
		topicsByDomain.set(domain, [...(topicsByDomain.get(domain) ?? []), ...skill.topics]);
	}

	// Compute current ("Now") 0-100 capability score for each axis
	const nowCoverage = axes.map(({ domain }) => {
		const topics = topicsByDomain.get(domain) ?? [];
		const hasMeasured = topics.some((t) => t.p !== null || t.shown_level > 0 || t.demonstrated || t.modules_finished > 0);
		const masteryScore = topics.length && hasMeasured
			? Math.round(topics.reduce((sum, t) => sum + topicCapability(t), 0) / topics.length)
			: 0;
		const domainEntries = starting?.byDomain.get(domain) ?? [];
		const courseScore = courseCapabilityThrough(domainEntries, currentSemester);
		const catScore = catalogueCapability(catalogue, domain, progress);
		const floor = extraEvidenceFloor(domainEntries, track.id, domain, setup);
		return Math.min(100, Math.max(masteryScore, catScore, Math.min(60, courseScore + floor)));
	});

	const stages: CapabilityStage[] = semesters.map((sem) => {
		const isCurrent = sem === currentSemester;
		const coverage = isCurrent
			? nowCoverage
			: axes.map(({ domain }, i) => {
				const domainEntries = starting?.byDomain.get(domain) ?? [];
				const pastCourse = courseCapabilityThrough(domainEntries, sem);
				return Math.min(nowCoverage[i], pastCourse);
			});
		return {
			id: isCurrent ? "now" : `sem-${sem}`,
			semester: sem,
			label: isCurrent ? `Semester ${sem} · Now` : `Semester ${sem}`,
			shortLabel: `Semester ${sem}`,
			current: isCurrent,
			coverage,
		};
	});

	// Add optional planned target stage if the student's roadmap targets any of these domains
	if (plan?.goal.variant.skills.length) {
		const plannedDomains = new Map<string, { total: number; pending: number }>();
		for (const skill of plan.goal.variant.skills) {
			const domain = skillMap[skill.skill_id];
			if (!domain) continue;
			const cur = plannedDomains.get(domain) ?? { total: 0, pending: 0 };
			for (const topic of skill.topics) {
				cur.total += 1;
				if (topic.modules.some((m) => m.status !== "done")) cur.pending += 1;
			}
			plannedDomains.set(domain, cur);
		}
		const hasPlannedWork = [...plannedDomains.values()].some((d) => d.pending > 0);
		if (hasPlannedWork) {
			const nextSem = currentSemester + 1;
			const targetCoverage = axes.map(({ domain }, i) => {
				const planned = plannedDomains.get(domain);
				if (!planned || planned.pending === 0) return nowCoverage[i];
				const ratio = planned.pending / Math.max(1, planned.total);
				return Math.min(95, Math.max(nowCoverage[i] + Math.round(ratio * 35), Math.round(65 + ratio * 20)));
			});
			stages.push({
				id: "planned",
				semester: nextSem,
				label: `Semester ${nextSem} · Planned`,
				shortLabel: `Semester ${nextSem} target`,
				planned: true,
				coverage: targetCoverage,
			});
		}
	}

	// If the student is in Semester 1 (only 1 non-planned stage), add a clean "Start of Semester 1" baseline so Then vs Now still works!
	if (semesters.length === 1) {
		stages.unshift({
			id: "start",
			semester: 0,
			label: "Start of Semester 1",
			shortLabel: "Start of Sem 1",
			coverage: axes.map(() => 0),
		});
	}

	const defaultFrom = stages[0].id;
	const nowStage = stages.find((s) => s.current) ?? stages.at(-1)!;
	const defaultTo = nowStage.id;
	return { axes, stages, defaultFrom, defaultTo };
}
