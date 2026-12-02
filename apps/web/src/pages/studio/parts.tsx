/**
 * Project Studio's building blocks, as the template's studio-view.js draws them: the discovery card, a section with
 * its heading, text lists, facts, the prerequisite checklist and the roadmap. The goal-fit ring shows the share of what
 * is left for the student's goal that the item works on (api/fit.item_fit), with the sentence behind it under the
 * title. Bookmarks are left out (docs/fork-redesign, Phase 6); a card's link is the email draft to apply.
 */
import type { CSSProperties, ReactNode } from "react";
import { Link } from "react-router";
import { CalmObject } from "@/components/calm";
import { fitLabel, type GoalFit } from "@/lib/acads";
import { application, hrefOf, initials, titleOf, type Prerequisite, type StudioItem, type StudioStudent } from "@/lib/studio";

export function Section({ title, action, children, className = "" }: { title: string; action?: ReactNode; children: ReactNode; className?: string }) {
	return (
		<section className={`studio-section ${className}`}>
			<div className="studio-section-heading">
				<h2>{title}</h2>
				{action}
			</div>
			{children}
		</section>
	);
}

export function TextList({ items }: { items: string[] }) {
	return (
		<ul className="studio-text-list">
			{items.map((x) => (
				<li key={x}>{x}</li>
			))}
		</ul>
	);
}

export function Facts({ pairs }: { pairs: [string, ReactNode][] }) {
	return (
		<dl className="studio-facts">
			{pairs.map(([k, v]) => (
				<div key={k}>
					<dt>{k}</dt>
					<dd>{v}</dd>
				</div>
			))}
		</dl>
	);
}

export function Empty({ text, children }: { text: string; children?: ReactNode }) {
	return (
		<div className="studio-empty">
			<p>{text}</p>
			{children}
		</div>
	);
}

export function Portrait({ name, large = false }: { name: string; large?: boolean }) {
	return (
		<span className={`studio-portrait${large ? " is-large" : ""}`} aria-hidden>
			{initials(name)}
		</span>
	);
}

/** Skill chips: the student's goal skills first, marked */
export function Tags({ values }: { values: { label: string; match?: boolean }[] }) {
	return (
		<div className="studio-tags">
			{values.map((v) => (
				<span key={v.label} className={`studio-tag${v.match ? " is-match" : ""}`} title={v.match ? "One of your goal skills" : undefined}>
					{v.label}
				</span>
			))}
		</div>
	);
}

/** The template's readiness checklist, for prerequisite courses against the record */
export function Prerequisites({ items }: { items: Prerequisite[] }) {
	if (!items.length) return <p className="studio-meta">No prerequisite courses.</p>;
	const done = items.filter((p) => p.passed === true).length;
	return (
		<>
			<p className={`studio-readiness-summary${done === items.length ? " is-full" : ""}`}>
				<i aria-hidden />
				{done} of {items.length} {items.length === 1 ? "course" : "courses"} passed
			</p>
			<ul className="studio-skill-checks">
				{items.map((p) => (
					<li key={p.course_id}>
						<span>
							{p.name} <small className="studio-meta">({p.course_id})</small>
						</span>
						<strong className={p.passed ? "is-ready" : ""} title={p.detail}>
							{p.passed ? "Passed" : p.passed === false ? "Not yet" : "Unknown: verify with the office"}
						</strong>
					</li>
				))}
			</ul>
			<p className="studio-meta">From your academic record.</p>
		</>
	);
}

export function Roadmap({ steps }: { steps: [string, string][] }) {
	return (
		<ol className="studio-roadmap">
			{steps.map(([title, outcome], i) => (
				<li key={title}>
					<span className="studio-milestone-marker" aria-hidden>
						{i + 1}
					</span>
					<div>
						<strong>{title}</strong>
						<p>{outcome}</p>
					</div>
				</li>
			))}
		</ol>
	);
}

function meta(x: StudioItem): string {
	if (x.type === "professor") return `${x.item.role} · ${x.item.department}`;
	if (x.type === "opening") return [x.item.organisation, x.item.location, x.item.duration].join(" · ");
	const p = x.item;
	return p.kind === "institutional" ? [p.duration, `${p.positions ?? 1} ${p.positions === 1 ? "position" : "positions"}`].filter(Boolean).join(" · ") : `${p.difficulty} · ${p.weeks} weeks · ${p.hours} h/week`;
}

/** Two chips: goal skills it uses first, then its themes */
function topics(x: StudioItem): { label: string; match: boolean }[] {
	const goal = x.item.skills.filter((s) => s.in_goal).map((s) => ({ label: s.name, match: true }));
	const themes = (x.type === "professor" ? x.item.interests : x.item.tags).map((t) => ({ label: t, match: false }));
	return [...goal, ...themes].slice(0, 2);
}

/** The template's goal-fit ring: the score as a share of the circle */
export function FitRing({ fit }: { fit: GoalFit }) {
	const pct = Math.round(100 * (fit.score ?? 0));
	return (
		<span className="studio-fit-ring" style={{ "--studio-score": `${pct}%` } as CSSProperties} role="img" aria-label={`${fitLabel(fit)}: ${pct}%`} title={fit.why}>
			<b>{pct}%</b>
		</span>
	);
}

/** The template's discovery card (itemCard), with "Apply" in place of the bookmark and the fit's sentence as "Why" */
export function ItemCard({ x, student }: { x: StudioItem; student: StudioStudent }) {
	const icon = x.type === "opening" ? "lighthouse" : x.type === "project" && x.item.kind === "institutional" ? "microscope" : "blocks";
	const chips = topics(x);
	const apply = application(x, student);
	return (
		<article className={`studio-discovery-card studio-brief-card${x.type === "project" ? " studio-project-card" : ""}`}>
			{x.type === "professor" ? (
				<Portrait name={x.item.name} />
			) : (
				<span className="studio-card-icon" aria-hidden>
					<CalmObject name={icon} />
				</span>
			)}
			<div className="studio-result-copy">
				<h3>
					<Link className="studio-item-link" to={hrefOf(x)}>
						{titleOf(x)}
					</Link>
				</h3>
				<p className="studio-meta">{meta(x)}</p>
				{x.item.fit && (
					<p className="studio-meta">
						{fitLabel(x.item.fit)}. {x.item.fit.why}
					</p>
				)}
				{chips.length > 0 && (
					<div className="studio-brief-topics">
						{chips.map((c) => (
							<span key={c.label} className={c.match ? "is-match" : undefined} title={c.match ? "One of your goal skills" : undefined}>
								{c.label}
							</span>
						))}
					</div>
				)}
			</div>
			<div className="studio-brief-side">
				{/* projects show no % fit; professors and openings keep the ring */}
				{x.item.fit && x.type !== "project" && <FitRing fit={x.item.fit} />}
				<div className="studio-card-links">
					<a className="studio-text-link" href={apply.href} aria-label={`${x.type === "professor" ? "Email" : "Apply to"} ${titleOf(x)} by email`}>
						{x.type === "professor" ? "Email" : "Apply"} <span aria-hidden>↗</span>
					</a>
				</div>
			</div>
		</article>
	);
}

export function Rows({ items, student }: { items: StudioItem[]; student: StudioStudent }) {
	return (
		<div className="studio-results">
			{items.map((x) => (
				<ItemCard key={x.item.id} x={x} student={student} />
			))}
		</div>
	);
}
