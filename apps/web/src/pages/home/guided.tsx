/**
 * Home for a student whose only goal is a guided one (docs/guidance-goals/README.md): there is no roadmap, so instead
 * of today's plan it shows the goal, its next date, what Kibo can't check, and the ways on: the Goal page, the
 * semester, the buddy, or adding a tracked goal (which builds a roadmap).
 */
import { useNavigate } from "react-router";
import { ADD_TRACKED_GOAL, whenLabel, STATUS_LABEL, type GuidanceView } from "@/lib/guidance";
import { DashButton, DashLink } from "./parts";
import "@/styles/guidance.css";

export default function GuidedHome({ view, name }: { view: GuidanceView; name: string }) {
	const navigate = useNavigate();
	const next = view.next_milestone;
	return (
		<div id="fork-dashboard" className="dash-ui">
			<div className="dash-guided">
				<header>
					<p className="dash-kicker">Hi {name}</p>
					<h1>{view.name}</h1>
					<p>A guided goal: I’ll help you plan around it, but there’s no roadmap or mastery tracking for it here.</p>
				</header>
				{next && (
					<section className="card">
						<h2>Next date</h2>
						<p>
							<strong>{next.name}</strong> · {whenLabel(next)} · {STATUS_LABEL[next.official_status]}
						</p>
					</section>
				)}
				<section className="card">
					<h2>What I can’t check</h2>
					{view.cannot_verify.slice(0, 3).map((x) => (
						<p key={x}>{x}</p>
					))}
				</section>
				<section className="card">
					<h2>Where to go from here</h2>
					<p>
						{view.coverage.measured} of {view.coverage.areas} skill areas can be measured here; the Goal page has links for every area and
						the courses that overlap.
					</p>
					<div className="dash-guided-actions">
						<DashLink to="/goal" kind="primary" arrow={null}>
							Open the Goal page
						</DashLink>
						<DashLink to="/semester" kind="secondary" arrow={null}>
							Plan your semester
						</DashLink>
						<DashLink to="/buddy" kind="secondary" arrow={null}>
							Ask your buddy
						</DashLink>
						<DashButton kind="text" onClick={() => navigate(ADD_TRACKED_GOAL)}>
							Add a tracked goal
						</DashButton>
					</div>
				</section>
			</div>
		</div>
	);
}
