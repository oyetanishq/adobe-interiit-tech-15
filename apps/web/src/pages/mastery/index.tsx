import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router";
import { ChevronDown, ChevronRight } from "lucide-react";
import { GapChip, LevelBar, ShareBar, Stat } from "@/components/learn";
import { Chip, ErrorNote, Loading, PageHeader, Panel, type ChipTone } from "@/components/ui";
import { fmtDate, hm, learnApi, type Importance, type MasteryView, type Rule, type SetList, type SkillMastery, type TopicState } from "@/lib/learn";
import { linkClass } from "@/lib/styles";
import { toast } from "@/lib/toast";

const IMPORTANCE_TONE: Record<Importance, ChipTone> = { MUST: "alert", SHOULD: "upcoming", COULD: "plain" };
const STATE_TONE: Record<TopicState, ChipTone> = { unknown: "faint", provisional: "upcoming", learning: "here", mastered: "done", stuck: "alert", refresh: "upcoming" };
const SKILL_STATUS: Record<SkillMastery["status"], [string, ChipTone]> = {
	unknown: ["no evidence yet", "faint"],
	in_progress: ["in progress", "here"],
	mastered: ["skill mastered", "done"],
	refresh: ["needs refresh", "upcoming"],
};
const SOURCE_LABEL: Record<string, string> = { grade: "course grade", check: "skill check", answers: "answers" };

/**
 * My Growth: mastery at three levels (docs/personalisation). A topic has one of six states, each with the
 * reason behind it. A skill is mastered when four rules pass. The goal is reached when its own list of checks
 * passes. "Completed" (modules finished) is kept apart from "demonstrated" (what the answers support), and
 * missing evidence is shown as missing, never as a fail.
 */
export default function Mastery() {
	const [view, setView] = useState<MasteryView | null>(null);
	const [sets, setSets] = useState<SetList | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [busy, setBusy] = useState(false);
	const navigate = useNavigate();

	useEffect(() => {
		learnApi.mastery().then(setView).catch((e: Error) => setError(e.message));
		learnApi.sets().then(setSets).catch(() => undefined);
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

	if (!view) return <>{error ? <ErrorNote>{error}</ErrorNote> : <Loading />}</>;
	const topics = view.skills.reduce((a, s) => a + s.topics.length, 0);
	const mastered = view.skills.reduce((a, s) => a + s.topics_mastered, 0);
	const provisional = view.skills.reduce((a, s) => a + s.topics_provisional, 0);
	const finished = view.skills.reduce((a, s) => a + s.modules_finished, 0);
	const modules = view.skills.reduce((a, s) => a + s.modules_total, 0);
	const left = view.skills.reduce((a, s) => a + s.minutes_left, 0);
	const c = view.counts;

	return (
		<>
			<PageHeader
				eyebrow={`Goal: ${view.goal.name}`}
				title="Mastery"
				intro="Three levels: each topic, each skill, and the goal. Only a first attempt at a question counts. A topic is mastered when the estimate reaches the bar with the last three answers correct, and it is re-checked 7, 14 and 28 days later. Finishing a module counts as completed, never as mastered."
			/>
			<Panel>
				<div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
					<Stat label="Goal gap" value={<GapChip band={view.gap_band} />} hint={view.gap === null ? "test a skill to see it" : `weighted gap ${(view.gap * 100).toFixed(0)}%, over tested skills`} />
					<Stat label="Mastered" value={`${mastered}/${topics}`} hint={provisional ? `topics · ${provisional} more provisional` : "topics"} tone="done" />
					<Stat label="Completed" value={`${finished}/${modules}`} hint="modules finished" />
					<Stat label="Still to do" value={hm(left)} hint="in the current roadmap" />
				</div>
				<p className="mt-3 border-t-2 border-dashed border-map-ink/30 pt-3 text-[11px] text-map-muted">
					{c.counted} counted {c.counted === 1 ? "answer" : "answers"}
					{c.practice > 0 && `, ${c.practice} saved as practice only (a repeat, a rushed answer or a worked example)`}.
					{c.rechecks_due > 0 && ` ${c.rechecks_due} re-check${c.rechecks_due > 1 ? "s" : ""} due: they are in this week’s check on Home.`}
					{" "}
					<Link to="/skill-check" className={linkClass}>
						Open the skill check
					</Link>
					.
					{c.stuck > 0 && ` ${c.stuck} topic${c.stuck > 1 ? "s are" : " is"} stuck: open a worked example from Home, or ask your buddy for another way in.`}
					{view.unknown_skills.length > 0 && (
						<>
							{" "}
							No evidence yet for {view.unknown_skills.length} skill{view.unknown_skills.length > 1 ? "s" : ""}. That’s “unknown”, not “zero”: take a topic’s quiz from <Link to="/journey" className={linkClass}>My Journey</Link>, or the <Link to="/skill-check" className={linkClass}>skill check</Link>.
						</>
					)}
				</p>
			</Panel>

			<Panel title="Ready for the goal" aside={<Chip tone={view.ready.ready ? "done" : "here"}>{view.ready.ready ? "ready" : `${view.ready.passed} of ${view.ready.total} checks`}</Chip>}>
				<ul className="flex flex-col divide-y divide-dashed divide-map-ink/20 text-[11px]">
					{view.ready.checks.map((r) => (
						<li key={r.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2">
							<RuleMark rule={r} />
							<span className="min-w-0 flex-1">
								<span className="font-bold">{r.label}</span> <span className="text-map-muted">{r.detail}</span>
							</span>
							{r.kind && r.available && !sets?.running && (
								<button type="button" disabled={busy} onClick={() => void start(r.kind!)} className={`${linkClass} cursor-pointer`}>
									start ({r.minutes} min)
								</button>
							)}
						</li>
					))}
				</ul>
				{sets?.running && (
					<p className="mt-2 text-[11px]">
						A timed set is running: <Link to={`/practice/set/${sets.running.id}`} className={linkClass}>{sets.running.title}, continue</Link>.
					</p>
				)}
				{sets && sets.finished.length > 0 && (
					<p className="mt-2 text-[11px] text-map-muted">
						Sets taken:{" "}
						{sets.finished.slice(0, 6).map((s, i) => (
							<span key={s.id}>
								{i > 0 && " · "}
								<Link to={`/practice/set/${s.id}`} className={linkClass}>
									{s.title} {s.result.passed ? "passed" : "not yet"}
								</Link>
							</span>
						))}
					</p>
				)}
				<p className="mt-2 text-[10px] text-map-muted">A grade is never goal evidence. A check with no evidence yet reads “evidence missing”, not “failed”.</p>
			</Panel>

			<div className="flex flex-col gap-3">
				{view.skills.map((s) => (
					<SkillRow key={s.skill_id} skill={s} canStart={!busy && !sets?.running} onQuiz={() => void start("skill_quiz", s.skill_id)} />
				))}
			</div>
		</>
	);
}

/** Passed, not yet, or evidence missing (which is not a fail). */
function RuleMark({ rule }: { rule: Rule }) {
	return <Chip tone={rule.pass ? "done" : rule.pass === null ? "faint" : "alert"}>{rule.pass ? "passed" : rule.pass === null ? "evidence missing" : "not yet"}</Chip>;
}

function SkillRow({ skill, canStart, onQuiz }: { skill: SkillMastery; canStart: boolean; onQuiz: () => void }) {
	const [open, setOpen] = useState(false);
	const [label, tone] = SKILL_STATUS[skill.status];
	const transfer = skill.rules.find((r) => r.id === "transfer");
	return (
		<section className="border-[3px] border-map-ink bg-map-paper shadow-[3px_3px_0_var(--color-map-ink)]">
			<button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className="grid w-full cursor-pointer grid-cols-[1rem_minmax(0,1fr)] items-center gap-3 px-4 py-3 text-left sm:grid-cols-[1rem_minmax(0,1.4fr)_minmax(0,1fr)_auto]">
				{open ? <ChevronDown size={16} /> : <ChevronRight size={16} />}
				<span className="flex min-w-0 flex-wrap items-center gap-2">
					<span className="font-bold">{skill.name}</span>
					<Chip tone={IMPORTANCE_TONE[skill.importance]}>{skill.importance}</Chip>
				</span>
				<span className="col-start-2 flex flex-col gap-1 sm:col-start-auto">
					<ShareBar value={skill.shown} tone={skill.gap_band === "SMALL" ? "done" : "here"} />
					<span className="text-[10px] text-map-muted">
						{skill.topics_mastered}/{skill.topics.length} topics mastered{skill.topics_provisional ? ` · ${skill.topics_provisional} provisional` : ""} · {skill.modules_finished}/{skill.modules_total} modules done
					</span>
				</span>
				<span className="col-start-2 flex flex-wrap gap-1 sm:col-start-auto">
					<Chip tone={tone}>{label}</Chip>
					<GapChip band={skill.gap_band} />
				</span>
			</button>
			{open && (
				<div className="border-t-2 border-dashed border-map-ink/40 px-4 py-3">
					<p className="text-[10px] font-bold uppercase tracking-wider text-map-muted">The skill is mastered when all four pass</p>
					<ul className="mb-3 grid gap-x-6 gap-y-1 text-[11px] sm:grid-cols-2">
						{skill.rules.map((r) => (
							<li key={r.id} className="flex flex-wrap items-center gap-2 py-1">
								<RuleMark rule={r} />
								<span className="min-w-0 flex-1">
									<span className="font-bold">{r.label}</span> <span className="text-map-muted">{r.detail}</span>
								</span>
							</li>
						))}
					</ul>
					{skill.can_take_quiz && !transfer?.pass && (
						<p className="mb-3 text-[11px]">
							<button type="button" disabled={!canStart} onClick={onQuiz} className={`${linkClass} cursor-pointer disabled:opacity-50`}>
								Take the timed quiz for this skill (10 questions, 12 minutes)
							</button>
						</p>
					)}
					<table className="w-full text-[11px]">
						<thead>
							<tr className="text-left text-[10px] uppercase tracking-wider text-map-muted">
								<th className="py-1 font-bold">Topic</th>
								<th className="py-1 font-bold">State, and why</th>
								<th className="w-32 py-1 font-bold max-md:hidden">Level</th>
								<th className="py-1 font-bold max-md:hidden">Evidence</th>
								<th className="py-1" />
							</tr>
						</thead>
						<tbody className="divide-y divide-dashed divide-map-ink/20">
							{skill.topics.map((t) => (
								<tr key={t.topic_id} className="align-top">
									<td className="py-2 pr-2">
										<p className="font-bold">
											{t.name} {t.gateway && <Chip tone="plain">gateway</Chip>}
										</p>
										<p className="text-map-muted">
											{t.modules_finished}/{t.modules_total} modules done{t.modules_left_minutes ? ` · ${hm(t.modules_left_minutes)} planned` : ""}
										</p>
									</td>
									<td className="py-2 pr-3">
										<Chip tone={STATE_TONE[t.state]}>{t.state_label.toLowerCase()}</Chip> {t.weak && <Chip tone="alert">review first</Chip>} {t.weak_grade && <Chip tone="alert">weak grade</Chip>}
										<p className="mt-1 text-map-muted">{t.reason}.</p>
										{t.next_check && t.state === "mastered" && <p className="text-map-muted">Next re-check: {fmtDate(t.next_check)}.</p>}
									</td>
									<td className="py-2 pr-3 max-md:hidden">
										<LevelBar shown={t.shown_level} required={t.required_level} faint={!t.items} />
										<p className="mt-1 text-map-muted">
											{t.shown_level} of {t.required_level}
											{t.hands_on.tasks > 0 && ` · hands-on ${t.hands_on.passed ? "passed" : "not yet"}`}
										</p>
									</td>
									<td className="py-2 pr-2 max-md:hidden">
										{t.items > 0 && (
											<p>
												{t.correct}/{t.items} counted right · estimate {Math.min(t.p ?? 0, 0.99).toFixed(2)}
												{t.practice > 0 && <span className="text-map-muted"> · {t.practice} practice only</span>}
											</p>
										)}
										{t.evidence.length ? (
											<ul className="flex flex-col gap-0.5">
												{t.evidence
													.filter((e) => e.source !== "answers")
													.map((e, i) => (
														<li key={i}>
															<span className="font-bold">{SOURCE_LABEL[e.source] ?? e.source}</span> <span className="text-map-muted">{e.detail}{e.at ? ` · ${fmtDate(e.at)}` : ""}</span>
														</li>
													))}
											</ul>
										) : (
											<span className="text-map-muted">none yet</span>
										)}
									</td>
									<td className="py-2 text-right">
										<Link to={`/practice/quiz/${encodeURIComponent(t.topic_id)}`} className={linkClass}>
											{t.state === "refresh" ? "re-check" : "practise"}
										</Link>
										{t.task_count > 0 && (
											<>
												<br />
												<Link to={`/practice/tasks/${encodeURIComponent(t.topic_id)}`} className={linkClass}>
													hands-on ({t.task_count})
												</Link>
											</>
										)}
									</td>
								</tr>
							))}
						</tbody>
					</table>
				</div>
			)}
		</section>
	);
}
