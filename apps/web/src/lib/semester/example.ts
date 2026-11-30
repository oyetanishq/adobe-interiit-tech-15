import type { ClassSession } from "../acads";
import type { Course, Group, Term } from "./model";

const CORE_SLOTS = [["Mon 09", "Wed 09"], ["Tue 10", "Thu 10"], ["Mon 11", "Fri 11"], ["Tue 14"], ["Thu 14"]];
const CORE: [string, string, number, string][] = [
    ['MTE 302', 'Phase Transformations', 4, 'core'],
    ['MTE 312', 'Materials Characterisation', 4, 'core'],
    ['MTE 318', 'Mechanical Behaviour', 4, 'core'],
    ['HSS 214', 'Technology & Society', 3, 'elective'],
    ['OE 204', 'Foundations of Design', 3, 'elective'],
];
const CATALOGUE: [string, string, number, number | null, string[], string, string, ...string[]][] = [
    ['MT 502','Computational Materials Engineering',1,92,['Mon 10','Thu 11'],'Numerical simulation','Model how alloy composition and processing affect material performance.','Research & higher studies','Core engineering'],
    ['CS 301','Data Structures & Algorithms',0,78,['Tue 09','Fri 10'],'Algorithm design','Build and compare algorithms for searching, sorting and graph traversal.','Software & data'],
    ['PM 301','Human-centred Product Design',0,81,['Wed 10','Fri 09'],'User research','Turn interviews into testable product decisions through a team design project.','Product & strategy','Entrepreneurship'],
    ['CS 302','Database Management Systems',0,86,['Mon 14','Thu 09'],'Data modelling','Design relational schemas and investigate the cost of real queries.','Software & data'],
    ['MT 504','Sustainable Metallurgy',1,88,['Tue 11','Wed 14'],'Process evaluation','Compare energy use and recovery across metal production routes.','Core engineering','Research & higher studies'],
    ['BM 501','BioMEMS & Biosensors',0,64,['Wed 09','Fri 14'],'Experimental design','Explore microfluidic devices and the principles of biomolecular detection.','Research & higher studies'],
    ['HS 305','Behavioural Economics',0,null,['Wed 11','Thu 11'],'Decision research','Use behavioural experiments to examine how people make choices.','Entrepreneurship','Product & strategy'],
    ['MT 601','Advanced Materials Simulation',1,null,['Wed 11','Thu 09'],'Atomistic modelling','Investigate how microstructure changes under stress using numerical models.','Research & higher studies']
];

export const EXAMPLE_EVIDENCE: Record<string, [number[], number[], number[]]> = {
    'MT 502': [[4,22,36,18],[12,29,47,48,20,4],[81,63,52]],
    'CS 301': [[5,21,38,16],[14,36,43,40,19,8],[90,96,45]],
    'PM 301': [[10,34,28,8],[18,38,48,37,16,3],[93,72,34]],
    'CS 302': [[9,37,26,8],[16,32,52,40,15,5],[74,95,48]],
    'MT 504': [[14,39,21,6],[14,40,48,38,17,3],[85,70,59]],
    'BM 501': [[12,36,24,8],[11,34,42,44,20,9],[82,62,49]],
    'HS 305': [[28,36,13,3],[24,36,48,34,14,4],[97,55,39]]
};
export const EXAMPLE_GOAL = "Research & higher studies";

export const exampleWindowOpen = (now = Date.now()) =>
	now >= Date.parse("2026-11-01T00:00:00+05:30") && now < Date.parse("2027-05-01T00:00:00+05:30");

function meetings(slots: string[]): ClassSession[] {
	return slots.map((slot) => {
		const [day, hour] = slot.split(" ");
		return { day, start: hour + ":00", end: String(Number(hour) + 1).padStart(2, "0") + ":00", kind: "lecture" };
	});
}

export function exampleTerms(goal = EXAMPLE_GOAL): Term[] {
	const pinned: Course[] = CORE.map(([code, name, credits, kind], index) => ({
		code, name, credits, kind: kind === "core" ? "Core" : "Elective", category: "other", department: code.split(" ")[0],
		sessions: meetings(CORE_SLOTS[index]), description: "", skills: [], goalFit: 0,
	}));
	const courses: Course[] = CATALOGUE.map(([code, name, group, chance, slots, skill, description, ...goals]) => ({
		code, name, credits: code === "MT 601" ? 4 : 3, department: code.split(" ")[0], kind: group === 0 ? "Open elective" : "Departmental elective",
		category: group === 0 ? "open" : "department", sessions: meetings(slots), skills: [skill], description, interests: goals, goalFit: Number(goals.includes(goal)),
		chance: chance ?? undefined, prerequisite: code === "MT 601" ? "MT 502" : undefined,
	}));
	const groups: Group[] = [
		{ id: "open", name: "Open elective", options: new Map(courses.filter((course) => course.category === "open").map(({ code, sessions }) => [code, sessions])), initial: ["CS 301", "CS 302"] },
		{ id: "department", name: "Departmental elective", options: new Map(courses.filter((course) => course.category === "department").map(({ code, sessions }) => [code, sessions])), initial: ["MT 502"] },
		{ id: "overload", name: "Overload", optional: true, options: new Map(courses.map(({ code, sessions }) => [code, sessions])) },
	];
	return [
		{ id: "winter-2025-26", label: "Winter 2025–26", time: "past", pinned: [], courses: [], groups: [], example: true },
		{ id: "summer-2026-27", label: "Summer 2026–27", time: "current", semester: 6, cpi: 8.56, pinned, courses, groups, limits: { normal: 24, max: 27, overloadCpi: 8 }, example: true },
		{ id: "winter-2026-27", label: "Winter 2026–27", time: "future", pinned: [], courses: [], groups: [], example: true },
	];
}
