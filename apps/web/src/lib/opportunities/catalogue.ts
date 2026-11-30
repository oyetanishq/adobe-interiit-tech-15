export const DOMAINS = {
	sde: "Software engineering",
	product: "Product management",
	chemical: "Core chemical engineering",
} as const;

export const SKILLS = {
	programming: { name: "Programming fundamentals", short: "Programming", hours: 6 },
	version_control_tooling: { name: "Git & version control", short: "Git", hours: 3.5 },
	web_backend: { name: "Web development", short: "Web", hours: 5 },
	dsa: { name: "Data structures & algorithms", short: "DSA", hours: 12 },
	backend_delivery: { name: "Software delivery & code review", short: "Code review", hours: 6 },
	interview_communication: { name: "Interview communication", short: "Communication", hours: 4 },
	product_discovery: { name: "Product discovery", short: "Discovery", hours: 5 },
	product_strategy: { name: "Product strategy", short: "Strategy", hours: 6 },
	product_metrics: { name: "Product analysis & metrics", short: "Metrics", hours: 5 },
	process_balances: { name: "Material & energy balances", short: "Balances", hours: 6 },
	process_design: { name: "Process design & simulation", short: "Process design", hours: 8 },
	equipment_design: { name: "Process equipment design", short: "Equipment", hours: 6 },
	process_control: { name: "Process dynamics & control", short: "Process control", hours: 7 },
	plant_operations: { name: "Plant safety & operations", short: "Plant safety", hours: 5 },
} as const;

export type Skill = keyof typeof SKILLS;
export type Domain = keyof typeof DOMAINS;
export type CriterionId = "project" | "external" | "timed" | "interview" | "case" | "research" | "simulation";
export type DemoId = "diya" | "aarav" | "kabir" | "ananya";
export type Requirements = Partial<Record<Skill, number>>;

export const CRITERIA: Record<Domain, { id: CriterionId; label: string; contribution: string; target: number }[]> = {
	sde: [
		{ id: "timed", label: "70% on a timed DSA test", contribution: "A timed DSA test at 70%", target: 1 },
		{ id: "project", label: "Working projects", contribution: "1 of your 2 working projects", target: 2 },
		{ id: "external", label: "External validation", contribution: "1 external validation", target: 1 },
		{ id: "interview", label: "Mock interview", contribution: "1 mock interview", target: 1 },
	],
	product: [
		{ id: "case", label: "Product case study", contribution: "1 product case study", target: 1 },
		{ id: "research", label: "User research brief", contribution: "1 user research brief", target: 1 },
		{ id: "external", label: "External validation", contribution: "1 external validation", target: 1 },
	],
	chemical: [
		{ id: "project", label: "Core engineering project", contribution: "1 core engineering project", target: 1 },
		{ id: "simulation", label: "Process simulation report", contribution: "1 process simulation report", target: 1 },
		{ id: "external", label: "External validation", contribution: "1 external validation", target: 1 },
	],
};

export interface CycleDates {
	opens: string;
	closes: string;
	starts: string;
	ends: string;
}

export type Window =
	| { kind: "ongoing" }
	| { kind: "announced"; note: string }
	| { kind: "annual"; months: [number, number]; confirmed?: CycleDates };

export interface Effort {
	prep: number;
	weekly: number;
	weeks: number;
}

export interface Opportunity {
	id: string;
	name: string;
	domain: Domain;
	type:
		| "Open-source programme"
		| "Open-source project"
		| "Coding competition"
		| "Hackathon"
		| "Institute project"
		| "Case competition"
		| "Portfolio project"
		| "Design competition"
		| "Virtual lab";
	location: string;
	about: string;
	required: Requirements;
	exercises: Skill[];
	criteria: CriterionId[];
	evidence: string;
	strength: "weak" | "medium" | "strong";
	selectivity: "open" | "selective";
	eligibility?: {
		year?: number;
		branch?: string;
		cpi?: number;
		age?: number;
		team?: [number, number];
		organizerCheck?: boolean;
		note?: string;
	};
	effort: Effort;
	lighter?: { title: string; effort: Effort };
	window: Window;
	source: { name: string; url?: string; checked: string };
	demo?: DemoId[];
}

const checked = "2026-11-29";
const demoSource = { name: "Illustrative institute calendar", checked: "2027-07-26" };

export const CATALOGUE: Opportunity[] = [
	{
		id: "OPP-001",
		name: "Open-source starter issue",
		domain: "sde",
		type: "Open-source project",
		location: "Online",
		about: "Choose a small issue in a public repository and work with the maintainers to submit a documented fix or improvement. Follow the repository’s own contribution rules.",
		required: { programming: 1, version_control_tooling: 1 },
		exercises: ["programming", "version_control_tooling", "backend_delivery"],
		criteria: ["external"],
		evidence: "A merged pull request with your commits",
		strength: "medium",
		selectivity: "open",
		effort: { prep: 30, weekly: 60, weeks: 2 },
		window: { kind: "ongoing" },
		source: {
			name: "GitHub contribution guide",
			url: "https://docs.github.com/en/get-started/exploring-projects-on-github/contributing-to-a-project",
			checked,
		},
	},
	{
		id: "OPP-003",
		name: "MLH Fellowship",
		domain: "sde",
		type: "Open-source programme",
		location: "Online",
		about: "Work with a small cohort and mentors on collaborative software projects over a twelve-week remote fellowship.",
		required: { programming: 2, version_control_tooling: 2, web_backend: 1 },
		exercises: ["version_control_tooling", "web_backend", "backend_delivery"],
		criteria: ["project", "external"],
		evidence: "Your contributions and a project reviewed by the fellowship",
		strength: "strong",
		selectivity: "selective",
		eligibility: { age: 18, note: "Confirm availability and cohort requirements with MLH." },
		effort: { prep: 480, weekly: 1200, weeks: 12 },
		window: { kind: "announced", note: "MLH announces batches throughout the year" },
		source: { name: "MLH Fellowship", url: "https://fellowship.mlh.com/programs/open-source", checked },
	},
	{
		id: "OPP-004",
		name: "Google Summer of Code",
		domain: "sde",
		type: "Open-source programme",
		location: "Online",
		about: "Propose a programming project to a participating open-source organization and develop it with guidance from project maintainers.",
		required: { programming: 3, version_control_tooling: 2, backend_delivery: 2 },
		exercises: ["programming", "version_control_tooling", "backend_delivery"],
		criteria: ["project", "external"],
		evidence: "A reviewed project and contributions to an open-source repository",
		strength: "strong",
		selectivity: "selective",
		eligibility: { age: 18, note: "Google has additional contributor and residency rules." },
		effort: { prep: 600, weekly: 900, weeks: 12 },
		window: { kind: "annual", months: [3, 4] },
		source: { name: "Google for Developers", url: "https://developers.google.com/open-source/gsoc/timeline", checked },
	},
	{
		id: "OPP-006",
		name: "ICPC Asia West regionals",
		domain: "sde",
		type: "Coding competition",
		location: "Regional contest",
		about: "Represent your institution in a team programming contest. Practise choosing algorithms, dividing problems and testing solutions under time pressure.",
		required: { dsa: 2, programming: 2 },
		exercises: ["dsa", "programming"],
		criteria: ["external"],
		evidence: "Your team’s result in an official regional round",
		strength: "strong",
		selectivity: "selective",
		eligibility: { team: [3, 3], note: "Check the contest’s eligibility period, institution and coach requirements." },
		effort: { prep: 720, weekly: 240, weeks: 4 },
		window: { kind: "announced", note: "Registration varies by regional site" },
		source: { name: "ICPC regional rules", url: "https://icpc.global/regionals/rules", checked },
	},
	{
		id: "OPP-009",
		name: "FastAPI portfolio project",
		domain: "sde",
		type: "Portfolio project",
		location: "Self-paced",
		about: "Build a small service for a real workflow. Document how to run it, illustrate an end-to-end request and include a test for the main use case.",
		required: { programming: 1, web_backend: 1 },
		exercises: ["web_backend", "backend_delivery"],
		criteria: ["project"],
		evidence: "A runnable service with your own repository, tests and setup instructions",
		strength: "medium",
		selectivity: "open",
		effort: { prep: 45, weekly: 70, weeks: 3 },
		window: { kind: "ongoing" },
		source: { name: "FastAPI user guide", url: "https://fastapi.tiangolo.com/tutorial/", checked },
	},
	{
		id: "OPP-011",
		name: "Institute Techfest Hackathon",
		domain: "sde",
		type: "Hackathon",
		location: "On campus",
		about: "Build a working prototype with a small team over two weeks and present it at the institute’s demo day.",
		required: { programming: 2, version_control_tooling: 1, web_backend: 1 },
		exercises: ["web_backend", "version_control_tooling", "backend_delivery"],
		criteria: ["project"],
		evidence: "A demo-day submission and a repository with your own commits",
		strength: "medium",
		selectivity: "open",
		eligibility: { year: 2, team: [1, 4] },
		effort: { prep: 150, weekly: 180, weeks: 2 },
		lighter: { title: "Idea track · pitch and clickable mockup", effort: { prep: 30, weekly: 60, weeks: 2 } },
		window: {
			kind: "annual",
			months: [8, 10],
			confirmed: { opens: "2027-08-23", closes: "2027-10-01", starts: "2027-10-04", ends: "2027-10-17" },
		},
		source: demoSource,
		demo: ["aarav"],
	},
	{
		id: "OPP-014",
		name: "DevClub open-source sprint",
		domain: "sde",
		type: "Institute project",
		location: "On campus",
		about: "Join the campus developer club for a three-week contribution sprint. Work through Git basics, review a teammate’s changes and submit fixes to a club repository.",
		required: { programming: 2, version_control_tooling: 2 },
		exercises: ["version_control_tooling", "backend_delivery", "web_backend"],
		criteria: ["project"],
		evidence: "Two reviewed pull requests merged into the club repository",
		strength: "medium",
		selectivity: "open",
		effort: { prep: 0, weekly: 180, weeks: 3 },
		window: {
			kind: "annual",
			months: [1, 1],
			confirmed: { opens: "2028-01-03", closes: "2028-01-09", starts: "2028-01-10", ends: "2028-01-30" },
		},
		source: demoSource,
		demo: ["diya", "aarav"],
	},
	{
		id: "OPP-017",
		name: "LFX Mentorship",
		domain: "sde",
		type: "Open-source programme",
		location: "Online",
		about: "Apply to an individual Linux Foundation project and work through a scoped open-source contribution with a mentor.",
		required: { programming: 2, version_control_tooling: 2, backend_delivery: 1 },
		exercises: ["version_control_tooling", "backend_delivery"],
		criteria: ["project", "external"],
		evidence: "Merged work and a mentor’s evaluation",
		strength: "strong",
		selectivity: "selective",
		eligibility: { age: 18, note: "The Linux Foundation limits repeat participation and each project has its own requirements." },
		effort: { prep: 360, weekly: 600, weeks: 12 },
		window: { kind: "announced", note: "Linux Foundation projects set their own dates" },
		source: { name: "Linux Foundation Mentorship", url: "https://mentorship.linuxfoundation.org/", checked },
	},
	{
		id: "OPP-021",
		name: "Product Club case sprint",
		domain: "product",
		type: "Case competition",
		location: "On campus",
		about: "Turn a real campus service problem into a short product proposal. Make a prioritization decision and defend a success metric in front of a student panel.",
		required: { product_strategy: 2, product_metrics: 1 },
		exercises: ["product_strategy", "product_metrics", "product_discovery"],
		criteria: ["case", "external"],
		evidence: "A submitted case deck and written panel feedback",
		strength: "strong",
		selectivity: "open",
		effort: { prep: 30, weekly: 75, weeks: 2 },
		window: {
			kind: "annual",
			months: [8, 9],
			confirmed: { opens: "2027-08-23", closes: "2027-09-10", starts: "2027-09-06", ends: "2027-09-19" },
		},
		source: demoSource,
		demo: ["kabir"],
	},
	{
		id: "OPP-022",
		name: "Customer interview brief",
		domain: "product",
		type: "Portfolio project",
		location: "Self-paced",
		about: "Run a short discovery project for a service you use. With participants’ permission, interview users, identify a repeated problem and summarize what would change your hypothesis.",
		required: { product_discovery: 1 },
		exercises: ["product_discovery", "product_metrics"],
		criteria: ["research"],
		evidence: "An anonymized research brief and synthesis",
		strength: "medium",
		selectivity: "open",
		effort: { prep: 60, weekly: 90, weeks: 2 },
		window: { kind: "ongoing" },
		source: { name: "Atlassian Team Playbook", url: "https://www.atlassian.com/team-playbook/plays/customer-interview", checked },
	},
	{
		id: "OPP-023",
		name: "Product prioritization case",
		domain: "product",
		type: "Portfolio project",
		location: "Self-paced",
		about: "Pick a feature decision for a familiar product and make a one-page case comparing customer impact, effort and the metric you’d track.",
		required: { product_strategy: 1 },
		exercises: ["product_strategy", "product_metrics"],
		criteria: ["case"],
		evidence: "A case write-up with a prioritization matrix",
		strength: "medium",
		selectivity: "open",
		effort: { prep: 30, weekly: 90, weeks: 1 },
		window: { kind: "ongoing" },
		source: { name: "Atlassian Team Playbook", url: "https://www.atlassian.com/team-playbook/plays/prioritization-matrix", checked },
	},
	{
		id: "OPP-024",
		name: "Shaastra ProdSprint",
		domain: "product",
		type: "Case competition",
		location: "IIT Madras",
		about: "Solve a product management case. The host’s listing explains the submission and the on-campus round for shortlisted teams.",
		required: { product_strategy: 2, product_metrics: 2 },
		exercises: ["product_strategy", "product_metrics"],
		criteria: ["case", "external"],
		evidence: "A submitted case and, if shortlisted, a result from the organizer",
		strength: "strong",
		selectivity: "selective",
		eligibility: { team: [2, 4], note: "Check the rules for the edition you plan to enter." },
		effort: { prep: 180, weekly: 180, weeks: 2 },
		window: { kind: "announced", note: "Check the host’s listing for the next edition" },
		source: {
			name: "IIT Madras organizer listing",
			url: "https://api.unstop.com/competitions/prodman-2027-product-case-competition-iit-madras-1806004",
			checked,
		},
	},
	{
		id: "OPP-031",
		name: "Process Design Challenge",
		domain: "chemical",
		type: "Design competition",
		location: "On campus",
		about: "Design and compare two low-energy separation routes for an illustrative process. Present steady-state balances, a flowsheet and a short design justification.",
		required: { process_balances: 2, process_design: 1 },
		exercises: ["process_design", "equipment_design", "process_balances"],
		criteria: ["project", "simulation", "external"],
		evidence: "Your submitted flowsheet, report and reviewer feedback",
		strength: "strong",
		selectivity: "open",
		effort: { prep: 45, weekly: 90, weeks: 2 },
		window: {
			kind: "annual",
			months: [8, 9],
			confirmed: { opens: "2027-08-23", closes: "2027-09-10", starts: "2027-09-06", ends: "2027-09-19" },
		},
		source: demoSource,
		demo: ["ananya"],
	},
	{
		id: "OPP-032",
		name: "Faculty process simulation project",
		domain: "chemical",
		type: "Institute project",
		location: "On campus",
		about: "Work with a faculty mentor to reproduce a published process flowsheet and compare its sensitivity to two operating parameters.",
		required: { process_balances: 2 },
		exercises: ["process_design", "process_balances", "equipment_design"],
		criteria: ["project", "simulation"],
		evidence: "A simulation file and short report reviewed by the mentor",
		strength: "strong",
		selectivity: "open",
		eligibility: { year: 2, branch: "Chemical" },
		effort: { prep: 30, weekly: 60, weeks: 3 },
		window: {
			kind: "annual",
			months: [8, 9],
			confirmed: { opens: "2027-08-23", closes: "2027-09-17", starts: "2027-09-06", ends: "2027-09-26" },
		},
		source: demoSource,
		demo: ["ananya"],
	},
	{
		id: "OPP-033",
		name: "DWSIM flowsheet portfolio project",
		domain: "chemical",
		type: "Portfolio project",
		location: "Self-paced",
		about: "Build a steady-state model of a separation process in DWSIM. Record the property package, check material balances and explain how a changing feed affects the result.",
		required: { process_balances: 1, process_design: 1 },
		exercises: ["process_balances", "process_design", "equipment_design"],
		criteria: ["project", "simulation"],
		evidence: "A reproducible flowsheet and sensitivity report",
		strength: "medium",
		selectivity: "open",
		effort: { prep: 60, weekly: 90, weeks: 3 },
		window: { kind: "ongoing" },
		source: { name: "DWSIM tutorials", url: "https://dwsim.org/wiki/index.php?title=Tutorials", checked },
	},
	{
		id: "OPP-034",
		name: "AIChE Chem-E-Car competition",
		domain: "chemical",
		type: "Design competition",
		location: "Regional competition",
		about: "Take part in a student chapter engineering design event. The official rules cover registration, design documentation and safety review.",
		required: { process_balances: 2, equipment_design: 2, plant_operations: 2 },
		exercises: ["process_balances", "equipment_design", "plant_operations"],
		criteria: ["project", "external"],
		evidence: "An official team result with reviewed engineering documentation",
		strength: "strong",
		selectivity: "selective",
		eligibility: {
			organizerCheck: true,
			note: "A student chapter and adviser must confirm applicable regional and safety requirements with AIChE.",
		},
		effort: { prep: 360, weekly: 240, weeks: 8 },
		window: { kind: "announced", note: "Dates are published by each regional organizer" },
		source: {
			name: "AIChE competition rules",
			url: "https://www.aiche.org/students/chem-e-car-competition/chem-e-car-competition-rules",
			checked,
		},
	},
	{
		id: "OPP-035",
		name: "Process control virtual lab",
		domain: "chemical",
		type: "Virtual lab",
		location: "Self-paced",
		about: "Compare two controller settings on the same process-control model. Describe the trade-off between settling time and overshoot in a short write-up.",
		required: { process_control: 1 },
		exercises: ["process_control"],
		criteria: ["simulation"],
		evidence: "A simulation report with labelled response plots",
		strength: "medium",
		selectivity: "open",
		effort: { prep: 30, weekly: 60, weeks: 2 },
		window: { kind: "ongoing" },
		source: { name: "LearnChemE process control simulations", url: "https://learncheme.com/simulations/process-control/", checked },
	},
	{
		id: "OPP-036",
		name: "Pilot plant research placement",
		domain: "chemical",
		type: "Institute project",
		location: "On campus",
		about: "Join a supervised institute research placement and document operating data from an existing demonstration unit.",
		required: { equipment_design: 2, plant_operations: 2 },
		exercises: ["process_design", "equipment_design", "plant_operations"],
		criteria: ["project"],
		evidence: "Lab supervisor’s review and a completed report",
		strength: "strong",
		selectivity: "selective",
		eligibility: { year: 4, branch: "Chemical", cpi: 8.5 },
		effort: { prep: 120, weekly: 180, weeks: 4 },
		window: { kind: "annual", months: [5, 6] },
		source: demoSource,
		demo: ["ananya"],
	},
];

export function catalogueFor(demo?: DemoId) {
	return CATALOGUE.filter((item) => !item.demo || (demo && item.demo.includes(demo)));
}
