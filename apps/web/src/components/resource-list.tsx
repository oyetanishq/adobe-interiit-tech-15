import { useState } from "react";
import type { Resource } from "@/lib/resources";
import "@/styles/resources.css";

/**
 * Where to learn a module (docs/roadmap/domain-roadmaps.md). The API has already ranked the resources (the student's
 * formats first); here a row of tabs filters them by format, and nothing is ever hidden: "All" shows every one.
 * `limit` shows that many per tab before "Show all".
 */
export function ResourceList({ resources, limit = 5 }: { resources: Resource[]; limit?: number }) {
	const [tab, setTab] = useState<string>("all");
	const [more, setMore] = useState(false);
	if (!resources.length) return null;

	const formats = [...new Map(resources.map((r) => [r.format, r.format_label])).entries()].map(([format, label]) => ({
		format,
		label,
		count: resources.filter((r) => r.format === format).length,
		preferred: resources.some((r) => r.format === format && r.preferred),
	}));
	const shown = tab === "all" ? resources : resources.filter((r) => r.format === tab);
	const rows = more ? shown : shown.slice(0, limit);
	const pick = (t: string) => {
		setTab(t);
		setMore(false);
	};

	return (
		<div className="res">
			{formats.length > 1 && (
				<div className="res-tabs" role="tablist" aria-label="Resource format">
					<button type="button" role="tab" aria-selected={tab === "all"} onClick={() => pick("all")}>
						All <span>{resources.length}</span>
					</button>
					{formats.map((f) => (
						<button key={f.format} type="button" role="tab" aria-selected={tab === f.format} onClick={() => pick(f.format)}>
							{f.label} <span>{f.count}</span>
							{f.preferred && <i aria-label="your format" title="Your format" />}
						</button>
					))}
				</div>
			)}
			<ul className="res-cards" role="tabpanel">
				{rows.map((r, i) => (
					<ResourceCard key={`${r.name}-${r.section}-${i}`} r={r} />
				))}
			</ul>
			{shown.length > limit && (
				<button type="button" className="res-show" onClick={() => setMore(!more)}>
					{more ? "Show fewer" : `Show all ${shown.length}`}
				</button>
			)}
		</div>
	);
}

function ResourceCard({ r }: { r: Resource }) {
	const section = r.section && !r.section.toLowerCase().startsWith("whole resource") ? r.section : null;
	const meta = [r.format_label, r.minutes ? `${r.minutes} min` : null, r.difficulty].filter(Boolean).join(" · ");
	const body = (
		<>
			<span className="res-card-text">
				<strong>{r.name}</strong>
				{section && <span>{section}</span>}
				<small>
					{meta}
					{!r.url && " · find it by name"}
				</small>
			</span>
			{r.preferred && <span className="res-tag">Your format</span>}
			{r.url && (
				<svg className="res-go" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
					<path d="M7 17 17 7M8 7h9v9" />
				</svg>
			)}
		</>
	);
	return (
		<li>
			{r.url ? (
				<a className="res-card" href={r.url} target="_blank" rel="noopener noreferrer">
					{body}
				</a>
			) : (
				<div className="res-card">{body}</div>
			)}
		</li>
	);
}
