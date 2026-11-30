import { useState } from "react";
import { Link } from "react-router";
import { ArrowUpRight, Bookmark, Search } from "lucide-react";
import { Button, Input, Select } from "@/components/fork/ui";
import { DOMAINS, SKILLS, type Domain, type Opportunity } from "@/lib/opportunities/catalogue";
import { cyclesFor, daysBetween, windowLabel, type Decisions } from "@/lib/opportunities/radar";
import { Blank, DomainLabel, OpportunityArtwork, SectionHeading, SourceLine } from "./parts";

export default function Catalogue({
	items,
	decisions,
	today,
	to,
	save,
}: {
	items: Opportunity[];
	decisions: Decisions;
	today: string;
	to: (id: string) => string;
	save: (id: string) => void;
}) {
	return (
		<section className="opp-stack">
			<SectionHeading title="Catalogue" detail="Browse programmes, competitions and projects beyond your courses." />
			<Curated items={items} decisions={decisions} today={today} to={to} save={save} />
		</section>
	);
}

function Curated({
	items,
	decisions,
	today,
	to,
	save,
}: {
	items: Opportunity[];
	decisions: Decisions;
	today: string;
	to: (id: string) => string;
	save: (id: string) => void;
}) {
	const [query, setQuery] = useState("");
	const [goal, setGoal] = useState<Domain | "">("");
	const words = query.toLowerCase().trim().split(/\s+/).filter(Boolean);
	const results = items.filter((item) => {
		if (goal && item.domain !== goal) return false;
		const text = [item.name, item.type, item.id, item.about, DOMAINS[item.domain], ...item.exercises.map((id) => SKILLS[id].name)]
			.join(" ")
			.toLowerCase();
		return words.every((word) => text.includes(word));
	});
	return (
		<>
			<div className="opp-catalogue-search" role="search">
				<label className="opp-search">
					<Search size={17} aria-hidden />
					<Input
						type="search"
						value={query}
						onChange={(event) => setQuery(event.target.value)}
						aria-label="Search opportunities"
						placeholder="Search opportunities or skills…"
					/>
				</label>
				<Select aria-label="Filter by goal" value={goal} onChange={(event) => setGoal(event.target.value as Domain | "")}>
					<option value="">All goals</option>
					{Object.entries(DOMAINS).map(([value, label]) => (
						<option value={value} key={value}>
							{label}
						</option>
					))}
				</Select>
			</div>
			<p className="opp-meta" role="status">
				{results.length} {results.length === 1 ? "opportunity" : "opportunities"}
			</p>
			{results.length ? (
				<ul className="opp-catalogue-list">
					{results.map((item) => {
						const cycle = cyclesFor(item, today).find((period) => period.closes >= today);
						const saved = !!decisions[item.id]?.saved;
						return (
							<li className="opp-catalogue-item" key={item.id}>
								<OpportunityArtwork type={item.type} />
								<div>
									<h3>
										<Link to={to(item.id)}>
											{item.name} <ArrowUpRight size={14} aria-hidden />
										</Link>
									</h3>
									<p className="opp-meta">
										<DomainLabel item={item} />
									</p>
									<p>{windowLabel(item, cycle)}</p>
									<SourceLine item={item} stale={daysBetween(item.source.checked, today) > 365} />
								</div>
								<Button
									size="sm"
									variant={saved ? "secondary" : "ghost"}
									aria-pressed={saved}
									aria-label={`${saved ? "Unsave" : "Save"} ${item.name}`}
									className="opp-bookmark"
									onClick={() => save(item.id)}
								>
									<Bookmark size={18} fill={saved ? "currentColor" : "none"} aria-hidden />
								</Button>
							</li>
						);
					})}
				</ul>
			) : (
				<Blank title="No opportunities match">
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
				</Blank>
			)}
		</>
	);
}
