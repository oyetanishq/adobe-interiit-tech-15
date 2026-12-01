/**
 * A Project Studio item's page: the template's studio-details.js (project, professor and programme views) with
 * its header, sections, facts, prerequisite checklist and roadmap. The primary button opens the email draft to
 * apply; the overview says how well it fits the goal (api/fit.item_fit). "Ask your buddy", bookmarks, publications and
 * metrics are left out.
 */
import { useEffect, useState } from "react";
import { useParams } from "react-router";
import { Breadcrumb } from "@/components/breadcrumb";
import { fitLabel, type GoalFit } from "@/lib/acads";
import { allItems, application, studioApi, type Opening, type Professor, type Project, type StudioItem, type StudioView } from "@/lib/studio";
import { Empty, Facts, Portrait, Prerequisites, Roadmap, Rows, Section, Tags, TextList } from "./parts";

const BACK: Record<string, [string, string]> = {
	project: ["projects", "Projects"],
	institutional: ["institutional", "Institutional projects"],
	professor: ["professors", "Professors"],
	opening: ["openings", "Internships/research"],
};

export default function StudioItemPage() {
	const { id } = useParams();
	const [view, setView] = useState<StudioView | null>(null);
	const [error, setError] = useState<string | null>(null);

	useEffect(() => {
		studioApi.view().then(setView, (err: unknown) => setError(err instanceof Error ? err.message : "Couldn’t load opportunities"));
	}, []);

	const x = view ? allItems(view).find((i) => i.item.id === id) : undefined;
	const key = x ? (x.type === "project" ? x.item.kind : x.type) : "project";
	const [tab, backLabel] = BACK[key];
	const title = x ? (x.type === "professor" ? x.item.name : x.item.title) : "";

	return (
		<div className="fork-container">
			<div className="fork-page studio">
				<div className="studio-detail-nav">
					<Breadcrumb
						items={[
							{ label: "Opportunities", to: "/opportunities" },
							{ label: "Projects & faculty", to: "/opportunities?tab=projects" },
							{ label: backLabel, to: `/opportunities?tab=projects&view=${tab}` },
							{ label: title },
						]}
					/>
				</div>
				{error && <p className="practice-note" role="alert">{error}</p>}
				{!view && !error && <p className="practice-note">Loading…</p>}
				{view && !x && <Empty text="This item isn’t in Opportunities any more." />}
				{view && x && <Detail x={x} view={view} />}
			</div>
		</div>
	);
}

function Detail({ x, view }: { x: StudioItem; view: StudioView }) {
	const apply = application(x, view.student);
	const kicker = x.type === "professor" ? "Research profile" : x.type === "opening" ? (x.item.kind === "research" ? "Research opening" : "Internship") : x.item.kind === "institutional" ? "Institutional project" : "Project idea";
	const title = x.type === "professor" ? x.item.name : x.item.title;
	const info = x.type === "professor" ? `${x.item.role} · ${x.item.department}` : x.type === "opening" ? `${x.item.organisation} · ${x.item.location}` : `${x.item.type} · ${x.item.professors.map((p) => p.name).join(", ")}`;
	return (
		<>
			<header className="studio-detail-header">
				<div className="studio-detail-heading">
					{x.type === "professor" && <Portrait name={x.item.name} large />}
					<div className="studio-detail-title">
						<p className="studio-kicker">{kicker}</p>
						<h1 className="h1">{title}</h1>
						<p className="studio-detail-meta">{info}</p>
					</div>
				</div>
				<div className="studio-detail-primary">
					<a className="btn sm" href={apply.href}>
						{x.type === "professor" ? "Email professor" : "Apply by email"}
					</a>
				</div>
			</header>
			<div className="studio-detail-body">
				{x.type === "project" && <ProjectBody p={x.item} view={view} />}
				{x.type === "professor" && <ProfessorBody p={x.item} view={view} />}
				{x.type === "opening" && <OpeningBody o={x.item} />}
				<Section title={x.type === "professor" ? "Getting in touch" : "How to apply"}>
					<p>
						{x.type === "professor" ? "Write" : "Apply by email"} to {apply.names} at{" "}
						{apply.to.map((e, i) => (
							<span key={e}>
								{i > 0 && ", "}
								<a className="studio-text-link" href={`mailto:${e}`}>
									{e}
								</a>
							</span>
						))}
						. The draft already has your name, programme and semester{x.type !== "professor" && " and the courses you’ve passed"}; add a line or two in your own words and attach your CV and transcript.
					</p>
					<div className="studio-inline-actions">
						<a className="studio-text-link" href={apply.href}>
							Open the email draft <span aria-hidden>↗</span>
						</a>
					</div>
				</Section>
			</div>
		</>
	);
}

/** The goal fit's band and the sentence behind it (api/fit.item_fit) */
function WhyItFits({ fit }: { fit: GoalFit | null }) {
	return fit ? (
		<p className="studio-meta">
			{fitLabel(fit)}. {fit.why}
		</p>
	) : null;
}

const skillTags = (skills: { name: string; in_goal: boolean }[]) => skills.map((s) => ({ label: s.name, match: s.in_goal }));

function ProjectBody({ p, view }: { p: Project; view: StudioView }) {
	const people = p.professors.map((q) => view.professors.find((r) => r.id === q.id)).filter((q): q is Professor => !!q);
	const facts: [string, string][] = [
		["Project type", p.type],
		["Difficulty", p.difficulty],
		["Duration", p.duration ?? `${p.weeks} weeks`],
		["Weekly workload", `${p.hours} hours`],
		["Laboratory", p.lab],
		["Software", p.software.join(", ")],
	];
	if (p.kind === "institutional") facts.push(["Funded by", p.sponsor ?? "—"], ["Stipend", p.funding ?? "—"], ["Positions", String(p.positions ?? 1)]);
	return (
		<>
			<Section title="Overview">
				<p>{p.overview}</p>
				<Tags values={skillTags(p.skills)} />
				<WhyItFits fit={p.fit} />
				<Facts pairs={facts} />
			</Section>
			<Section title="Expected deliverables">
				<TextList items={p.deliverables} />
			</Section>
			<Section title="Prerequisites">
				<Prerequisites items={p.prerequisites} />
			</Section>
			<Section title="Required resources">
				<TextList items={p.resources} />
			</Section>
			<Section title="Execution roadmap">
				<Roadmap steps={p.roadmap} />
			</Section>
			<Section title={people.length === 1 ? "Professor" : "Professors"}>
				<Rows items={people.map((item) => ({ type: "professor" as const, item }))} student={view.student} />
			</Section>
		</>
	);
}

function ProfessorBody({ p, view }: { p: Professor; view: StudioView }) {
	const projects = view.projects.filter((x) => p.projects.includes(x.id));
	const goal = p.skills.filter((s) => s.in_goal).map((s) => s.name);
	return (
		<>
			<Section title="Research interests">
				<p>{p.overview}</p>
				<Tags values={p.interests.map((i) => ({ label: i }))} />
				{goal.length > 0 && <p className="studio-meta">Uses your goal skills: {goal.join(", ")}.</p>}
				<WhyItFits fit={p.fit} />
			</Section>
			{p.education.length > 0 && (
				<Section title="Academic background">
					<TextList items={p.education} />
				</Section>
			)}
			<Section title="Projects">
				{projects.length ? <Rows items={projects.map((item) => ({ type: "project" as const, item }))} student={view.student} /> : <Empty text="No projects listed yet." />}
			</Section>
			<Section title="Preparing to approach this professor">
				<p>{p.prep}</p>
			</Section>
		</>
	);
}

function OpeningBody({ o }: { o: Opening }) {
	return (
		<>
			<Section title="Overview">
				<p>{o.overview}</p>
				<Tags values={skillTags(o.skills)} />
				<WhyItFits fit={o.fit} />
				<Facts
					pairs={[
						["Host", o.organisation],
						["Location", o.location],
						["Duration", o.duration],
						["Stipend", o.stipend],
					]}
				/>
			</Section>
			<Section title="Eligibility and requirements">
				<p>{o.eligibility}</p>
				{o.documents.length > 0 && <TextList items={o.documents} />}
			</Section>
			{o.prerequisites.length > 0 && (
				<Section title="Prerequisites">
					<Prerequisites items={o.prerequisites} />
				</Section>
			)}
			<Section title="Application information">
				<p>
					<strong>{o.apply_by}</strong>
				</p>
			</Section>
		</>
	);
}
