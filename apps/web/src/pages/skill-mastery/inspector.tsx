import { useRef } from "react";
import { ArrowRight, ArrowUpRight, BookOpen, Check, ChevronDown, ClipboardCheck, Code, FolderCheck, GitFork, TrendingUp } from "lucide-react";
import { Link } from "react-router";
import { fmtDate } from "@/lib/learn";
import {
	isRequired, prerequisiteIds, relationshipLabel, resourceGroups, shortSkillName, type Catalogue, type Relationship, type Skill,
} from "@/lib/skill-mastery/catalogue";
import { canExplore, progressFor, type EvidenceMode, type Progress, type ProgressBySkill } from "@/lib/skill-mastery/progress";
import { skillAppearance } from "@/lib/skill-mastery/presentation";
import { TrendChart } from "./charts";
import { MasteryRing } from "./skill-visual";

export default function SkillInspector({ catalogue, skill, progress, mode, path, snapshot, onPresent, onExperience, onPath, onSelect }: {
	catalogue: Catalogue;
	skill: Skill;
	progress: ProgressBySkill;
	mode: EvidenceMode;
	path: boolean;
	snapshot?: string;
	onPresent?: () => void;
	onExperience?: () => void;
	onPath: () => void;
	onSelect: (skill: Skill) => void;
}) {
	const resources = useRef<HTMLDetailsElement>(null);
	const current = progressFor(progress, skill.id);
	const appearance = skillAppearance(current);
	const incoming = catalogue.incoming.get(skill.id) ?? [];
	const outgoing = catalogue.outgoing.get(skill.id) ?? [];
	const required = incoming.filter(isRequired).length;
	const before = prerequisiteIds(catalogue, skill.id).size;
	const ready = current.status !== "demonstrated" && canExplore(catalogue, progress, skill.id);
	const history = current.example?.history;
	const dimensions = current.example?.dimensions;
	const practice = current.topics?.find((topic) => topic.weak) ?? current.topics?.find((topic) => !topic.demonstrated) ?? current.topics?.[0];
	const startingValue = history?.[0].value;
	const delta = appearance.score !== undefined && startingValue !== undefined ? appearance.score - startingValue : undefined;
	const openResources = () => {
		const section = resources.current;
		if (!section) return;
		section.open = true;
		section.querySelector("summary")?.focus({ preventScroll: true });
		section.scrollIntoView({ block: "nearest", behavior: "instant" });
	};
	const focus = current.example?.focus ?? (practice?.weak
		? `Work through another set of ${practice.name} practice questions.`
		: practice
			? `Use ${practice.name} practice to check your understanding.`
			: "Build evidence by applying this skill in practice.");

	return (
		<>
			<header className={`ms-inspector-head ms-tone-${appearance.tone}`}>
				<div className="ms-inspector-domain"><span>{skill.domain}</span><span>{snapshot ?? `Level ${skill.level}`}</span></div>
				<div className="ms-inspector-identity">
					<MasteryRing skill={skill} progress={current} small />
					<h2 id="ms-inspector-title">{shortSkillName(skill)}</h2>
				</div>
				<div className="ms-inspector-status">
					<span className="ms-inspector-band">{appearance.label}</span>
					{appearance.score !== undefined && <strong className="ms-inspector-score">{appearance.score}%</strong>}
					{ready && !snapshot && <span className="ms-ready"><Check size={13} aria-hidden /> Ready to explore</span>}
				</div>
				{appearance.score !== undefined && (
					<div className="ms-meter ms-score-meter" aria-hidden="true"><i style={{ width: `${appearance.score}%` }} /></div>
				)}
				{delta !== undefined && <p className="ms-skill-change"><TrendingUp size={14} aria-hidden /> {delta > 0 ? "+" : ""}{delta} mastery points this semester</p>}
				{mode === "account" && current.status !== "unknown" && <p className="ms-inspector-unknown">Mastery score unavailable</p>}
			</header>
			<div className="ms-inspector-body">
				{history?.length && (
					<section className="ms-mastery-section">
						<h3>Mastery over time</h3>
						<TrendChart key={skill.id} points={history} max={100} current={history.length - 1}
							formatValue={(point) => `${point.value}%`} label="Illustrative mastery history" />
					</section>
				)}
				{dimensions?.length && (
					<section className="ms-mastery-section">
						<h3>What you’ve demonstrated</h3>
						<ul className="ms-dimensions">
							{dimensions.map((item) => <li key={item.label}><div><span>{item.label}</span><strong>{item.value}%</strong></div><div className="ms-meter" aria-hidden="true"><i style={{ width: `${item.value}%` }} /></div></li>)}
						</ul>
					</section>
				)}
				<section className="ms-mastery-section">
					<h3>{current.status === "target" ? "Planned development" : "Evidence for this skill"}</h3>
					<EvidenceDetails current={current} mode={mode} />
				</section>
				{snapshot ? <section className="ms-mastery-section"><button className="ms-improve" type="button" onClick={onPresent}>View current evidence <ArrowRight size={14} aria-hidden /></button></section>
				: <section className="ms-mastery-section ms-focus-card">
					<h3>What to work on</h3>
					<p>{focus}</p>
					{practice
						? <Link className="ms-improve" to={`/practice/${encodeURIComponent(practice.topic_id)}`}>Improve this skill <ArrowRight size={14} aria-hidden /></Link>
						: skill.resources.length > 0
							? <button className="ms-improve" type="button" onClick={openResources}>Explore learning resources <ArrowRight size={14} aria-hidden /></button>
							: <Link className="ms-improve" to="/journey">Open My Journey <ArrowRight size={14} aria-hidden /></Link>}
					{onExperience && <button className="ms-inspector-experience" type="button" onClick={onExperience}>Add experience</button>}
				</section>}
				<button type="button" className="ms-path-button" aria-pressed={path} onClick={onPath}>
					<GitFork size={16} aria-hidden /> {path ? "Back to domain map" : "Explore connected path"} <ArrowRight size={15} aria-hidden />
				</button>
				<details className="ms-disclosure">
					<summary>About this skill <ChevronDown size={15} aria-hidden /></summary>
					<p className="ms-relation-note"><strong>{skill.label}</strong></p>
					<p className="ms-relation-note">{skill.description}</p>
				</details>
				<details className="ms-disclosure">
					<summary>Prerequisites <span>{incoming.length}</span><ChevronDown size={15} aria-hidden /></summary>
					{incoming.length > 0
						? <p className="ms-relation-note">{required} required directly · {before} {before === 1 ? "skill" : "skills"} upstream</p>
						: <p className="ms-relation-note">This entry point has no mapped prerequisites.</p>}
					<Relationships catalogue={catalogue} edges={incoming} selected={skill} progress={progress} onSelect={onSelect} />
				</details>
				<details className="ms-disclosure">
					<summary>What this opens up <span>{outgoing.length}</span><ChevronDown size={15} aria-hidden /></summary>
					{outgoing.length
						? <Relationships catalogue={catalogue} edges={outgoing} selected={skill} progress={progress} onSelect={onSelect} />
						: <p className="ms-relation-note">There are no later skills linked here yet.</p>}
				</details>
				<details className="ms-disclosure" ref={resources}>
					<summary><BookOpen size={16} aria-hidden /> Learning resources <span>{skill.resources.length}</span><ChevronDown size={15} aria-hidden /></summary>
					<Resources catalogue={catalogue} skill={skill} />
				</details>
			</div>
		</>
	);
}

function EvidenceDetails({ current, mode }: { current: Progress; mode: EvidenceMode }) {
	if (current.status === "target") return <p className="ms-relation-note">{current.targetSemester
		? `This skill is a Semester ${current.targetSemester} target in the example plan.`
		: "Upcoming work in My Journey covers this skill."}</p>;
	if (mode === "example") {
		if (current.example?.evidence?.length) {
			const icons = { assessment: ClipboardCheck, practice: Code, project: FolderCheck };
			return (
				<ul className="ms-skill-signals">
					{current.example.evidence.map(({ kind, title, detail }) => {
						const Icon = icons[kind];
						return <li key={title}><Icon size={16} aria-hidden /><div><strong>{title}</strong><p>{detail}</p></div></li>;
					})}
				</ul>
			);
		}
		const text = current.status === "demonstrated" ? "An example assessment demonstrated this skill."
			: current.status === "assessed" ? "An example assessment shows the learner’s current proficiency."
				: "This skill is unassessed in the example.";
		return <p className="ms-relation-note">{text}</p>;
	}
	if (mode === "empty") return <p className="ms-relation-note">This view shows an empty evidence record.</p>;
	if (!current.topics?.length && !current.sources?.length) return <p className="ms-relation-note">Add study or experience to record your starting point.</p>;
	return (
		<ul className="ms-evidence-list">
			{current.sources?.map((source) => (
				<li key={source.id}>
					{source.url ? <a href={source.url} target="_blank" rel="noreferrer">{source.title} <ArrowUpRight size={12} aria-hidden /></a> : <strong>{source.title}</strong>}
					<p>{source.detail}</p>
				</li>
			))}
			{current.topics?.map((topic) => (
				<li key={topic.topic_id}>
					<strong>{topic.name}</strong>
					{(topic.items > 0 || topic.modules_finished > 0) && <p>{topic.items > 0 ? `${topic.items} practice responses` : `${topic.modules_finished} learning modules completed`}</p>}
					{topic.evidence.slice(-2).map((signal, index) => (
						<p key={index}>{signal.source === "grade" ? "Course grade" : signal.source === "score" ? "Assessment" : signal.source}
							{signal.detail && ` · ${signal.detail}`}{signal.at && ` · ${fmtDate(signal.at)}`}
						</p>
					))}
				</li>
			))}
		</ul>
	);
}

function Relationships({ catalogue, edges, selected, progress, onSelect }: {
	catalogue: Catalogue;
	edges: Relationship[];
	selected: Skill;
	progress: ProgressBySkill;
	onSelect: (skill: Skill) => void;
}) {
	const ordered = [...edges].sort((a, b) => Number(isRequired(b)) - Number(isRequired(a)));
	return (
		<ul className="ms-relation-list">
			{ordered.map((edge) => {
				const other = catalogue.byId.get(edge.fromId === selected.id ? edge.toId : edge.fromId);
				if (!other) return null;
				const confidence = edge.confidence === "review" ? "Needs review" : `${edge.confidence === "medium" ? "Moderate" : edge.confidence === "high" ? "High" : "Low"} confidence`;
				return (
					<li key={other.id}>
						<button type="button" className="ms-relation-link" onClick={() => onSelect(other)}>
							{progressFor(progress, other.id).status === "demonstrated" ? <Check size={14} aria-label="Demonstrated" /> : <span className={`ms-link-dot${isRequired(edge) ? " is-required" : ""}`} aria-hidden="true" />}
							<span>{shortSkillName(other)}</span>
							<ArrowUpRight size={14} aria-hidden />
						</button>
						<div className="ms-relation-meta">
							{relationshipLabel(edge)} · {confidence}{other.domain !== selected.domain ? ` · ${other.domain}` : ""}
						</div>
						<details className="ms-why">
							<summary>Why this link?</summary>
							<p>{edge.rationale}</p>
							{edge.ordering && <p>Teaching order matches in {edge.ordering[0]} courses{edge.ordering[1] > 0 ? `, with ${edge.ordering[1]} teaching it differently` : ""}.</p>}
							{edge.reviewNote && <p>{edge.reviewNote.replace(/^(?:soften|keep):\s*/i, "")}</p>}
						</details>
					</li>
				);
			})}
		</ul>
	);
}

function Resources({ catalogue, skill }: { catalogue: Catalogue; skill: Skill }) {
	const groups = resourceGroups(catalogue, skill);
	if (!groups.length) return <p className="ms-relation-note">No learning resources are mapped here yet.</p>;
	return (
		<div className="ms-resources">
			{groups.map((group, index) => (
				<details key={group.group} className="ms-provider" open={index === 0}>
					<summary>
						<span>{group.provider}</span>
						<small>{group.entries.length}</small>
						<ChevronDown size={13} aria-hidden />
					</summary>
					<ul>
						{group.entries.map(({ id, unit, primary, confidence }) => (
							<li key={id}>
								{unit.url
									? <a href={unit.url} target="_blank" rel="noreferrer">{unit.title || unit.provider}<ArrowUpRight size={13} aria-label="Opens in a new tab" /></a>
									: <strong>{unit.title || unit.provider}</strong>}
								<p>{unit.type} · {primary ? "Primary" : "Supplementary"} match
									{unit.whole ? " · Whole resource" : ""}{confidence === "low" ? " · Low confidence" : ""}
									{!unit.url && ` · ${unit.note ?? "No direct link"}`}
								</p>
							</li>
						))}
					</ul>
				</details>
			))}
		</div>
	);
}
