import { useContext, useEffect, useRef, useState, type CSSProperties, type PointerEvent as ReactPointerEvent } from "react";
import { Actions, CalmButton, CalmObject, Choice, DialogueLine, Heading, Mascot, Note } from "@/components/calm";
import { levels } from "@/lib/calm-catalog";
import { sliderPose } from "@/lib/calm";
import { goalOf, hm, learnApi, type DiagSummary, type DiagView, type Graded, type OverallLevel } from "@/lib/learn";
import { Markdown } from "@/components/markdown";
import { OptionText } from "@/components/option-text";
import { Frame } from "./parts";
import { StandaloneExit } from "./standalone";
import type { ScreenProps } from "./types";

// ── diagnostic-intro: overall level ──────────────────────────────────────────

const LEVELS: [OverallLevel, string, string, string][] = [
	["beginner", "Beginner", "I’m starting with the basics.", "sprout"],
	["intermediate", "Intermediate", "I’ve used these skills on my own.", "blocks"],
	["advanced", "Advanced", "I can tackle unfamiliar problems.", "map"],
];

export function DiagnosticIntro({ state, go, back }: ScreenProps) {
	const [level, setLevel] = useState<OverallLevel | null>(state.settings.overall_level);
	const goal = goalOf(state.goals, state.settings.goal_variant_id);
	return (
		<Frame
			screen="diagnostic-intro"
			back={back}
			actions={
				<Actions>
					<CalmButton disabled={!level} onClick={() => level && void go("skills-setup", { overall_level: level })}>
						Next
					</CalmButton>
				</Actions>
			}
		>
			<Heading id="diagnostic-intro" title="Where would you place yourself?" intro={goal?.name ?? "Think about the learning or projects you’ve tried so far."} />
			<div className="cw-choice-list" role="group" aria-label="Overall level">
				{LEVELS.map(([id, label, description, icon]) => (
					<Choice key={id} icon={icon} label={label} description={description} pressed={level === id} onClick={() => setLevel(id)} />
				))}
			</div>
		</Frame>
	);
}

// ── skills-setup: confidence per skill ───────────────────────────────────────

/** How many skills fit on one page, by window size (template `confidencePageSize`). */
function pageSize(): number {
	return innerWidth <= 740 || innerHeight < 680 ? 1 : innerHeight < 870 ? 2 : 3;
}

/** A rating on the template's 1..5 scale, from our stored 0..4 (−1 not sure, missing not rated yet). */
function toRating(v: number | undefined): number | null | undefined {
	return v === undefined ? undefined : v < 0 ? null : v + 1;
}

/** One skill's scale (template `.cw-slider`): drag or click the buddy along five stops, or "Not sure". */
function ConfidenceSlider({ id, name, value, onRate }: { id: string; name: string; value: number | null | undefined; onRate: (v: number | null) => void }) {
	const rated = typeof value === "number" && value >= 1 && value <= 5;
	const label = value === null ? "Not sure" : rated ? levels[value - 1] : "Unrated";
	const thumb = useRef<HTMLSpanElement>(null);
	const first = useRef(true);

	// The buddy hops a little when it lands on a new stop
	useEffect(() => {
		if (first.current) {
			first.current = false;
			return;
		}
		const img = thumb.current?.querySelector("img");
		if (!img || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
		img.getAnimations().forEach((a) => a.cancel());
		img.animate([{ transform: "translateY(0)" }, { transform: "translateY(-3px)" }, { transform: "translateY(0)" }], { duration: 200, easing: "ease-out" });
	}, [value]);

	// Before the first rating the buddy waits at the start; a click anywhere on the rail places it
	const down = (e: ReactPointerEvent<HTMLInputElement>) => {
		if (e.button !== 0 || rated) return;
		const box = e.currentTarget.getBoundingClientRect();
		const zoom = box.width / (e.currentTarget.offsetWidth || box.width); // the page is scaled up on wide screens
		const position = (e.clientX - box.left - 26 * zoom) / Math.max(1, box.width - 52 * zoom);
		onRate(1 + Math.round(Math.max(0, Math.min(1, position)) * 4));
	};

	return (
		<section className="cw-slider" data-skill={id} data-rated={String(rated)} style={{ "--cw-stop": `${rated ? (value - 1) * 25 : 0}%` } as CSSProperties} aria-labelledby={`cw-label-${id}`}>
			<div className="cw-slider-heading">
				<label id={`cw-label-${id}`} htmlFor={`cw-skill-${id}`}>
					{name}
				</label>
				<button type="button" className="cw-confidence-unsure" aria-pressed={value === null} onClick={() => onRate(null)}>
					Not sure
				</button>
			</div>
			<div className="cw-range">
				<span className="cw-range-rail" aria-hidden="true">
					<span className="cw-range-fill" />
					{levels.map((_, i) => (
						<i key={i} className="cw-range-stop" data-stop={i + 1} data-reached={String(rated && value >= i + 1)} style={{ left: `${i * 25}%` }} />
					))}
					<span className="cw-thumb" ref={thumb}>
						<Mascot pose={sliderPose(value ?? 0)} />
					</span>
				</span>
				<input
					type="range"
					id={`cw-skill-${id}`}
					min={1}
					max={5}
					step={1}
					value={rated ? value : 1}
					onChange={(e) => onRate(Number(e.target.value))}
					onPointerDown={down}
					aria-valuetext={rated ? label : `${label}. Choose a confidence level.`}
					aria-describedby="cw-confidence-note"
				/>
			</div>
			<div className="cw-scale-labels" role="group" aria-label={`${name} confidence`}>
				{levels.map((level, i) => (
					<button key={level} type="button" aria-pressed={rated && value === i + 1} onClick={() => onRate(i + 1)}>
						{level}
					</button>
				))}
			</div>
		</section>
	);
}

export function SkillsSetup({ state, go, back, patch }: ScreenProps) {
	const goal = goalOf(state.goals, state.settings.goal_variant_id);
	const skills = goal?.skills ?? [];
	const [size, setSize] = useState(pageSize);
	const [start, setStart] = useState(0);
	const conf = state.settings.skill_confidence;

	useEffect(() => {
		const resize = () => setSize(pageSize());
		window.addEventListener("resize", resize);
		return () => window.removeEventListener("resize", resize);
	}, []);

	const first = Math.floor(Math.min(start, Math.max(0, skills.length - 1)) / size) * size;
	const end = Math.min(first + size, skills.length);
	const finalBatch = end === skills.length;
	const progress = first + 1 === end ? `Skill ${end} of ${skills.length}` : `Skills ${first + 1}–${end} of ${skills.length}`;

	// Saved at once (and kept in the flow's state), so paging and Back never lose a rating
	const rate = (skill: string, v: number | null) => patch({ skill_confidence: { ...conf, [skill]: v === null ? -1 : v - 1 } });
	const next = () => {
		if (finalBatch) void go("check-intro", { skill_confidence: conf });
		else {
			setStart(end);
			window.scrollTo({ top: 0 });
		}
	};

	return (
		<Frame
			screen="skills-setup"
			back={first > 0 ? () => setStart(Math.max(0, first - size)) : back}
			actions={
				<Actions>
					<CalmButton onClick={next}>{finalBatch ? "Continue" : "Next"}</CalmButton>
				</Actions>
			}
		>
			<Heading id="skills-setup" title="Where are we starting from?" intro="Move your buddy along the scale. It’s okay if you’re just getting started — we’ll figure things out together." />
			<div className="cw-assessment-progress" tabIndex={-1} role="progressbar" aria-label="Skill assessment progress" aria-valuemin={0} aria-valuemax={skills.length} aria-valuenow={end} aria-valuetext={progress}>
				<span>{progress}</span>
				<div className="cw-assessment-track" aria-hidden="true">
					<span style={{ width: `${(100 * end) / Math.max(1, skills.length)}%` }} />
				</div>
			</div>
			<div className="cw-sliders" style={{ "--cw-skill-slots": Math.min(size, skills.length) } as CSSProperties}>
				{skills.slice(first, end).map((s) => (
					<ConfidenceSlider key={s.skill_id} id={s.skill_id} name={s.name} value={toRating(conf[s.skill_id])} onRate={(v) => rate(s.skill_id, v)} />
				))}
			</div>
			<p className="cw-confidence-note" id="cw-confidence-note">
				This is confidence, not ability. We’ll check skills separately.
			</p>
		</Frame>
	);
}

// ── check-intro ──────────────────────────────────────────────────────────────

export function CheckIntro({ go, back }: ScreenProps) {
	return (
		<Frame
			screen="check-intro"
			back={back}
			actions={
				<Actions>
					<CalmButton onClick={() => void go("diagnostic")}>Next</CalmButton>
					<CalmButton kind="secondary" arrow={false} onClick={() => void go("results")}>
						Do this later
					</CalmButton>
				</Actions>
			}
		>
			<Heading id="check-intro" title="Try a small skill check." intro="A few short questions on each skill, starting where you said you are. Pass a topic and the check moves deeper; miss one and it moves back." />
			<Note icon="notebook">Try each question at your pace. “I’m not sure yet” is an honest answer, and it counts. A pass skips a topic’s first module; the rest stay to confirm it.</Note>
		</Frame>
	);
}

// ── diagnostic: the adaptive check ───────────────────────────────────────────

/** A bank question's statement, split as the template shows it: the first paragraph as the title the buddy says,
 * the rest (lists, tables, code) below it as the bank's own markdown. */
function splitStatement(md: string): { prompt: string; more: string } {
	const [prompt, ...rest] = md.trim().split(/\n\s*\n/);
	const plain = (s: string) => s.replace(/\*\*|__|`/g, "").replace(/^#+\s*/gm, "").trim();
	return { prompt: plain(prompt ?? ""), more: rest.join("\n\n").trim() };
}

const AUTO_NEXT_RIGHT = 4; // seconds
const AUTO_NEXT_READ = 9;

export function Diagnostic({ go, back, setError }: ScreenProps) {
	const [view, setView] = useState<DiagView | null>(null);
	const [picked, setPicked] = useState<string | null>(null);
	const [graded, setGraded] = useState<(Graded & { answer: string }) | null>(null);
	const [nextView, setNextView] = useState<DiagView | null>(null);
	const [busy, setBusy] = useState(false);
	const shownAt = useRef(0);
	// After an answer is checked, the next question comes by itself: a short wait after a right answer, a longer
	// one to read the explanation after a wrong or unsure one. "Stay here" stops it.
	const [left, setLeft] = useState<number | null>(null);

	useEffect(() => {
		learnApi
			.diagStart()
			.then(setView)
			.catch((e: Error) => setError(e.message));
	}, [setError]);

	const question = view?.question ?? null;
	useEffect(() => {
		shownAt.current = performance.now();
	}, [question?.id]);

	// Nothing (left) to ask: the grades and ratings cover it, or the check is over
	const over = Boolean(view && (view.progress.finished || !view.question));
	useEffect(() => {
		if (over && view) void go(view.progress.asked > 0 ? "check-done" : "results");
	}, [over, view, go]);

	useEffect(() => {
		if (left === null) return;
		const t = setTimeout(() => {
			if (left > 1) return setLeft(left - 1);
			// time's up: the same as pressing Next
			setLeft(null);
			setView(nextView);
			setNextView(null);
			setGraded(null);
			setPicked(null);
		}, 1000);
		return () => clearTimeout(t);
	}, [left, nextView]);

	if (!view || !question) return <Frame screen="diagnostic">{null}</Frame>;

	const answer = async (option: string) => {
		if (busy) return;
		setBusy(true);
		try {
			const res = await learnApi.diagAnswer(question.id, option, Math.round(performance.now() - shownAt.current));
			if (res.graded) setGraded({ ...res.graded, answer: option });
			setNextView(res);
			setLeft(res.graded?.correct ? AUTO_NEXT_RIGHT : AUTO_NEXT_READ);
		} catch (e) {
			setError(e instanceof Error ? e.message : "Couldn’t save the answer");
		} finally {
			setBusy(false);
		}
	};
	const advance = () => {
		setLeft(null);
		setView(nextView);
		setNextView(null);
		setGraded(null);
		setPicked(null);
	};

	const p = view.progress;
	const { prompt, more } = splitStatement(question.statement_md);
	const unknown = graded?.answer === "not_sure";
	return (
		<Frame
			screen="diagnostic"
			back={back}
			actions={
				<Actions>
					{graded ? (
						<>
							<CalmButton onClick={advance}>{left !== null ? `Next in ${left}s` : "Next"}</CalmButton>
							{left !== null && (
								<CalmButton kind="text" arrow={false} onClick={() => setLeft(null)}>
									Stay here
								</CalmButton>
							)}
						</>
					) : (
						<CalmButton type="submit" form="cw-step-form" disabled={!picked || busy}>
							Check my answer
						</CalmButton>
					)}
					{!graded && (
						<CalmButton kind="text" onClick={() => void answer("not_sure")}>
							I’m not sure yet
						</CalmButton>
					)}
					<CalmButton kind="text" onClick={() => void go("results")}>
						Finish check later
					</CalmButton>
				</Actions>
			}
		>
			<Heading id={`diagnostic:${question.id}`} kicker={`${p.topic?.skill ?? "Quick check"} · question ${p.asked + 1} of about ${p.max}`} title={prompt} size={prompt.length > 260 ? "longer" : prompt.length > 130 ? "long" : undefined} />
			{more && <Markdown className="cw-statement">{more}</Markdown>}
			<form
				id="cw-step-form"
				className="cw-form cw-question"
				onSubmit={(e) => {
					e.preventDefault();
					if (picked) void answer(picked);
				}}
			>
				<fieldset disabled={Boolean(graded)}>
					<legend className="cw-visually-hidden">Choose one answer</legend>
					{question.options.map((o) => {
						// once checked: the right option is marked, and so is a wrong pick
						const mark = !graded ? "" : o.id === graded.correct_option_id ? " is-right" : o.id === graded.answer ? " is-wrong" : "";
						return (
							<label key={o.id} className={`cw-answer${mark}`}>
								<input name="answer" type="radio" value={o.id} checked={picked === o.id} onChange={() => setPicked(o.id)} />
								<OptionText text={o.text} />
								{mark && <small>{mark === " is-right" ? "Right answer" : "Your answer"}</small>}
							</label>
						);
					})}
				</fieldset>
				{graded && (
					<div className={`cw-answer-feedback cw-fold${graded.correct ? " is-right" : unknown ? "" : " is-wrong"}`} role="status">
						<CalmObject name={graded.correct ? "review" : "notebook"} />
						<p>
							<strong>{unknown ? "That’s fine." : graded.correct ? "That’s right." : "Not quite."}</strong>{" "}
							<DialogueLine
								id={`quick-check:${question.id}`}
								text={
									(unknown ? "We’ll start this topic from its basics. " : "") +
									(graded.counted === false ? `${graded.why ?? "This one isn’t counted"}. You’ll get another question on this topic. ` : "") +
									(graded.correct ? "" : `The right answer is “${question.options.find((o) => o.id === graded.correct_option_id)?.text ?? ""}”. `) +
									(graded.explanation ?? "")
								}
							/>
						</p>
					</div>
				)}
			</form>
		</Frame>
	);
}

// ── check-done ───────────────────────────────────────────────────────────────

export function CheckDone({ go, back }: ScreenProps) {
	return (
		<Frame
			screen="check-done"
			back={back}
			actions={
				<Actions>
					<CalmButton onClick={() => void go("results")}>Next</CalmButton>
				</Actions>
			}
		>
			<Heading id="check-done" title="Thanks for trying that." intro="Your answers help me choose what to practise with you." />
		</Frame>
	);
}

// ── results: the starting point ──────────────────────────────────────────────

// A pass is three right out of three. A topic the check was left in the middle of is neither a pass nor a miss.
const OUTCOME = { pass: "passed", miss: "not passed (a pass is 3 of 3)", untested: "not asked", open: "not finished (a pass is 3 of 3)" } as const;
const BASIS: Record<string, string> = { check: "you passed its topic", grade: "a strong course grade", inferred: "a later topic passed the check" };

/** Per skill: what the student said, what the check found, and what the plan does about it. */
export function Results({ go, back, show, setError }: ScreenProps) {
	const [sum, setSum] = useState<DiagSummary | null | undefined>(undefined);
	const [busy, setBusy] = useState(false);
	const standalone = useContext(StandaloneExit) !== null;
	useEffect(() => {
		learnApi
			.diagSummary()
			.then(setSum)
			.catch(() => setSum(null));
	}, []);

	// Skills the check touched, or where a course grade already sets the starting point
	const cards = (sum?.skills ?? []).filter((s) => s.tested.length || s.skipped.length);
	const again = async () => {
		setBusy(true);
		try {
			await learnApi.diagRestart();
			show("diagnostic");
		} catch (e) {
			setError(e instanceof Error ? e.message : "Couldn’t start another round");
		} finally {
			setBusy(false);
		}
	};

	return (
		<Frame
			screen="results"
			back={back}
			actions={
				<Actions>
					<CalmButton onClick={() => void go("preferences")}>{standalone ? "Back to Home" : "Next"}</CalmButton>
					{standalone ? (
						<CalmButton kind="text" disabled={busy} onClick={() => (sum?.taken && !sum.finished ? show("diagnostic") : void again())}>
							{!sum?.taken ? "Start the check" : sum.finished ? "Take another round" : "Continue the check"}
						</CalmButton>
					) : (
						<>
							{sum?.taken && !sum.finished && (
								<CalmButton kind="text" onClick={() => show("diagnostic")}>
									Continue the check
								</CalmButton>
							)}
							<CalmButton kind="text" onClick={() => show("skills-setup")}>
								Review confidence
							</CalmButton>
						</>
					)}
				</Actions>
			}
		>
			<Heading
				id="results"
				title="Here’s where we can begin."
				intro={
					sum?.taken
						? `${sum.asked} ${sum.asked === 1 ? "answer" : "answers"} across ${sum.topics_tested} ${sum.topics_tested === 1 ? "topic" : "topics"}: ${sum.correct} right, ${sum.asked - sum.correct} wrong. For each skill: what you said, what the check found, and what your plan does about it.`
						: "Your first plan can start from what you shared. The skill check stays on your Home page: take it any time for a more precise starting point."
				}
			/>
			{sum && (
				<>
					<div className="cw-readiness">
						<strong>{sum.taken ? `${sum.topics_passed} of ${sum.topics_tested}` : "Pending"}</strong>
						<span>
							{sum.taken ? `topics passed in the check. A pass is 3 right out of 3${sum.topics_open ? `; ${sum.topics_open} ${sum.topics_open === 1 ? "topic was" : "topics were"} not finished` : ""}.` : "No skill check yet."}
							{sum.skipped_by_check.modules > 0 && ` Because of your answers, your plan skips ${sum.skipped_by_check.modules} ${sum.skipped_by_check.modules === 1 ? "module" : "modules"} (${hm(sum.skipped_by_check.minutes)}).`}
							{sum.skipped_by_grade.modules > 0 && ` Because of your course grades, your plan skips ${sum.skipped_by_grade.modules} ${sum.skipped_by_grade.modules === 1 ? "module" : "modules"} (${hm(sum.skipped_by_grade.minutes)}).`}
							{sum.modules_to_confirm > 0 && ` Your plan keeps ${sum.modules_to_confirm} later ${sum.modules_to_confirm === 1 ? "module" : "modules"} of those topics, to confirm them.`}
						</span>
					</div>
					{sum.taken && !sum.finished && (
						<Note icon="notebook">
							You left the check early: {sum.skills_left} of {sum.skills_total} skills still have questions to ask. Nothing is skipped for a skill until it is checked. You can continue now, or later from your Home page.
						</Note>
					)}
					{cards.length ? (
						<div className="cw-evidence">
							{/* two columns that do not share rows: opening a card moves only the cards under it */}
							{[0, 1].map((col) => (
								<div key={col} className="cw-evidence-col">
							{cards.filter((_, i) => i % 2 === col).map((e) => (
								<details key={e.skill_id} className="cw-evidence-card">
									<summary>
										<CalmObject name="review" />
										<span>
											<strong>{e.name}</strong>
											<small>{e.tested.length ? `You said “${e.said_label}” · the check: ${e.found}` : `You said “${e.said_label}” · not checked, a course grade sets the start`}</small>
										</span>
									</summary>
									<div className="cw-fold">
										<dl>
											{e.started_at && (
												<>
													<dt>Where the check started</dt>
													<dd>
														{e.started_at}, because {e.start_why}.
													</dd>
												</>
											)}
											{e.tested.length > 0 && (
												<>
													<dt>What it found</dt>
													{e.tested.map((t) => (
														<dd key={t.topic_id}>
															{t.name}: {t.correct} of {t.asked} right, {OUTCOME[t.outcome ?? "open"]}. {t.reason}.
															{t.missed.map((m) => (
																<span key={m.question_id} className="cw-missed">
																	Wrong: “{m.prompt}” You chose “{m.chosen}”. The right answer is “{m.answer}”.
																</span>
															))}
														</dd>
													))}
												</>
											)}
											<dt>What your plan does</dt>
											{e.skipped.map((k) => (
												<dd key={k.module}>
													Skips “{k.module}” ({hm(k.minutes)}): {BASIS[k.basis] ?? "the topic is mastered"}.
												</dd>
											))}
											{e.kept_to_confirm > 0 && (
												<dd>
													Keeps {e.kept_to_confirm} later {e.kept_to_confirm === 1 ? "module" : "modules"} of those topics: the short check at the end of each one confirms it.
												</dd>
											)}
											{e.starts_from_basics.length > 0 && <dd>Starts from the first module: {e.starts_from_basics.join(", ")}.</dd>}
											{!e.skipped.length && !e.starts_from_basics.length && <dd>Nothing is skipped here yet.</dd>}
										</dl>
									</div>
								</details>
							))}
								</div>
							))}
						</div>
					) : (
						<Note icon="notebook">Nothing is skipped yet. Practice from your dashboard, and the skill check on Home, refine this starting point.</Note>
					)}
				</>
			)}
		</Frame>
	);
}
