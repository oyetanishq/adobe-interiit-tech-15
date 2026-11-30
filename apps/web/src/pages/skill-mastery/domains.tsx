import { Link } from "react-router";
import { ChevronRight } from "lucide-react";
import Illustration from "@/components/fork/illustration";
import type { CapabilityDomain } from "@/lib/skill-mastery/domains";

export function DomainProgress({ item, compact = false }: { item: CapabilityDomain; compact?: boolean }) {
	const { score, planned, value, detail, sources, counts } = item;
	const summary = compact && counts.assessed && !counts.targets ? `${counts.demonstrated}/${counts.total} demonstrated` : detail;
	const coverage = compact && score === undefined && counts.assessed ? ` · ${counts.assessed} assessed` : "";
	return (
		<span className="ms-domain-status">
			<span className="ms-domain-title"><strong>{item.name}</strong>{score !== undefined && <b>{score}%{planned && <small> target</small>}</b>}</span>
			{value > 0 && <span className={`ms-domain-meter${planned ? " is-planned" : ""}`} aria-hidden="true"><i style={{ width: `${value}%` }} /></span>}
			<small title={sources.map((source) => source.title).join(", ") || undefined}>{summary}{coverage}</small>
			{!compact && sources.length > 0 && <small className="ms-domain-source">{sources[0].title}{sources.length > 1 && ` + ${sources.length - 1} more`}</small>}
		</span>
	);
}

export function CapabilityDomains({ items, href }: { items: CapabilityDomain[]; href: (domain: string) => string }) {
	const sorted = [...items].sort((a, b) => b.value - a.value || b.counts.observed - a.counts.observed || b.sources.length - a.sources.length);
	const hasEvidence = sorted.some((item) => item.score !== undefined || item.counts.observed || item.sources.length);
	if (!hasEvidence) return null;
	const list = (rows: CapabilityDomain[]) => (
		<ul className="ms-domain-rows">
			{rows.map((item) => <li key={item.name}><Link to={href(item.name)} style={item.style}>
				<Illustration name={item.art} size={32} /><DomainProgress item={item} /><ChevronRight size={16} aria-hidden />
			</Link></li>)}
		</ul>
	);
	return (
		<section className="ms-overview-card ms-domain-overview" aria-labelledby="ms-domain-overview-title">
			<header className="ms-overview-heading"><div><h2 id="ms-domain-overview-title">Capability domains</h2><p>{sorted.some((item) => item.score !== undefined) ? "Example mastery scores and assessment coverage." : "Where you have study, practice, or assessment evidence."}</p></div></header>
			{list(sorted.slice(0, 5))}
			{sorted.length > 5 && <details><summary>Explore all {sorted.length} domains</summary>{list(sorted.slice(5))}</details>}
		</section>
	);
}
