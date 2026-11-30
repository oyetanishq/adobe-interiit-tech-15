import { useEffect, useState } from "react";
import { useSearchParams } from "react-router";
import { Button, Input } from "@/components/fork/ui";
import { allItems, studioApi, type StudioItem, type StudioView } from "@/lib/studio";
import { Empty, Rows, Section } from "./parts";

const COLLECTIONS = [
	["for-you", "For you"],
	["projects", "Projects"],
	["institutional", "Institutional projects"],
	["professors", "Professors"],
	["openings", "Internships & research"],
] as const;

type Collection = (typeof COLLECTIONS)[number][0];

const inCollection = (item: StudioItem, collection: Collection) =>
	collection === "for-you" ||
	(item.type === "project" && collection === (item.item.kind === "project" ? "projects" : "institutional")) ||
	(item.type === "professor" && collection === "professors") ||
	(item.type === "opening" && collection === "openings");

function searchable(x: StudioItem) {
	const parts = [...x.item.skills.map((s) => s.name), ...x.item.prerequisites.map((p) => p.name)];
	if (x.type === "professor") parts.push(x.item.name, x.item.department, x.item.overview, ...x.item.interests);
	else if (x.type === "project")
		parts.push(x.item.title, x.item.description, x.item.type, ...x.item.tags, ...x.item.software, ...x.item.professors.map((p) => p.name));
	else parts.push(x.item.title, x.item.description, x.item.organisation, x.item.location, ...x.item.tags);
	return parts.join(" ").toLowerCase();
}

/** The projects, faculty and openings discoverable from the Projects & faculty tab. */
export default function CampusProjects() {
	const [view, setView] = useState<StudioView | null>(null);
	const [error, setError] = useState(false);
	const [attempt, setAttempt] = useState(0);
	const [params, setParams] = useSearchParams();
	const collection = COLLECTIONS.find(([id]) => id === params.get("collection"))?.[0] ?? "for-you";
	const query = params.get("q") ?? "";
	const set = (key: "collection" | "q", value: string) =>
		setParams((previous) => {
			const next = new URLSearchParams(previous);
			if (value) next.set(key, value);
			else next.delete(key);
			return next;
		});
	useEffect(() => {
		let active = true;
		studioApi.view().then(
			(value) => {
				if (active) setView(value);
			},
			() => {
				if (active) setError(true);
			},
		);
		return () => {
			active = false;
		};
	}, [attempt]);
	const words = query.toLowerCase().split(/\s+/).filter(Boolean);
	const items = view ? allItems(view) : [];
	const results = items.filter((item) => inCollection(item, collection) && words.every((word) => searchable(item).includes(word)));
	const grouped = collection === "for-you" && !query;
	return (
		<section className="studio opp-campus">
			<header className="opp-section-heading">
				<h2>Projects &amp; faculty</h2>
			</header>
			<form
				key={query}
				className="opp-catalogue-search"
				role="search"
				onSubmit={(event) => {
					event.preventDefault();
					set("q", String(new FormData(event.currentTarget).get("query")).trim());
				}}
			>
				<Input
					type="search"
					name="query"
					defaultValue={query}
					maxLength={180}
					aria-label="Search campus listings"
					placeholder="Search projects, faculty and openings…"
				/>
				<Button type="submit" className="opp-primary">
					Search
				</Button>
				{query && (
					<Button variant="ghost" onClick={() => set("q", "")}>
						Clear
					</Button>
				)}
			</form>
			<nav className="studio-categories" aria-label="Projects & faculty categories">
				{COLLECTIONS.map(([id, label]) => (
					<button
						key={id}
						type="button"
						className={`studio-category${collection === id ? " is-active" : ""}`}
						aria-pressed={id === collection}
						onClick={() => set("collection", id === "for-you" ? "" : id)}
					>
						{label}
					</button>
				))}
			</nav>
			{view?.placeholder && <p className="opp-meta">The institute directory contains illustrative listings.</p>}
			{error && (
				<div className="opp-blank">
					<p role="alert">Campus listings could not be loaded.</p>
					<Button
						size="sm"
						variant="secondary"
						onClick={() => {
							setError(false);
							setAttempt((n) => n + 1);
						}}
					>
						Try again
					</Button>
				</div>
			)}
			{!view && !error && (
				<p className="opp-meta" role="status">
					Loading campus listings…
				</p>
			)}
			{view &&
				(grouped ? (
					<CampusFeed view={view} items={items} onCollection={(next) => set("collection", next)} />
				) : (
					<Section
						title={query ? `Results for “${query}”` : COLLECTIONS.find(([id]) => id === collection)![1]}
						action={
							<span className="studio-count" role="status">
								{results.length} {results.length === 1 ? "listing" : "listings"}
							</span>
						}
					>
						{results.length ? (
							<Rows items={results} student={view.student} />
						) : (
							<Empty text="Nothing matches this search.">
								{query && (
									<Button size="sm" variant="secondary" onClick={() => set("q", "")}>
										Clear the search
									</Button>
								)}
							</Empty>
						)}
					</Section>
				))}
		</section>
	);
}

const GROUPS: [Collection, string, number][] = [
	["projects", "Projects for you", 2],
	["institutional", "Institutional projects", 2],
	["professors", "Professors", 4],
	["openings", "Internships & research", 2],
];

function CampusFeed({ items, view, onCollection }: { items: StudioItem[]; view: StudioView; onCollection: (next: Collection) => void }) {
	return (
		<div className="studio-feed studio-main">
			{GROUPS.map(([collection, title, limit]) => {
				const shown = items.filter((item) => inCollection(item, collection)).slice(0, limit);
				const name = COLLECTIONS.find(([id]) => id === collection)![1];
				return (
					<Section
						key={collection}
						title={title}
						action={
							<button type="button" className="studio-text-link" onClick={() => onCollection(collection)}>
								All {name.toLowerCase()} <span aria-hidden>↗</span>
							</button>
						}
					>
						{shown.length ? <Rows items={shown} student={view.student} /> : <Empty text="Nothing here yet." />}
					</Section>
				);
			})}
		</div>
	);
}
