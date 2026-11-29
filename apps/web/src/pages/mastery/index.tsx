import { useEffect, useState } from "react";
import { Link } from "react-router";
import { ChevronDown, ChevronRight } from "lucide-react";
import { BandChip, GapChip, LevelBar, ShareBar, Stat } from "@/components/learn";
import { Chip, ErrorNote, Loading, PageHeader, Panel, type ChipTone } from "@/components/ui";
import { fmtDate, hm, learnApi, type Importance, type MasteryView, type SkillMastery } from "@/lib/learn";
import { linkClass } from "@/lib/styles";

const IMPORTANCE_TONE: Record<Importance, ChipTone> = { MUST: "alert", SHOULD: "upcoming", COULD: "plain" };

const SOURCE_LABEL: Record<string, string> = { grade: "course grade", score: "tested" };

/**
 * What you have shown against what your goal needs. Two things are kept apart on purpose:
 * "completed" (modules finished) and "demonstrated" (the level grades and tests support).
 */
export default function Mastery() {
	const [view, setView] = useState<MasteryView | null>(null);
	const [error, setError] = useState<string | null>(null);

	useEffect(() => {
		learnApi.mastery().then(setView).catch((e: Error) => setError(e.message));
	}, []);

	if (!view) return <>{error ? <ErrorNote>{error}</ErrorNote> : <Loading />}</>;
	const demonstrated = view.skills.reduce((a, s) => a + s.topics_demonstrated, 0);
	const topics = view.skills.reduce((a, s) => a + s.topics.length, 0);
	const finished = view.skills.reduce((a, s) => a + s.modules_finished, 0);
	const modules = view.skills.reduce((a, s) => a + s.modules_total, 0);
	const left = view.skills.reduce((a, s) => a + s.minutes_left, 0);

	return (
		<>
			<PageHeader
				eyebrow={`Goal: ${view.goal.name}`}
				title="Mastery"
				intro="The bar is the level you've shown in each topic; the red tick is the level your goal needs. Finishing a module counts as completed. Only grades and tests count as demonstrated."
			/>
			<Panel>
				<div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
					<Stat label="Goal gap" value={<GapChip band={view.gap_band} />} hint={view.gap === null ? "test a skill to see it" : `weighted gap ${(view.gap * 100).toFixed(0)}%, over tested skills`} />
					<Stat label="Demonstrated" value={`${demonstrated}/${topics}`} hint="topics at the needed level" tone="done" />
					<Stat label="Completed" value={`${finished}/${modules}`} hint="modules finished" />
					<Stat label="Still to do" value={hm(left)} hint="in the current roadmap" />
				</div>
				{view.unknown_skills.length > 0 && (
					<p className="mt-3 border-t-2 border-dashed border-map-ink/30 pt-3 text-[11px] text-map-muted">
						No evidence yet for {view.unknown_skills.length} skill{view.unknown_skills.length > 1 ? "s" : ""}. That's "unknown", not "zero": take a topic's quiz from <Link to="/journey" className={linkClass}>My Journey</Link> to show what you know.
					</p>
				)}
			</Panel>
			<div className="flex flex-col gap-3">
				{view.skills.map((s) => (
					<SkillRow key={s.skill_id} skill={s} />
				))}
			</div>
		</>
	);
}

function SkillRow({ skill }: { skill: SkillMastery }) {
	const [open, setOpen] = useState(false);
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
						{skill.topics_demonstrated}/{skill.topics.length} topics shown · {skill.modules_finished}/{skill.modules_total} modules done
					</span>
				</span>
				<span className="col-start-2 sm:col-start-auto">
					<GapChip band={skill.gap_band} />
				</span>
			</button>
			{open && (
				<div className="border-t-2 border-dashed border-map-ink/40 px-4 py-3">
					<table className="w-full text-[11px]">
						<thead>
							<tr className="text-left text-[10px] uppercase tracking-wider text-map-muted">
								<th className="py-1 font-bold">Topic</th>
								<th className="w-40 py-1 font-bold">Level</th>
								<th className="py-1 font-bold">Estimate</th>
								<th className="py-1 font-bold max-md:hidden">Evidence</th>
								<th className="py-1" />
							</tr>
						</thead>
						<tbody className="divide-y divide-dashed divide-map-ink/20">
							{skill.topics.map((t) => (
								<tr key={t.topic_id} className="align-top">
									<td className="py-2 pr-2">
										<p className="font-bold">{t.name}</p>
										<p className="text-map-muted">
											{t.modules_finished}/{t.modules_total} modules done{t.modules_left_minutes ? ` · ${hm(t.modules_left_minutes)} planned` : ""}
										</p>
									</td>
									<td className="py-2 pr-3">
										<LevelBar shown={t.shown_level} required={t.required_level} faint={!t.evidence.length} />
										<p className="mt-1 text-map-muted">
											{t.shown_level} of {t.required_level} {t.demonstrated && <Chip tone="done">shown</Chip>} {t.weak && <Chip tone="alert">weak</Chip>}
										</p>
									</td>
									<td className="py-2 pr-2">
										<BandChip band={t.band} />
										{t.items > 0 && (
											<p className="mt-1 text-map-muted">
												{t.correct}/{t.items} right · p={t.p?.toFixed(2)}
											</p>
										)}
									</td>
									<td className="py-2 pr-2 max-md:hidden">
										{t.evidence.length ? (
											<ul className="flex flex-col gap-0.5">
												{t.evidence.map((e, i) => (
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
										<Link to={`/practice/quiz/${encodeURIComponent(t.topic_id)}?count=5`} className={linkClass}>
											practise
										</Link>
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
