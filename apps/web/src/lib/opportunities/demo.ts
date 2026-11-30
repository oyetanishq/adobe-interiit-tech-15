import type { DemoId, Skill } from "./catalogue.ts";
import { addDays, monday, type Decisions, type Evidence, type Exam, type Profile, type Week, type Work } from "./radar.ts";

export const DEMO_START = "2027-08-30";
export const DEMO_NEXT_WINDOW = "2027-12-20";
export const DEMO_AFTER_EXAMS = "2027-09-20";

export const DEMOS = {
	diya: { name: "Diya Menon", label: "Prepare for a future cycle" },
	aarav: { name: "Aarav Sharma", label: "Make room after exams" },
	kabir: { name: "Kabir Singh", label: "Protect a CPI cut-off" },
	ananya: { name: "Ananya Iyer", label: "Find a different project" },
} as const;

export function demoId(value: string | null): DemoId | undefined {
	return value && Object.hasOwn(DEMOS, value) ? (value as DemoId) : undefined;
}

const exams: Exam[] = [
	{ name: "Mid-semester exams", start: "2027-09-13", end: "2027-09-19" },
	{ name: "End-semester exams", start: "2027-11-22", end: "2027-12-03" },
	{ name: "Mid-semester exams", start: "2028-02-21", end: "2028-02-27" },
	{ name: "End-semester exams", start: "2028-04-24", end: "2028-05-05" },
];

const assessed = (level: number, at = "2027-08-27", detail?: string): Evidence => ({ level, source: "assessed", at, detail });
const declared = (level: number): Evidence => ({ level, source: "self" });
const work = (id: string, title: string, minutes: number, canMove = false): Work => ({ id, title, minutes, canMove });

function workload(id: DemoId, date: string): Work[] {
	if (id === "diya") {
		if (date < "2027-11-01") return [work("python", "Python foundations", 180)];
		return date >= "2028-02-07" && date < "2028-03-19" ? [work("intro-dsa", "Intro to data structures", 150)] : [];
	}
	if (id === "aarav") {
		if (date === DEMO_AFTER_EXAMS) return [work("backend", "Backend project review", 180)];
		if (date === "2027-10-04" || date === "2027-10-11")
			return [work("timed-dsa", "DSA practice: timed sets", 180, true), work("portfolio-review", "Portfolio review", 180, true)];
		return date < "2028-03-19" ? [work("backend", "Backend project review", 90)] : [];
	}
	return [work(id === "kabir" ? "metrics" : "balances", id === "kabir" ? "Metrics and case practice" : "Process balance revision", 180)];
}

const goalSkills = (entries: [Skill, number, number][]): Profile["goals"] =>
	Object.fromEntries(entries.map(([id, level, weight]) => [id, { level, weight }]));

export function demoProfile(id: DemoId, state: { date?: string; improved?: boolean; weakCheck?: boolean; decisions: Decisions }): Profile {
	const today = state.date ?? DEMO_START;
	const { improved, decisions } = state;
	const weakCheck = id === "aarav" && state.weakCheck && today >= DEMO_AFTER_EXAMS;
	const tech = id === "diya" || id === "aarav";
	const budget = id === "diya" ? 360 : id === "kabir" ? 420 : 480;
	const allExams = id === "diya" || id === "aarav" ? exams : exams.filter((exam) => exam.start !== "2027-09-13");
	const weeks: Week[] = Array.from({ length: 60 }, (_, i) => {
		const date = addDays(monday(today), i * 7);
		const exam = allExams.find((period) => period.start <= addDays(date, 6) && period.end >= date);
		const commitments =
			id === "aarav" ? (date === "2027-09-27" ? 0 : date >= DEMO_AFTER_EXAMS && date <= "2027-10-11" ? 30 : 90) : id === "ananya" ? 60 : 0;
		return { date, budget, coursework: 60, commitments, work: workload(id, date), opportunity: 0, exam };
	});
	const prep = decisions["OPP-014"]?.prep?.completed;
	const evidence: Profile["evidence"] =
		id === "diya"
			? {
					programming: [assessed(2, "2027-08-27", "Third weekly Python check")],
					version_control_tooling: [declared(1), ...(prep ? [assessed(2, prep, "DevClub Git prep check")] : [])],
					web_backend: [declared(1)],
				}
			: id === "aarav"
				? {
						programming: [assessed(2), ...(weakCheck ? [assessed(0, "2027-09-19", "Mid-semester programming check")] : [])],
						version_control_tooling: [assessed(1)],
						web_backend: [{ level: 1, source: "grade", at: "2027-05-10", detail: "Web development course" }],
						dsa: [assessed(1, "2027-08-27", "Weekly algorithms check")],
					}
				: id === "kabir"
					? {
							product_strategy: [assessed(2)],
							product_metrics: [assessed(1)],
							product_discovery: [declared(1)],
						}
					: {
							process_balances: [assessed(2)],
							process_design: [assessed(1)],
							equipment_design: [declared(1)],
							plant_operations: [assessed(1)],
						};
	return {
		name: DEMOS[id].name,
		today,
		budget,
		weeks,
		exams: allExams,
		demo: true,
		programme: {
			diya: "Electronics & Communication Engineering",
			aarav: "Computer Science & Engineering",
			kabir: "Mechanical Engineering",
			ananya: "Chemical Engineering",
		}[id],
		semester: { diya: today >= "2028-01-03" ? 2 : 1, aarav: 3, kabir: 5, ananya: 5 }[id],
		year: { diya: 1, aarav: 2, kabir: 3, ananya: 3 }[id],
		age: id === "diya" ? 18 : 20,
		team: 4,
		cpi: { diya: null, aarav: 7.6, kabir: improved ? 8.42 : 8.05, ananya: 8.1 }[id],
		cutoff: id === "kabir" ? 8 : undefined,
		backlog: false,
		domain: tech ? "sde" : id === "kabir" ? "product" : "chemical",
		goal: tech ? "Software engineering (SDE)" : id === "kabir" ? "Product management" : "Core process engineering",
		deadline: id === "diya" ? "2029-05-01" : "2028-08-01",
		finish: "2028-03-19",
		evidence,
		goals: tech
			? goalSkills([
					["programming", 2, 1],
					["version_control_tooling", 2, 3],
					["dsa", 3, 2],
					["web_backend", 2, 2],
					["backend_delivery", 2, 2],
				])
			: id === "kabir"
				? goalSkills([
						["product_strategy", 3, 3],
						["product_metrics", 2, 2],
						["product_discovery", 2, 3],
					])
				: goalSkills([
						["process_balances", 2, 2],
						["process_design", 3, 3],
						["equipment_design", 2, 2],
						["plant_operations", 2, 1],
					]),
		trigger:
			id === "diya"
				? prep && prep <= today
					? "You passed the Git prep check."
					: "You passed your third weekly Python check."
				: id === "aarav"
					? weakCheck
						? "Your mid-semester programming check showed a gap."
						: today >= DEMO_AFTER_EXAMS
							? "Your mid-semester exams have finished."
							: "Your academic calendar was checked against this window."
					: id === "kabir"
						? improved
							? "Your new CPI clears your minor’s cut-off buffer."
							: "Your product management goal is set."
						: "Your core modules are complete and you have room to collect project evidence.",
	};
}
