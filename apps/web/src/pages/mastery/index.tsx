/**
 * Mastery (it was My Growth), in the FORK look: a hero and its tabs.
 *
 * - Overview (overview.tsx): the old My Growth page, redesigned, with the same content.
 * - My skills (skills.tsx): the goal's skills as a web on two days, by default onboarding and today, with a growth bar
 *   for each skill.
 * - My goals (goals.tsx): readiness, share, date and interest strength for each goal the student works towards (B15).
 * - Achievements: coming soon.
 *
 * The tab is kept in the URL (?tab=skills). Styled by styles/mastery.css.
 */
import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router";
import { learnApi, type MasteryView, type SetList } from "@/lib/learn";
import { toast } from "@/lib/toast";
import Overview from "./overview";
import MyGoals from "./goals";
import MySkills from "./skills";
import SkillTree from "./tree";
import "@/styles/mastery.css";

const TABS = [
	["overview", "Overview"],
	["skills", "My skills"],
	["tree", "Skill atlas"],
	["goals", "My goals"],
	["achievements", "Achievements"],
] as const;
type Tab = (typeof TABS)[number][0];

export default function Mastery() {
	const [params, setParams] = useSearchParams();
	const tab: Tab = TABS.find(([key]) => key === params.get("tab"))?.[0] ?? "overview";
	const [view, setView] = useState<MasteryView | null>(null);
	const [sets, setSets] = useState<SetList | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [busy, setBusy] = useState(false);
	const navigate = useNavigate();

	useEffect(() => {
		learnApi.mastery().then(setView, (e: Error) => setError(e.message));
		learnApi.sets().then(setSets, () => undefined);
	}, []);

	const start = async (kind: string, skill?: string) => {
		setBusy(true);
		try {
			const set = await learnApi.startSet(kind, skill);
			void navigate(`/practice/set/${set.id}`);
		} catch (e) {
			toast(e instanceof Error ? e.message : "Couldn’t start the set");
		} finally {
			setBusy(false);
		}
	};

	const open = (next: Tab) => {
		const query = new URLSearchParams(params);
		if (next === "overview") query.delete("tab");
		else query.set("tab", next);
		setParams(query, { replace: true });
	};

	return (
		<div className="fork-container">
			<div className="fork-page mastery">
				<header className="mst-hero">
					<div>
						{view && <p className="mst-eyebrow">Goal · {view.goal.name}</p>}
						<h1 className="h1">Mastery</h1>
						<p>Three levels: each topic, each skill and the goal. Only a first attempt at a question counts, and finishing a module counts as completed, never as mastered.</p>
					</div>
					<img className="mst-hero-art" src="/fork/journey/engineering-summit.webp" alt="" width={300} height={200} decoding="async" />
				</header>

				<nav className="mst-nav" aria-label="Mastery views">
					{TABS.map(([key, label]) => (
						<button key={key} type="button" aria-current={tab === key ? "page" : undefined} onClick={() => open(key)}>
							{label}
						</button>
					))}
				</nav>

				{tab === "overview" ? (
					view ? (
						<Overview view={view} sets={sets} busy={busy} start={(kind, skill) => void start(kind, skill)} />
					) : error ? (
						<p className="mst-note" role="alert">
							{error === "no goal yet" ? "Set a goal on your roadmap first: mastery is measured against it." : error}
						</p>
					) : (
						<p className="mst-note">Loading your mastery…</p>
					)
				) : tab === "skills" ? (
					<MySkills />
				) : tab === "tree" ? (
					view ? (
						<SkillTree view={view} />
					) : (
						<p className="mst-note" role={error ? "alert" : undefined}>
							{error ? (error === "no goal yet" ? "Set a goal on your roadmap first: mastery is measured against it." : error) : "Loading your mastery…"}
						</p>
					)
				) : tab === "goals" ? (
					<MyGoals />
				) : (
					<section className="mst-card mst-soon" aria-labelledby="mst-soon-title">
						<h2 id="mst-soon-title">Achievements</h2>
						<p>Badges and milestones for what you’ve mastered will collect here.</p>
						<p className="mst-soon-note">Coming soon.</p>
					</section>
				)}
			</div>
		</div>
	);
}
