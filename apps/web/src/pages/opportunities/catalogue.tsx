/**
 * The Catalogue tab: the whole curated list from data/knowledge_base/opportunities.json, as the template's cards (art by
 * type, domain line, window, source, bookmark), with search and a goal filter. A title opens the shared drawer
 * (shared.tsx) over the tab, so there is no individual page or route for an item.
 */
import { useMemo, useState } from "react";
import { ArrowUpRight, Bookmark, Gauge, Search } from "lucide-react";
import Illustration from "@/components/fork/illustration";
import { Button, Input, Select } from "@/components/fork/ui";
import type { Domain } from "@/lib/opportunities";
import { CARD_ART, percent, windowLabel, type OpportunitiesState } from "@/lib/opportunity-view";
import { SourceLine } from "./shared";

export default function Catalogue({ state, onOpen }: { state: OpportunitiesState; onOpen: (id: string) => void }) {
	const { data, error, busy, toggleSaved } = state;
	const items = data?.items ?? null;
	const [query, setQuery] = useState("");
	const [goal, setGoal] = useState<Domain | "">("");

	const results = useMemo(() => {
		const words = query.toLowerCase().trim().split(/\s+/).filter(Boolean);
		return (items ?? []).filter((item) => {
			if (goal && item.domain !== goal) return false;
			const text = [
				item.name,
				item.type,
				item.id,
				item.about,
				item.domain_label,
				item.location,
			]
				.join(" ")
				.toLowerCase();
			return words.every((word) => text.includes(word));
		});
	}, [items, goal, query]);

	const domains = useMemo(() => [...new Set((items ?? []).map((item) => item.domain))], [items]);
	const domainLabel = (domain: Domain) => items?.find((item) => item.domain === domain)?.domain_label ?? domain;

	return (
		<section className="opp-stack" aria-labelledby="opp-catalogue-title">
			<header className="opp-section-heading">
				<div>
					<h2 id="opp-catalogue-title">Catalogue</h2>
					<p>Browse programmes, competitions and projects beyond your courses.</p>
				</div>
			</header>

			<div className="opp-catalogue-search" role="search">
				<label className="opp-search">
					<Search size={17} aria-hidden />
					<Input
						type="search"
						value={query}
						onChange={(event) => setQuery(event.target.value)}
						aria-label="Search opportunities"
						placeholder="Search opportunities…"
					/>
				</label>
				<Select aria-label="Filter by goal" value={goal} onChange={(event) => setGoal(event.target.value as Domain | "")}>
					<option value="">All goals</option>
					{domains.map((domain) => (
						<option value={domain} key={domain}>
							{domainLabel(domain)}
						</option>
					))}
				</Select>
			</div>

			{error && <p className="opp-meta" role="alert">{error}</p>}
			{!items && !error && <p className="opp-meta">Loading the catalogue…</p>}

			{items && (
				<>
					<p className="opp-meta" role="status">
						{results.length} {results.length === 1 ? "opportunity" : "opportunities"}
					</p>
					{results.length ? (
						<ul className="opp-catalogue-list">
							{results.map((item) => (
								<li className="opp-catalogue-item" key={item.id}>
									<Illustration name={CARD_ART[item.type] ?? "computation"} className="opp-card-art" />
									<div>
										<h3>
											<button
												type="button"
												className="opp-catalogue-open"
												onClick={() => onOpen(item.id)}
												aria-haspopup="dialog"
											>
												{item.name} <ArrowUpRight size={14} aria-hidden />
											</button>
										</h3>
										<p className="opp-meta">
											{item.domain_label} · {item.type} · {item.location}
										</p>
										<p>{windowLabel(item.window)}</p>
										{item.match && item.match.fit > 0 && (
											<p className="opp-fit-chip">
												<Gauge size={13} aria-hidden /> {percent(item.match.fit)} goal fit
											</p>
										)}
										<SourceLine item={item} />
									</div>
									<Button
										size="sm"
										variant={item.saved ? "secondary" : "ghost"}
										aria-pressed={item.saved}
										aria-label={`${item.saved ? "Unsave" : "Save"} ${item.name}`}
										className="opp-bookmark"
										disabled={busy === item.id}
										onClick={() => toggleSaved(item)}
									>
										<Bookmark size={18} fill={item.saved ? "currentColor" : "none"} aria-hidden />
									</Button>
								</li>
							))}
						</ul>
					) : (
						<div className="opp-blank">
							<h3>No opportunities match</h3>
							<div>
								<Button
									variant="secondary"
									size="sm"
									onClick={() => {
										setQuery("");
										setGoal("");
									}}
								>
									Clear filters
								</Button>
							</div>
						</div>
					)}
				</>
			)}

		</section>
	);
}
