/**
 * Project Studio: the template's project-studio screen (template/fork-react project-studio.js: hero, search,
 * category tabs, the "For you" feed and each catalogue) on placeholder seed data (docs/fork-redesign, Phase 6).
 * Tabs: For you · Projects · Institutional projects · Professors · Internships/research. No exchanges,
 * partnerships, "Why this fits", bookmarks or My Studio; applying is an email draft. Styled by styles/studio.css.
 */
import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router";
import { allItems, studioApi, type StudioItem, type StudioView } from "@/lib/studio";
import { Empty, Rows, Section } from "./parts";

type Tab = "for-you" | "projects" | "institutional" | "professors" | "openings";
const TABS: [Tab, string, string][] = [
	["for-you", "For you", "Find projects, professors and openings that fit your goal."],
	["projects", "Projects", "Project ideas professors offer for semester and BTech projects."],
	["institutional", "Institutional projects", "Funded research projects at the institute that take student assistants."],
	["professors", "Professors", "Find faculty through the questions and methods that interest you."],
	["openings", "Internships/research", "Internships and research positions outside the institute."],
];

const inTab = (x: StudioItem, tab: Tab) =>
	tab === "for-you" ||
	(tab === "projects" && x.type === "project" && x.item.kind === "project") ||
	(tab === "institutional" && x.type === "project" && x.item.kind === "institutional") ||
	(tab === "professors" && x.type === "professor") ||
	(tab === "openings" && x.type === "opening");

/** Everything a search looks through: titles, descriptions, themes, skills, people and places */
function text(x: StudioItem): string {
	const i = x.item;
	const parts = [...i.skills.map((s) => s.name), ...i.prerequisites.map((p) => p.name)];
	if (x.type === "professor") parts.push(x.item.name, x.item.department, x.item.overview, ...x.item.interests);
	else if (x.type === "project") parts.push(x.item.title, x.item.description, x.item.type, ...x.item.tags, ...x.item.software, ...x.item.professors.map((p) => p.name));
	else parts.push(x.item.title, x.item.description, x.item.organisation, x.item.location, ...x.item.tags);
	return parts.join(" ").toLowerCase();
}

export default function ProjectStudio() {
	const [view, setView] = useState<StudioView | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [params, setParams] = useSearchParams();
	const tab = (TABS.find(([id]) => id === params.get("tab"))?.[0] ?? "for-you") as Tab;
	const query = params.get("q") ?? "";
	const [draft, setDraft] = useState(query);
	const [, label, description] = TABS.find(([id]) => id === tab)!;

	useEffect(() => {
		studioApi.view().then(setView, (err: unknown) => setError(err instanceof Error ? err.message : "Couldn’t load Project Studio"));
	}, []);

	const set = (next: { tab?: Tab; q?: string }) => {
		const t = next.tab ?? tab;
		const q = next.q ?? query;
		setParams({ ...(t === "for-you" ? {} : { tab: t }), ...(q ? { q } : {}) }, { replace: true });
	};

	const items = useMemo(() => (view ? allItems(view) : []), [view]);
	const words = query.toLowerCase().split(/\s+/).filter(Boolean);
	const results = items.filter((x) => inTab(x, tab) && words.every((w) => text(x).includes(w)));

	return (
		<div className="fork-container">
			<div className="fork-page studio">
				<header className="studio-header">
					<div className="studio-header-copy">
						<h1 className="h1">{tab === "for-you" ? "Project Studio" : label}</h1>
						<p className="studio-lede">{description}</p>
					</div>
				</header>
				<form
					className="studio-search"
					role="search"
					onSubmit={(e) => {
						e.preventDefault();
						set({ q: draft.trim() });
					}}
				>
					<label className="studio-search-field">
						<span className="studio-search-icon" aria-hidden />
						<input type="search" name="query" maxLength={180} value={draft} onChange={(e) => setDraft(e.target.value)} aria-label="Search Project Studio" placeholder="Search Project Studio…" />
					</label>
					{query && (
						<button
							type="button"
							className="studio-text-link"
							onClick={() => {
								setDraft("");
								set({ q: "" });
							}}
						>
							Clear
						</button>
					)}
					<button type="submit" className="studio-search-submit">
						Search
					</button>
				</form>
				<nav className="studio-categories" aria-label="Project Studio categories">
					{TABS.map(([id, name]) => (
						<button key={id} type="button" className={`studio-category${tab === id ? " is-active" : ""}`} aria-current={tab === id ? "page" : undefined} onClick={() => set({ tab: id })}>
							{name}
						</button>
					))}
				</nav>

				{error && <p className="practice-note" role="alert">{error}</p>}
				{!view && !error && <p className="practice-note">Loading Project Studio…</p>}
				{view &&
					(tab === "for-you" && !query ? (
						<Feed items={items} view={view} onTab={(t) => set({ tab: t })} />
					) : (
						<section className="studio-section studio-catalogue">
							<div className="studio-section-heading">
								<h2>{query ? `Results for “${query}”` : label}</h2>
								<span className="studio-count" role="status">
									{results.length} {results.length === 1 ? "result" : "results"}
								</span>
							</div>
							{results.length ? (
								<Rows items={results} student={view.student} />
							) : (
								<Empty text="Nothing matches this search.">
									<button
										type="button"
										className="btn secondary sm"
										onClick={() => {
											setDraft("");
											set({ q: "" });
										}}
									>
										Clear the search
									</button>
								</Empty>
							)}
						</section>
					))}
			</div>
		</div>
	);
}

/** "For you": the first few of each kind, ordered by how many goal skills they use */
function Feed({ items, view, onTab }: { items: StudioItem[]; view: StudioView; onTab: (t: Tab) => void }) {
	const groups: [Tab, string, number][] = [
		["projects", "Projects for you", 2],
		["institutional", "Institutional projects", 2],
		["professors", "Professors", 4],
		["openings", "Internships/research", 2],
	];
	return (
		<div className="studio-feed studio-main">
			{groups.map(([t, title, n]) => {
				const list = items.filter((x) => inTab(x, t)).slice(0, n);
				const all = TABS.find(([id]) => id === t)![1];
				return (
					<Section
						key={t}
						title={title}
						action={
							<button type="button" className="studio-text-link" onClick={() => onTab(t)}>
								All {all.toLowerCase()} <span aria-hidden>↗</span>
							</button>
						}
					>
						{list.length ? <Rows items={list} student={view.student} /> : <Empty text="Nothing here yet." />}
					</Section>
				);
			})}
		</div>
	);
}
