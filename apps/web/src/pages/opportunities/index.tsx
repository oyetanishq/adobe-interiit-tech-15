/**
 * Opportunities: Project Studio renamed and opened up (docs/fork-redesign). The hero carries the discovery art;
 * the tabs below it are the places the page will grow into. "Projects & faculty" embeds the whole Project Studio
 * catalogue; "Catalogue" lists the curated opportunities from the seed file, with saved bookmarks; "Window timeline"
 * lays their application windows over twelve months. Both share one load and one item drawer (shared.tsx), so an
 * item never has its own page. "For you" shows its heading with a coming-soon note. The old /project-studio routes redirect here. Styled by
 * styles/opportunities.css.
 */
import { useCallback, useState } from "react";
import { Navigate, useNavigate, useParams, useSearchParams } from "react-router";
import Catalogue from "@/pages/opportunities/catalogue";
import { useOpportunities } from "@/lib/opportunity-view";
import { OpportunityDrawer } from "@/pages/opportunities/shared";
import Timeline from "@/pages/opportunities/timeline";
import ProjectStudio from "@/pages/studio";

const TABS = [
	["for-you", "For you", "Find projects, professors and openings that fit your goal."],
	["projects", "Projects & faculty", "Project ideas, funded work and the professors behind them."],
	["timeline", "Window timeline", "When each opportunity opens, closes and what to prepare before then."],
	["catalogue", "Catalogue", "Everything on offer, saved and sorted the way you like."],
] as const;
type Tab = (typeof TABS)[number][0];

/** /project-studio and /project-studio/:id (bookmarks, old links) land on the renamed page */
export function LegacyStudioRedirect() {
	const { id } = useParams();
	return <Navigate to={id ? `/opportunities/${encodeURIComponent(id)}` : "/opportunities"} replace />;
}

export default function Opportunities() {
	const [params, setParams] = useSearchParams();
	const navigate = useNavigate();
	const tab = (TABS.find(([key]) => key === params.get("tab"))?.[0] ?? "for-you") as Tab;
	const [, label, description] = TABS.find(([key]) => key === tab)!;
	const opportunities = useOpportunities(tab === "catalogue" || tab === "timeline");
	const [openId, setOpenId] = useState<string | null>(null);
	const openItem = opportunities.data?.items.find((item) => item.id === openId) ?? null;
	const closeDrawer = useCallback(() => setOpenId(null), []);
	const focus = tab === "timeline" ? (params.get("focus") ?? undefined) : undefined;

	const open = (next: Tab, extra?: Record<string, string>) => {
		const values = new URLSearchParams(params);
		if (next === "for-you") values.delete("tab");
		else values.set("tab", next);
		values.delete("focus");
		for (const [key, value] of Object.entries(extra ?? {})) values.set(key, value);
		// the catalogue's own search and tabs only belong to Projects & faculty
		if (next !== "projects") {
			values.delete("q");
			values.delete("view");
		}
		setParams(values, { replace: true });
	};

	return (
		<div className="fork-container">
			<div className="fork-page opportunities">
				<header className="opp-hero">
					<div className="opp-hero-copy">
						<h1 className="h1">Opportunities</h1>
						<p>Find your next project, competition or faculty mentor.</p>
					</div>
					<img className="opp-hero-art" src="/fork/journey/discovery.webp" alt="" width={300} height={200} decoding="async" />
				</header>

				<nav className="opp-nav" aria-label="Opportunities views">
					{TABS.map(([key, name]) => (
						<button key={key} type="button" aria-current={tab === key ? "page" : undefined} onClick={() => open(key)}>
							{name}
						</button>
					))}
				</nav>

				{tab === "projects" ? (
					<ProjectStudio embedded />
				) : tab === "catalogue" ? (
					<Catalogue state={opportunities} onOpen={setOpenId} />
				) : tab === "timeline" ? (
					<Timeline key={focus ?? "timeline"} state={opportunities} focus={focus} onOpen={setOpenId} />
				) : (
					<section className="opp-soon" aria-labelledby="opp-soon-title">
						<h2 id="opp-soon-title">{label}</h2>
						<p>{description}</p>
						<p className="opp-soon-note">
							Coming soon.{" "}
							<button type="button" className="opp-text-link" onClick={() => navigate("/opportunities?tab=projects")}>
								Browse projects and faculty
							</button>
						</p>
					</section>
				)}

				{openItem && (
					<OpportunityDrawer
						item={openItem}
						busy={opportunities.busy === openItem.id}
						onToggle={opportunities.toggleSaved}
						onClose={closeDrawer}
						onTimeline={(id) => {
							setOpenId(null);
							open("timeline", { focus: id });
							window.scrollTo({ top: 0, behavior: "smooth" });
						}}
					/>
				)}
			</div>
		</div>
	);
}
