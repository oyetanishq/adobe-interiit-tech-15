/**
 * Mastery's Overview tab: the old My Growth page in the FORK look, with the same content. Mastery at three levels
 * (docs/personalisation): a topic has one of six states, each with the reason behind it; a skill is mastered when
 * four rules pass; the goal is reached when its own list of checks passes. "Completed" (modules finished) is kept
 * apart from "demonstrated" (what the answers support), and missing evidence is shown as missing, never as a fail.
 */
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import { ChevronDown } from "lucide-react";
import { fmtDate, hm, type GapBand, type Importance, type MasteryView, type Rule, type SetList, type SkillMastery, type TopicState } from "@/lib/learn";

type Tone = "done" | "here" | "soon" | "alert" | "faint" | "plain";
const IMPORTANCE_TONE: Record<Importance, Tone> = { MUST: "alert", SHOULD: "soon", COULD: "plain" };
const STATE_TONE: Record<TopicState, Tone> = { unknown: "faint", provisional: "soon", learning: "here", mastered: "done", stuck: "alert", refresh: "soon" };
const SKILL_STATUS: Record<SkillMastery["status"], [string, Tone]> = {
	unknown: ["No evidence yet", "faint"],
	in_progress: ["In progress", "here"],
	mastered: ["Skill mastered", "done"],
	refresh: ["Needs refresh", "soon"],
};
const GAP_TONE: Record<GapBand, Tone> = { SMALL: "done", MODERATE: "soon", LARGE: "alert", UNKNOWN: "faint" };
const SOURCE_LABEL: Record<string, string> = { grade: "Course grade", check: "Skill check", answers: "Answers" };

function Pill({ tone, children }: { tone: Tone; children: React.ReactNode }) {
	return <span className={`mst-pill is-${tone}`}>{children}</span>;
}

const gapText = (band: GapBand) => (band === "UNKNOWN" ? "No evidence yet" : `Gap ${band.toLowerCase()}`);

/** Passed, not yet, or evidence missing (which is not a fail) */
function RuleMark({ rule }: { rule: Rule }) {
	return <Pill tone={rule.pass ? "done" : rule.pass === null ? "faint" : "alert"}>{rule.pass ? "Passed" : rule.pass === null ? "Evidence missing" : "Not yet"}</Pill>;
}

/** A share from 0 to 1 as a slim bar; null (no evidence) leaves it empty */
function Meter({ value, tone = "here" }: { value: number | null; tone?: "done" | "here" }) {
	return (
		<span className={`mst-meter is-${tone}`} aria-hidden>
			<i style={{ width: `${Math.round((value ?? 0) * 100)}%` }} />
		</span>
	);
}

/** Level shown against the level the goal needs: a filled bar with a tick at the target */
function LevelMeter({ shown, required, faint }: { shown: number; required: number; faint?: boolean }) {
	const at = (v: number) => `${Math.min(100, (v / 5) * 100)}%`;
	return (
		<span className={`mst-level${faint ? " is-faint" : shown >= required ? " is-met" : ""}`} title={`Level ${shown} of the ${required} the goal needs`} aria-hidden>
			<i style={{ width: at(shown) }} />
			<b style={{ left: at(required) }} />
		</span>
	);
}

export default function Overview({ view, sets, busy, start }: { view: MasteryView; sets: SetList | null; busy: boolean; start: (kind: string, skill?: string) => void }) {
	const [openSkill, setOpenSkill] = useState<string | null>(null);
	const topics = view.skills.reduce((a, s) => a + s.topics.length, 0);
	const mastered = view.skills.reduce((a, s) => a + s.topics_mastered, 0);
	const provisional = view.skills.reduce((a, s) => a + s.topics_provisional, 0);
	const finished = view.skills.reduce((a, s) => a + s.modules_finished, 0);
	const modules = view.skills.reduce((a, s) => a + s.modules_total, 0);
	const left = view.skills.reduce((a, s) => a + s.minutes_left, 0);
	const c = view.counts;

	return (
		<div className="mst-stack">
			<section className="mst-stats" aria-label="Where you stand">
				<div className="mst-stat">
					<span>Goal gap</span>
					<strong>
						<Pill tone={GAP_TONE[view.gap_band]}>{gapText(view.gap_band)}</Pill>
					</strong>
					<small>{view.gap === null ? "Test a skill to see it" : `Weighted gap ${(view.gap * 100).toFixed(0)}%, over tested skills`}</small>
				</div>
				<div className="mst-stat">
					<span>Mastered</span>
					<strong>
						{mastered}
						<em>/{topics}</em>
					</strong>
					<small>{provisional ? `Topics · ${provisional} more provisional` : "Topics"}</small>
				</div>
				<div className="mst-stat">
					<span>Completed</span>
					<strong>
						{finished}
						<em>/{modules}</em>
					</strong>
					<small>Modules finished</small>
				</div>
				<div className="mst-stat">
					<span>Still to do</span>
					<strong>{hm(left)}</strong>
					<small>In the current roadmap</small>
				</div>
			</section>

			<p className="mst-note mst-note-card">
				{c.counted} counted {c.counted === 1 ? "answer" : "answers"}
				{c.practice > 0 && `, ${c.practice} saved as practice only (a repeat, a rushed answer or a worked example)`}.
				{c.rechecks_due > 0 && ` ${c.rechecks_due} re-check${c.rechecks_due > 1 ? "s" : ""} due: they are in this week’s check on the Dashboard.`}{" "}
				<Link to="/skill-check">Open the skill check</Link>.
				{c.stuck > 0 && ` ${c.stuck} topic${c.stuck > 1 ? "s are" : " is"} stuck: open a worked example from the Dashboard, or find classmates who know it in Study Circles.`}
				{c.misconceptions > 0 && ` ${c.misconceptions} topic${c.misconceptions > 1 ? "s have" : " has"} a misconception: an answer you were certain of was wrong.`}
				{view.confidence.certain > 0 && ` When you said “certain”, you were right ${view.confidence.right} of ${view.confidence.certain} times.`}
				{view.unknown_skills.length > 0 && (
					<>
						{" "}
						No evidence yet for {view.unknown_skills.length} skill{view.unknown_skills.length > 1 ? "s" : ""}. That’s “unknown”, not “zero”: take a topic’s quiz from{" "}
						<Link to="/journey">My Journey</Link>, or the <Link to="/skill-check">skill check</Link>.
					</>
				)}
			</p>

			<section className="mst-card" aria-labelledby="mst-ready-title">
				<header className="mst-card-heading">
					<div>
						<h2 id="mst-ready-title">Ready for the goal</h2>
						<p>The goal is reached when every check below passes.</p>
					</div>
					<Pill tone={view.ready.ready ? "done" : "here"}>{view.ready.ready ? "Ready" : `${view.ready.passed} of ${view.ready.total} checks`}</Pill>
				</header>
				<ul className="mst-checks">
					{view.ready.checks.map((rule) => (
						<li key={rule.id}>
							<RuleMark rule={rule} />
							<span>
								<strong>{rule.label}</strong> <small>{rule.detail}</small>
							</span>
							{rule.kind && rule.available && !sets?.running && (
								<button type="button" className="mst-link" disabled={busy} onClick={() => start(rule.kind!)}>
									Start ({rule.minutes} min)
								</button>
							)}
						</li>
					))}
				</ul>
				{sets?.running && (
					<p className="mst-note">
						A timed set is running: <Link to={`/practice/set/${sets.running.id}`}>{sets.running.title}, continue</Link>.
					</p>
				)}
				{sets && sets.finished.length > 0 && (
					<p className="mst-note">
						Sets taken:{" "}
						{sets.finished.slice(0, 6).map((set, i) => (
							<span key={set.id}>
								{i > 0 && " · "}
								<Link to={`/practice/set/${set.id}`}>
									{set.title} {set.result.passed ? "passed" : "not yet"}
								</Link>
							</span>
						))}
					</p>
				)}
				<p className="mst-note">A grade is never goal evidence. A check with no evidence yet reads “evidence missing”, not “failed”.</p>
			</section>

			<section className="mst-skills" aria-labelledby="mst-skills-title">
				<header className="mst-section-heading">
					<h2 id="mst-skills-title">Skills for your goal</h2>
					<p>A skill is mastered when all four of its rules pass. Open one to see its topics.</p>
				</header>
				{view.skills.map((skill) => (
					<SkillCard
						key={skill.skill_id}
						skill={skill}
						open={openSkill === skill.skill_id}
						onToggle={() => setOpenSkill(openSkill === skill.skill_id ? null : skill.skill_id)}
						canStart={!busy && !sets?.running}
						onQuiz={() => start("skill_quiz", skill.skill_id)}
					/>
				))}
			</section>
			{view.other_goal_topics && view.other_goal_topics.length > 0 && (
				<ExtraTopics id="mst-other-title" title="Topics for your other goals" note="Only your other goals need these. A topic every goal shares is listed once, above, and counts for all of them." topics={view.other_goal_topics} />
			)}
			{view.outside_goal_topics && view.outside_goal_topics.length > 0 && (
				<ExtraTopics id="mst-outside-title" title="Also known, outside your goal" note="You have answers on these, but your current goal doesn't need them (for example after a goal switch or a removed track). Your progress is kept and counts again if you add them back." topics={view.outside_goal_topics} />
			)}
		</div>
	);
}

/** One skill; only one is open at a time (the list holds which). */
function SkillCard({ skill, open, onToggle, canStart, onQuiz }: { skill: SkillMastery; open: boolean; onToggle: () => void; canStart: boolean; onQuiz: () => void }) {
	const card = useRef<HTMLElement>(null);
	// opening one closes the one above it, which moves this card up: keep its head in view
	useEffect(() => {
		if (open) card.current?.scrollIntoView({ block: "nearest", behavior: "smooth" });
	}, [open]);
	const [label, tone] = SKILL_STATUS[skill.status];
	const transfer = skill.rules.find((rule) => rule.id === "transfer");
	return (
		<article ref={card} className={`mst-skill${open ? " is-open" : ""}`}>
			<button type="button" className="mst-skill-head" aria-expanded={open} onClick={onToggle}>
				<span className="mst-skill-name">
					<strong>{skill.name}</strong>
					<Pill tone={IMPORTANCE_TONE[skill.importance]}>{skill.importance}</Pill>
				</span>
				<span className="mst-skill-progress">
					<Meter value={skill.shown} tone={skill.gap_band === "SMALL" ? "done" : "here"} />
					<small>
						{skill.topics_mastered}/{skill.topics.length} topics mastered{skill.topics_provisional ? ` · ${skill.topics_provisional} provisional` : ""} · {skill.modules_finished}/
						{skill.modules_total} modules done
					</small>
				</span>
				<span className="mst-skill-status">
					<Pill tone={tone}>{label}</Pill>
					<Pill tone={GAP_TONE[skill.gap_band]}>{gapText(skill.gap_band)}</Pill>
				</span>
				<ChevronDown size={17} className="mst-chevron" aria-hidden />
			</button>
			{open && (
				<div className="mst-skill-body">
					<h3>The skill is mastered when all four pass</h3>
					<ul className="mst-rules">
						{skill.rules.map((rule) => (
							<li key={rule.id}>
								<RuleMark rule={rule} />
								<span>
									<strong>{rule.label}</strong> <small>{rule.detail}</small>
								</span>
							</li>
						))}
					</ul>
					{skill.can_take_quiz && !transfer?.pass && (
						<button type="button" className="mst-button" disabled={!canStart} onClick={onQuiz}>
							Take the timed quiz for this skill (10 questions, 12 minutes)
						</button>
					)}
					<h3>Topics</h3>
					<ul className="mst-topics">
						{skill.topics.map((topic) => (
							<li key={topic.topic_id}>
								<div className="mst-topic-name">
									<strong>
										{topic.name} {topic.gateway && <Pill tone="plain">Gateway</Pill>}
									</strong>
									<small>
										{topic.modules_finished}/{topic.modules_total} modules done{topic.modules_left_minutes ? ` · ${hm(topic.modules_left_minutes)} planned` : ""}
									</small>
								</div>
								<div className="mst-topic-state">
									<span className="mst-pills">
										<Pill tone={STATE_TONE[topic.state]}>{topic.state_label}</Pill>
										{topic.weak && <Pill tone="alert">Review first</Pill>}
										{topic.weak_grade && <Pill tone="alert">Weak grade</Pill>}
										{topic.misconception && <Pill tone="alert">Misconception</Pill>}
										{topic.unverified && <Pill tone="here">Hands-on to confirm</Pill>}
									</span>
									<small>{topic.reason}.</small>
									{topic.next_check && topic.state === "mastered" && <small>Next re-check: {fmtDate(topic.next_check)}.</small>}
								</div>
								<div className="mst-topic-level">
									<LevelMeter shown={topic.shown_level} required={topic.required_level} faint={!topic.items} />
									<small>
										Level {topic.shown_level} of {topic.required_level}
										{topic.hands_on.tasks > 0 && ` · hands-on ${topic.hands_on.passed ? "passed" : "not yet"}`}
									</small>
									{topic.shown_by.length > 0 && <small>Shown by: {topic.shown_by.join(" · ")}</small>}
								</div>
								<div className="mst-topic-evidence">
									{topic.items > 0 && (
										<small>
											{topic.correct}/{topic.items} counted right · estimate {Math.min(topic.p ?? 0, 0.99).toFixed(2)}
											{topic.practice > 0 && ` · ${topic.practice} practice only`}
										</small>
									)}
									{topic.misconception && <small>You were certain of a wrong answer here: your next check starts with an explain question on it.</small>}
									{topic.certain.answers > 0 && (
										<small>
											“Certain” right {topic.certain.right} of {topic.certain.answers}
										</small>
									)}
									{topic.evidence.filter((e) => e.source !== "answers").length ? (
										topic.evidence
											.filter((e) => e.source !== "answers")
											.map((e, i) => (
												<small key={i}>
													<b>{SOURCE_LABEL[e.source] ?? e.source}</b> {e.detail}
													{e.at ? ` · ${fmtDate(e.at)}` : ""}
												</small>
											))
									) : !topic.items ? (
										<small>No evidence yet</small>
									) : null}
								</div>
								<div className="mst-topic-actions">
									{topic.quiz_count > 0 && <Link to={`/practice/quiz/${encodeURIComponent(topic.topic_id)}${topic.state === "refresh" ? "?purpose=recheck" : ""}`}>{topic.state === "refresh" ? "Re-check" : "Check"}</Link>}
									{topic.task_count > 0 && <Link to={`/practice/tasks/${encodeURIComponent(topic.topic_id)}`}>Hands-on ({topic.task_count})</Link>}
								</div>
							</li>
						))}
					</ul>
				</div>
			)}
		</article>
	);
}

function ExtraTopics({ id, title, note, topics }: { id: string; title: string; note: string; topics: NonNullable<MasteryView["other_goal_topics"]> }) {
	return (
		<section className="mst-skills" aria-labelledby={id}>
			<header className="mst-section-heading">
				<h2 id={id}>{title}</h2>
				<p>{note}</p>
			</header>
			<ul className="mst-topics">
				{topics.map((topic) => (
					<li key={topic.topic_id}>
						<div className="mst-topic-name">
							<strong>{topic.name}</strong>
							<small>{topic.skill_name}</small>
						</div>
						<div className="mst-topic-state">
							<span className="mst-pills">
								<Pill tone={STATE_TONE[topic.state]}>{topic.state_label}</Pill>
							</span>
							<small>{topic.reason}.</small>
						</div>
						<div className="mst-topic-level">
							<LevelMeter shown={topic.shown_level} required={topic.required_level} faint={!topic.items} />
							<small>
								Level {topic.shown_level} of {topic.required_level}
							</small>
						</div>
						<div className="mst-topic-actions">
							{topic.quiz_count > 0 && <Link to={`/practice/quiz/${encodeURIComponent(topic.topic_id)}`}>Check</Link>}
							{topic.task_count > 0 && <Link to={`/practice/tasks/${encodeURIComponent(topic.topic_id)}`}>Hands-on ({topic.task_count})</Link>}
						</div>
					</li>
				))}
			</ul>
		</section>
	);
}
