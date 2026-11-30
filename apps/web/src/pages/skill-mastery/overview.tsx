import { useState } from "react";
import { Link } from "react-router";
import { ArrowRight, ArrowUpRight, BriefcaseBusiness, GraduationCap, Sparkles } from "lucide-react";
import Illustration from "@/components/fork/illustration";
import { formatDay, type Plan } from "@/components/journey-map/plan";
import type { StudentProfile } from "@/lib/api";
import type { ForkIllustration } from "@/lib/fork-illustrations";
import { fmtDate, type MasteryView, type OnboardingState } from "@/lib/learn";
import { shortSkillName, type Catalogue, type Skill, type Track } from "@/lib/skill-mastery/catalogue";
import { capabilityDomains } from "@/lib/skill-mastery/domains";
import { buildAccountEvolution, evolutionSubtitle, type CapabilityStage } from "@/lib/skill-mastery/evolution";
import { exampleFor, exampleTimeline, type ExampleTimeline } from "@/lib/skill-mastery/example";
import { progressFor, type EvidenceMode, type ProgressBySkill } from "@/lib/skill-mastery/progress";
import { sharedTopic, upcomingAcademic, upcomingCareer } from "@/lib/skill-mastery/roadmap";
import type { StartingPoint } from "@/lib/skill-mastery/sources";
import { TrendChart } from "./charts";
import CompareSemesters from "./comparison";
import { CapabilityDomains } from "./domains";
import { StartingProfile, type SetupStep } from "./starting-profile";
import "@/styles/skill-overview.css";

type OverviewProps = {
	track: Track;
	catalogue: Catalogue;
	progress: ProgressBySkill;
	mode: EvidenceMode;
	mastery?: MasteryView;
	profile?: StudentProfile;
	setup?: OnboardingState;
	plan?: Plan;
	starting?: StartingPoint;
	experienceCount: number;
	showSetup: (step: SetupStep) => void;
	mapHref: (skill?: Skill, semester?: string, domain?: string) => string;
};

export default function Overview({ track, catalogue, progress, mode, mastery, profile, setup, plan, starting, experienceCount, showSetup, mapHref }: OverviewProps) {
	const example = mode === "example" ? exampleFor(track.id) : undefined;
	const stages = example ? exampleTimeline(example) : [];
	const domains = capabilityDomains(catalogue, progress, starting?.byDomain, example ? track.id : undefined);
	const assessed = catalogue.skills.filter((skill) => {
		const status = progressFor(progress, skill.id).status;
		return status === "assessed" || status === "demonstrated";
	});
	const academic = upcomingAcademic(profile, setup);
	const career = upcomingCareer(plan);
	const current = profile?.profile?.current_semester ?? setup?.programme?.current_semester;

	const comparison = example
		? {
			axes: example.domains,
			stages: stages.map((stage): CapabilityStage => ({
				id: `sem-${stage.semester}`,
				semester: stage.semester,
				label: stage.semester === example.current ? `Semester ${stage.semester} · Now` : stage.planned ? `Semester ${stage.semester} · Planned` : `Semester ${stage.semester}`,
				shortLabel: stage.planned ? `Semester ${stage.semester} target` : `Semester ${stage.semester}`,
				current: stage.semester === example.current,
				planned: stage.planned,
				coverage: stage.coverage,
			})),
			defaultFrom: `sem-${stages[0].semester}`,
			defaultTo: `sem-${example.current}`,
		}
		: buildAccountEvolution({ track, catalogue, progress, mastery, profile, setup, starting, plan });

	return (
		<div className="ms-overview">
			{example
				? <ExampleStory stages={stages} current={example.current} track={track.id} catalogue={catalogue} mapHref={mapHref} />
				: assessed.length > 0
					? <AccountStory assessed={assessed} progress={progress} starting={starting} semester={current} next={career[0]?.name ?? academic?.courses[0]?.name} mapHref={mapHref} showSetup={showSetup} />
					: <StartingProfile track={track} starting={starting} experienceCount={experienceCount} onStart={showSetup} />}
			<div className="ms-overview-details">
				<CapabilityDomains items={domains} href={(domain) => {
					const first = catalogue.byDomain.get(domain)?.find((skill) => progressFor(progress, skill.id).status !== "unknown");
					return mapHref(first, undefined, domain);
				}} />
				<FutureCapabilities track={track} stages={stages} plan={plan} academic={academic} career={career} />
			</div>
			<CompareSemesters
				stages={comparison.stages}
				axes={comparison.axes}
				subtitle={evolutionSubtitle(track)}
				defaultFrom={comparison.defaultFrom}
				defaultTo={comparison.defaultTo}
			/>
		</div>
	);
}

const STORY_ART: ForkIllustration[] = ["first", "second", "prototype", "mastery"];

function StoryPath() {
	return (
		<svg className="ms-story-path" viewBox="0 0 800 126" preserveAspectRatio="none" aria-hidden="true">
			<path d="M 100 109 C 184 109, 225 94, 300 83 S 437 56, 500 45" />
			<path d="M 500 45 C 576 35, 622 30, 700 23" className="is-planned" />
		</svg>
	);
}

function ExampleStory({ stages, current, track, catalogue, mapHref }: {
	stages: ExampleTimeline; current: number; track: string; catalogue: Catalogue; mapHref: OverviewProps["mapHref"];
}) {
	const [selected, setSelected] = useState(current);
	const first = stages[0];
	const present = stages.find((stage) => stage.semester === current)!;
	const target = stages.at(-1)!;
	const active = stages.find((stage) => stage.semester === selected) ?? present;
	const markers = [first, stages.find((stage) => stage.semester === current - 1)!, present, target];
	const changes = exampleFor(track)?.changes ?? [];
	return (
		<section className="ms-overview-card ms-story" aria-labelledby="ms-transform-title">
			<header className="ms-overview-heading">
				<div><h2 id="ms-transform-title">{track === "aiml" ? "You’re becoming an ML engineer." : "You’re becoming a software engineer."}</h2><p>See the skills you’ve built and where they’re taking you.</p></div>
			</header>
			<div className="ms-story-artwork">
				<StoryPath />
				{markers.map((stage, i) => (
					<button className={`ms-story-marker ms-story-marker-${i}${stage.planned ? " is-planned" : ""}${stage.semester === current ? " is-current" : ""}`}
						key={stage.semester} type="button" aria-pressed={active.semester === stage.semester} onClick={() => setSelected(stage.semester)}>
						<span className="ms-story-orb"><Illustration name={STORY_ART[i]} size={116} /></span>
						<span>Sem {stage.semester}{stage.semester === current ? " · Now" : stage.planned ? " · Target" : ""}</span>
					</button>
				))}
			</div>
			<div className="ms-snapshots">
				{[first, present, target].map((stage, i) => (
					<div key={stage.semester} className={i === 1 ? "is-present" : i === 2 ? "is-future" : undefined}>
						<small>{["Then", "Now", "Next"][i]} · Semester {stage.semester}</small>
						<strong>{stage.count}</strong><span>{stage.planned ? "Target skills" : "Skills demonstrated"}</span>
						<p>{i === 1 ? `+${present.count - first.count} since Semester ${first.semester}` : stage.title}</p>
					</div>
				))}
			</div>
			<div className="ms-story-evidence">
				<div className="ms-story-changes">
					<h3>What has changed</h3>
					<ul>{changes.map(({ skill, title, detail }) => {
						const entry = catalogue.byId.get(skill);
						return <li key={skill}><Sparkles size={16} aria-hidden /><div><Link to={mapHref(entry)}>{title}</Link><p>{detail}</p></div></li>;
					})}</ul>
				</div>
				<div className="ms-story-selection">
					<TrendChart
						points={stages.map((stage) => ({ value: stage.count, label: `Sem ${stage.semester}`, planned: stage.planned }))}
						max={Math.max(...stages.map((stage) => stage.count))}
						current={stages.indexOf(present)}
						selected={stages.indexOf(active)}
						onSelect={(index) => setSelected(stages[index].semester)}
						formatValue={(point) => `${point.value} ${point.planned ? "target skills" : "skills demonstrated"}`}
						label="Illustrative skill growth across semesters"
					/>
					<div className="ms-selected-semester" aria-live="polite">
						<strong>{active.title}</strong>
						<span>{active.count} {active.planned ? "target skills" : "skills demonstrated"}</span>
						<ul className="ms-future-tags">{active.tags.map((tag) => <li key={tag}>{tag}</li>)}</ul>
					</div>
					<Link className="ms-overview-link" to={mapHref(undefined, String(active.semester))}>See semester in the skill map <ArrowRight size={14} aria-hidden /></Link>
				</div>
			</div>
		</section>
	);
}

function AccountStory({ assessed, progress, starting, semester, next, mapHref, showSetup }: {
	assessed: Skill[]; progress: ProgressBySkill; starting?: StartingPoint; semester?: number; next?: string;
	mapHref: OverviewProps["mapHref"]; showSetup: OverviewProps["showSetup"];
}) {
	const demonstrated = assessed.filter((skill) => progressFor(progress, skill.id).status === "demonstrated");
	const study = starting?.courses.filter((course) => semester === undefined || (course.semester ?? 0) < semester) ?? [];
	const scores = assessed.flatMap((skill) => {
		const evidence = progressFor(progress, skill.id).topics?.flatMap((topic) => topic.evidence).filter((item) => item.source === "score") ?? [];
		const latest = [...evidence].sort((a, b) => (b.at ?? "").localeCompare(a.at ?? ""))[0];
		return latest ? [{ skill, latest }] : [];
	}).sort((a, b) => (b.latest.at ?? "").localeCompare(a.latest.at ?? "")).slice(0, 2);

	return (
		<section className="ms-overview-card ms-story is-account" aria-labelledby="ms-transform-title">
			<header className="ms-overview-heading"><div><h2 id="ms-transform-title">Your learning is taking shape.</h2><p>Follow what you’ve studied, demonstrated, and planned.</p></div>
				<button type="button" className="ms-quiet-button" onClick={() => showSetup("experience")}>Add experience</button>
			</header>
			<div className="ms-account-story">
				<div><Illustration name="first" size={70} /><small>Then</small><strong>{study.length ? `${study.length} earlier ${study.length === 1 ? "course" : "courses"}` : "Previous learning"}</strong>
					<button className="ms-overview-link" type="button" onClick={() => showSetup("study")}>Review your starting point <ArrowRight size={14} aria-hidden /></button></div>
				<div className="is-current"><Illustration name="prototype" size={88} /><small>Now{semester && ` · Semester ${semester}`}</small>
					<strong>{demonstrated.length ? `${demonstrated.length} ${demonstrated.length === 1 ? "skill" : "skills"} demonstrated` : `${assessed.length} ${assessed.length === 1 ? "skill" : "skills"} assessed`}</strong>
					<Link className="ms-overview-link" to={mapHref(demonstrated[0] ?? assessed[0])}>See current evidence <ArrowRight size={14} aria-hidden /></Link></div>
				<div className="is-planned"><Illustration name="mastery" size={79} /><small>Next</small><strong>{next ?? "Explore your next step"}</strong>
					{next ? <a className="ms-overview-link" href="#ms-future-title">See planned development <ArrowRight size={14} aria-hidden /></a>
						: <Link className="ms-overview-link" to="/journey">Open My Journey <ArrowUpRight size={14} aria-hidden /></Link>}</div>
			</div>
			{scores.length > 0 && <div className="ms-story-changes ms-account-changes">
				<h3>Recent assessment evidence</h3>
				<ul>{scores.map(({ skill, latest }) => <li key={skill.id}><Sparkles size={16} aria-hidden /><div><Link to={mapHref(skill)}>{shortSkillName(skill)}</Link><p>{latest.detail || "Assessment recorded"}{latest.at && ` · ${fmtDate(latest.at)}`}</p></div></li>)}</ul>
			</div>}
		</section>
	);
}

function FutureCapabilities({ track, stages, plan, academic, career }: {
	track: Track; stages: ExampleTimeline; plan?: Plan; academic: ReturnType<typeof upcomingAcademic>; career: ReturnType<typeof upcomingCareer>;
}) {
	const example = stages.length ? exampleFor(track.id) : undefined;
	const future = stages.filter((stage) => stage.planned);
	const overlap = academic && sharedTopic(plan, academic.courses);
	const academicExample = track.id === "aiml" ? ["Linear algebra", "Probability and statistics", "Numerical methods"] : ["Transport phenomena", "Mass transfer operations", "Laboratory methods"];
	if (!example && !academic && !career.length) return null;
	return (
		<section className="ms-overview-card ms-next" aria-labelledby="ms-future-title">
			<header className="ms-overview-heading"><div><h2 id="ms-future-title">What you’re becoming next</h2><p>{example ? example.goal : plan?.goal.name ?? "Planned development"}</p></div></header>
			<div className="ms-plan-lanes">
				<div className="ms-plan-lane is-academic">
					<h3><GraduationCap size={17} aria-hidden /> Academic development</h3>
					{example
						? <><small>Example curriculum</small><ul>{academicExample.map((name) => <li key={name}>{name}</li>)}</ul></>
						: academic
							? <><small>{academic.semester ? `Semester ${academic.semester} · ` : ""}{academic.current ? "Current term" : "Curriculum"}</small>
								<ul>{[...new Map(academic.courses.map((course) => [course.id, course])).values()].slice(0, 4).map(({ id, name }) => <li key={id}>{name}</li>)}</ul></>
							: <Link className="ms-overview-link" to="/profile">Review your academic record <ArrowUpRight size={14} aria-hidden /></Link>}
					{!example && academic && <Link className="ms-overview-link" to="/semester" state={{ semesterFrom: "/skill-mastery" }}>Open Semester Planning <ArrowUpRight size={14} aria-hidden /></Link>}
				</div>
				<div className="ms-plan-lane">
					<h3><BriefcaseBusiness size={16} aria-hidden /> Career development</h3>
					{example
						? <ul>{future.map((stage) => <li key={stage.semester}><small>Semester {stage.semester} · Target</small><strong>{stage.title}</strong><p>{stage.tags.join(" · ")}</p></li>)}</ul>
						: career.length > 0
							? <><small>From My Journey</small><ul>{career.slice(0, 4).map((item) => <li key={item.id}>
								<Link to={`/journey?module=${encodeURIComponent(item.module)}`}>{item.name} <ArrowUpRight size={12} aria-hidden /></Link>
								<p>{item.topic}{item.date && ` · ${formatDay(item.date)}`}</p>
							</li>)}</ul></>
							: <Link className="ms-overview-link" to="/journey">Open My Journey <ArrowUpRight size={14} aria-hidden /></Link>}
				</div>
			</div>
			{(example || overlap) && <div className="ms-plan-overlap"><Sparkles size={16} aria-hidden /><div><strong>Where they intersect</strong>
				<p>{overlap ? `${overlap.course} and your career roadmap both cover ${overlap.topic}.`
					: track.id === "aiml" ? "Use probability and numerical methods to evaluate model results in a lab project."
						: "Use programming and data analysis to explore a question from a transport phenomena lab."}</p></div></div>}
		</section>
	);
}
