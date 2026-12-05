/**
 * The Goal page for a guidance-only goal (docs/guidance-goals/README.md): UPSC, a startup, MS abroad / PhD or MBA /
 * CAT. It says first what the buddy can and cannot check, then the goal's skill areas (real mastery only where an
 * area shares tracked topics), related courses with whether they are still open, dated milestones with their
 * sources, and starting links. /goal shows the student's own; /goal?preview=<id> any of them, to choose one.
 * Styled by styles/guidance.css.
 */
import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { Decision } from "@/components/buddy/chat";
import type { Proposal } from "@/lib/learn";
import { knowsApi } from "@/lib/knows";
import { ADD_TRACKED_GOAL, COURSE_TONE, guidanceApi, STATUS_LABEL, whenLabel, type GuidanceSkill, type GuidanceView, type Milestone } from "@/lib/guidance";
import { toast } from "@/lib/toast";
import "@/styles/guidance.css";

const message = (e: unknown) => (e instanceof Error ? e.message : "Something went wrong");

export default function GoalPage() {
	const [params] = useSearchParams();
	const preview = params.get("preview");
	const navigate = useNavigate();
	const key = preview ?? "";
	// what was loaded, for which goal: a result for another goal (the previous preview) counts as not loaded yet
	const [loaded, setLoaded] = useState<{ key: string; view?: GuidanceView; error?: string } | null>(null);
	const [busy, setBusy] = useState(false);
	const [cards, setCards] = useState<Proposal[]>([]);

	useEffect(() => {
		let live = true;
		(key ? guidanceApi.preview(key) : guidanceApi.mine()).then(
			(v) => live && setLoaded({ key, view: v }),
			(e) => live && setLoaded({ key, error: message(e) }),
		);
		return () => {
			live = false;
		};
	}, [key]);
	const current = loaded?.key === key ? loaded : null;
	const view = current?.view ?? null;
	const error = current?.error ?? null;

	const groups = useMemo(() => {
		const out = new Map<string, GuidanceSkill[]>();
		for (const s of view?.skills ?? []) out.set(s.area || "Other", [...(out.get(s.area || "Other") ?? []), s]);
		return [...out.entries()];
	}, [view]);

	if (error)
		return (
			<div className="fork-container">
				<div className="fork-page guide">
					<p className="guide-empty">{error === "No guidance goal chosen" ? "You haven’t chosen a guided goal." : error}</p>
					<GoalPicker />
				</div>
			</div>
		);
	if (!view)
		return (
			<div className="fork-container">
				<div className="fork-page guide">
					<p className="guide-empty">Loading…</p>
				</div>
			</div>
		);

	const choose = async (id: string | null) => {
		setBusy(true);
		try {
			await guidanceApi.choose(id);
			toast(id ? `${view.name} is now your guided goal` : "Guided goal removed");
			navigate(id ? "/goal" : "/", { replace: true });
		} catch (e) {
			toast(message(e));
		} finally {
			setBusy(false);
		}
	};

	const pauseFor = async (b: GuidanceView["exam_breaks"][number]) => {
		try {
			const p = await knowsApi.propose({ tool: "add_break", args: { from: b.from, to: b.to, reason: b.reason, kind: "exam" } });
			setCards((c) => [...c, p]);
		} catch (e) {
			toast(message(e));
		}
	};

	return (
		<div className="fork-container">
			<div className="fork-page guide">
				<header className="view-header">
					<div>
						<p className="eyebrow">
							<span className="dot" /> {view.is_mine ? "Your guided goal" : "A goal we guide"}
						</p>
						<h1 className="h1">{view.name}</h1>
						<p className="sub">{view.description}</p>
						<div className="guide-pills">
							<span className="pill">Guided, not tracked</span>
							<span className="pill">
								{view.coverage.measured} of {view.coverage.areas} areas measured here
							</span>
							<span className="pill" title={view.hours_per_week.note}>
								{view.hours_per_week.low}–{view.hours_per_week.high} h a week (estimate)
							</span>
						</div>
					</div>
					<div className="guide-actions">
						{!view.is_mine && (
							<button type="button" className="btn" disabled={busy} onClick={() => void choose(view.goal_id)}>
								Make this my guided goal
							</button>
						)}
						{view.is_mine && view.tracked_goal && (
							<button type="button" className="btn secondary sm" disabled={busy} onClick={() => void choose(null)}>
								Remove this goal
							</button>
						)}
						{!view.has_roadmap && (
							<button type="button" className="btn secondary sm" onClick={() => navigate(ADD_TRACKED_GOAL)}>
								Add a tracked goal
							</button>
						)}
					</div>
				</header>

				<section className="guide-honest" aria-label="What Kibo can and can't check">
					<div className="card">
						<h2>What I can check</h2>
						<ul>
							{view.can_verify.map((x) => (
								<li key={x}>{x}</li>
							))}
						</ul>
					</div>
					<div className="card guide-cannot">
						<h2>What I can’t check</h2>
						<ul>
							{view.cannot_verify.map((x) => (
								<li key={x}>{x}</li>
							))}
						</ul>
					</div>
				</section>

				{!view.has_roadmap && (
					<p className="guide-note">
						There’s no roadmap for a guided goal. Your semester, records and electives still work as usual. To get a day-by-day roadmap
						with mastery checks, add a tracked goal{view.tracked_companions.length ? ` such as ${view.tracked_companions.map((c) => c.name).join(" or ")}` : ""}.
					</p>
				)}

				<div className="split">
					<section className="vstack" aria-label="Skill areas">
						<h2 className="guide-h2">Skill areas</h2>
						{groups.map(([area, skills]) => (
							<div className="card guide-area" key={area}>
								<h3>{area}</h3>
								{skills.map((s) => (
									<SkillRow key={s.skill_id} skill={s} />
								))}
							</div>
						))}
						{view.resources.length > 0 && (
							<div className="card">
								<h3>Official pages</h3>
								<Links items={view.resources} />
							</div>
						)}
					</section>

					<aside className="vstack" aria-label="Dates and courses">
						<div className="card">
							<h2 className="guide-h2">Dates</h2>
							{view.milestones.length === 0 ? (
								<p className="guide-muted">No outside dates for this goal: set your own milestones with your buddy.</p>
							) : (
								<ol className="guide-timeline">
									{view.milestones.map((m) => (
										<MilestoneRow key={m.id} m={m} />
									))}
								</ol>
							)}
							{view.exam_breaks.length > 0 && (
								<div className="guide-breaks">
									<p className="guide-muted">Pause your roadmap around these exams?</p>
									{view.exam_breaks.map((b) => (
										<button key={b.from} type="button" className="btn secondary sm" onClick={() => void pauseFor(b)}>
											Pause for {b.reason}
										</button>
									))}
									{cards.map((p) => (
										<Decision key={p.id} proposal={p} />
									))}
								</div>
							)}
						</div>

						<div className="card">
							<h2 className="guide-h2">Related courses</h2>
							<p className="guide-muted">Matched by hand from course names, so check the syllabus.</p>
							<ul className="guide-courses">
								{view.courses.map((c) => (
									<li key={c.course_id}>
										<div className="row">
											<strong>
												{c.course_id} · {c.name}
											</strong>
											<span className={`guide-tag guide-tag-${COURSE_TONE[c.status]}`}>{c.detail}</span>
										</div>
										<p>{c.why}</p>
									</li>
								))}
							</ul>
							<Link to="/semester" className="guide-link">
								Plan your semester →
							</Link>
						</div>

						{view.outside_help.length > 0 && (
							<div className="card">
								<h2 className="guide-h2">Outside Kibo</h2>
								<ul>
									{view.outside_help.map((x) => (
										<li key={x}>{x}</li>
									))}
								</ul>
							</div>
						)}
					</aside>
				</div>
				<p className="guide-source">
					Sources: {view.source.status}
					{view.source.checked ? ` Checked ${view.source.checked}.` : ""}
				</p>
			</div>
		</div>
	);
}

function SkillRow({ skill }: { skill: GuidanceSkill }) {
	return (
		<details className="guide-skill">
			<summary>
				<span className="guide-skill-name">{skill.name}</span>
				{skill.measured ? (
					<span className={`guide-tag ${skill.mastered ? "guide-tag-good" : skill.shown ? "guide-tag-open" : "guide-tag-muted"}`}>
						{skill.mastered ? `${skill.mastered} of ${skill.topics?.length} topics mastered` : skill.shown ? "Some evidence" : "Measured here · no evidence yet"}
					</span>
				) : (
					<span className="guide-tag guide-tag-muted">Not measured here</span>
				)}
			</summary>
			{skill.note && <p className="guide-muted">{skill.note}</p>}
			{skill.measured && (
				<ul className="guide-topics">
					{skill.topics?.map((t) => (
						<li key={t.topic_id}>
							{t.name} · <span className="guide-muted">{t.state === "unknown" ? "no evidence yet" : t.state}</span>
						</li>
					))}
				</ul>
			)}
			{skill.resources.length > 0 ? <Links items={skill.resources} /> : !skill.note && <p className="guide-muted">No links listed yet.</p>}
		</details>
	);
}

function Links({ items }: { items: GuidanceView["resources"] }) {
	return (
		<ul className="guide-links">
			{items.map((r) => (
				<li key={r.url}>
					<a href={r.url} target="_blank" rel="noreferrer noopener">
						{r.name}
					</a>
					<span className="guide-muted">
						{" "}
						· {r.provider || r.kind}
						{r.note ? ` · ${r.note}` : ""}
					</span>
				</li>
			))}
		</ul>
	);
}

function MilestoneRow({ m }: { m: Milestone }) {
	return (
		<li className={m.past ? "guide-past" : undefined}>
			<strong>{m.name}</strong>
			<span>{whenLabel(m)}</span>
			<span className={`guide-tag ${m.can_assert ? "guide-tag-good" : "guide-tag-muted"}`}>{STATUS_LABEL[m.official_status]}</span>
			{m.note && <p className="guide-muted">{m.note}</p>}
		</li>
	);
}

/** The guided goals to choose from, for a student who has none */
export function GoalPicker() {
	const [items, setItems] = useState<Awaited<ReturnType<typeof guidanceApi.catalogue>>>([]);
	useEffect(() => {
		guidanceApi.catalogue().then(setItems, () => setItems([]));
	}, []);
	return (
		<div className="guide-picker">
			{items.map((g) => (
				<Link key={g.goal_id} to={`/goal?preview=${encodeURIComponent(g.goal_id)}`} className="card">
					<strong>{g.name}</strong>
					<span className="guide-muted">{g.description}</span>
				</Link>
			))}
		</div>
	);
}
