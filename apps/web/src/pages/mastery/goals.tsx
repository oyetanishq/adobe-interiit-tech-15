/**
 * Mastery's My goals tab (strategy B15): readiness for every goal the student works towards, from the same evidence
 * (mastery is per topic, so a skill two goals share counts for both). Each goal shows its gap, its part of the weekly
 * goal time, its own date, whether it fits in the roadmap, and its interest strength (handoff F-064): how much the
 * student's own choices point to it. Kibo never changes the main goal by itself.
 *
 * Other goals can be compared here; opening one is a small interest signal (once a day per goal). Adding or
 * changing goals is a preview on What Kibo knows. Styled by styles/mastery.css.
 */
import { useEffect, useState } from "react";
import { Link } from "react-router";
import { ChevronDown } from "lucide-react";
import { fmtDate, hm, learnApi, type ActiveGoal, type GapBand, type GoalInterest, type GoalReadiness, type GoalsView } from "@/lib/learn";

type Tone = "done" | "here" | "soon" | "alert" | "faint" | "plain";
const GAP_TONE: Record<GapBand, Tone> = { SMALL: "done", MODERATE: "soon", LARGE: "alert", UNKNOWN: "faint" };

function Pill({ tone, children }: { tone: Tone; children: React.ReactNode }) {
	return <span className={`mst-pill is-${tone}`}>{children}</span>;
}

const gapText = (band: GapBand) => (band === "UNKNOWN" ? "No evidence yet" : `Gap ${band.toLowerCase()}`);
const interestPill = (i: GoalInterest | null) => (i ? <Pill tone={i.band === "PRIMARY" ? "done" : "plain"}>{i.band === "PRIMARY" ? "Main goal" : "Exploring"}</Pill> : null);

/** Readiness as a slim bar: 1 − gap over the tested skills; no evidence leaves it empty */
function Meter({ gap, band }: { gap: number | null; band: GapBand }) {
	return (
		<span className={`mst-meter is-${band === "SMALL" ? "done" : "here"}`} aria-hidden>
			<i style={{ width: `${Math.round((gap === null ? 0 : 1 - gap) * 100)}%` }} />
		</span>
	);
}

/** What the gap is made of, and how the goal relates to the main one */
function Details({ goal }: { goal: GoalReadiness }) {
	return (
		<>
			<h3>Largest gaps</h3>
			{goal.largest_gaps.length ? (
				<ul className="mst-checks">
					{goal.largest_gaps.map((g) => (
						<li key={g.skill}>
							<Pill tone={g.shown >= 0.8 ? "done" : g.shown >= 0.5 ? "soon" : "alert"}>{Math.round(g.shown * 100)}% shown</Pill>
							<span>
								<strong>{g.skill}</strong> <small>necessity {g.necessity}</small>
							</span>
						</li>
					))}
				</ul>
			) : (
				<p className="mst-note">{goal.gap === null ? "No skill of this goal is tested yet." : "No gap in the tested skills."}</p>
			)}
			<p className="mst-note">
				{goal.unknown_skills.length > 0 && `${goal.unknown_skills.length} skill${goal.unknown_skills.length > 1 ? "s have" : " has"} no evidence yet: that’s unknown, not zero. `}
				{goal.shares_skills_with_primary !== null && `${Math.round(goal.shares_skills_with_primary * 100)}% of its skills are also in your main goal, so that work counts for both. `}
				{goal.interest && `Interest ${goal.interest.pi.toFixed(2)}.`}
			</p>
		</>
	);
}

function GoalCard({ goal }: { goal: ActiveGoal }) {
	const [open, setOpen] = useState(goal.primary);
	return (
		<article className={`mst-skill${open ? " is-open" : ""}`}>
			<button type="button" className="mst-skill-head" aria-expanded={open} onClick={() => setOpen(!open)}>
				<span className="mst-skill-name">
					<strong>{goal.name}</strong>
					<Pill tone={goal.primary ? "here" : "plain"}>{goal.primary ? "Main" : `Goal ${goal.rank + 1}`}</Pill>
				</span>
				<span className="mst-skill-progress">
					<Meter gap={goal.gap} band={goal.gap_band} />
					<small>
						{Math.round(goal.share * 100)}% of goal time · by {fmtDate(goal.hard_date)}
						{goal.plan?.finish_date ? ` · done ${fmtDate(goal.plan.finish_date)}` : ""}
						{goal.plan?.goal_minutes ? ` · ${hm(goal.plan.goal_minutes)} planned` : ""}
					</small>
				</span>
				<span className="mst-skill-status">
					{interestPill(goal.interest)}
					{goal.plan && <Pill tone={goal.plan.status === "fits" ? "done" : "alert"}>{goal.plan.status === "fits" ? "Fits its date" : `Short by ${hm(goal.plan.shortfall_minutes)}`}</Pill>}
					<Pill tone={GAP_TONE[goal.gap_band]}>{gapText(goal.gap_band)}</Pill>
				</span>
				<ChevronDown size={17} className="mst-chevron" aria-hidden />
			</button>
			{open && (
				<div className="mst-skill-body">
					<Details goal={goal} />
					{!goal.plan && !goal.primary && <p className="mst-note">Not in your roadmap yet: accept the preview to plan for it.</p>}
				</div>
			)}
		</article>
	);
}

/** A goal not taken yet: comparing it is the student's own choice, and a small interest signal */
function OptionCard({ goal }: { goal: GoalReadiness }) {
	const [open, setOpen] = useState(false);
	const toggle = () => {
		if (!open) void learnApi.exploreGoal(goal.variant_id, "comparison").catch(() => undefined);
		setOpen(!open);
	};
	return (
		<article className={`mst-skill${open ? " is-open" : ""}`}>
			<button type="button" className="mst-skill-head" aria-expanded={open} onClick={toggle}>
				<span className="mst-skill-name">
					<strong>{goal.name}</strong>
				</span>
				<span className="mst-skill-progress">
					<Meter gap={goal.gap} band={goal.gap_band} />
					<small>{open ? "From the same evidence as your main goal" : "Compare with your main goal"}</small>
				</span>
				<span className="mst-skill-status">
					{interestPill(goal.interest)}
					<Pill tone={GAP_TONE[goal.gap_band]}>{gapText(goal.gap_band)}</Pill>
				</span>
				<ChevronDown size={17} className="mst-chevron" aria-hidden />
			</button>
			{open && (
				<div className="mst-skill-body">
					<Details goal={goal} />
					<p className="mst-note">
						To work towards it too, add it under <Link to="/profile/knows#goal-goals">Other goals</Link>. To make it your main goal, change your goal there. You see a preview first.
					</p>
				</div>
			)}
		</article>
	);
}

export default function MyGoals() {
	const [view, setView] = useState<GoalsView | null>(null);
	const [error, setError] = useState<string | null>(null);
	useEffect(() => {
		learnApi.masteryGoals().then(setView, (e: Error) => setError(e.message));
	}, []);
	if (error) {
		return (
			<p className="mst-note" role="alert">
				{error === "no goal yet" ? "Set a goal on your roadmap first: mastery is measured against it." : error}
			</p>
		);
	}
	if (!view) return <p className="mst-note">Loading your goals…</p>;
	const leader = view.interest.leader ? [...view.goals, ...view.options].find((g) => g.variant_id === view.interest.leader) : null;
	return (
		<div className="mst-stack">
			<section className="mst-skills" aria-labelledby="mst-goals-title">
				<header className="mst-section-heading">
					<h2 id="mst-goals-title">Your goals</h2>
					<p>
						Each goal gets its part of your weekly goal time until its own date. Skills two goals share are planned once and count for both.{" "}
						<Link to="/profile/knows#goal-goals">Change your goals</Link>.
					</p>
				</header>
				{view.goals.map((g) => (
					<GoalCard key={g.variant_id} goal={g} />
				))}
			</section>
			<p className="mst-note mst-note-card">
				Interest shows how much your own choices point to a goal: ranking your goals counts most, comparing a goal counts a little, and older choices fade over {view.interest.rules.decay_days} days. A goal is your main goal only when you chose it.
				{leader && ` Your choices now lean to ${leader.name}. Kibo won’t switch your goal for you.`}
				{view.interest.last_pivot && ` You changed your main goal on ${fmtDate(view.interest.last_pivot.at)}.`}
			</p>
			{view.options.length > 0 && (
				<section className="mst-skills" aria-labelledby="mst-options-title">
					<header className="mst-section-heading">
						<h2 id="mst-options-title">Other goals</h2>
						<p>How close you already are to each, from the answers you have given. Open one to compare.</p>
					</header>
					{view.options.map((g) => (
						<OptionCard key={g.variant_id} goal={g} />
					))}
				</section>
			)}
		</div>
	);
}
