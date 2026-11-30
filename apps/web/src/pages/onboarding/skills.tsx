import { useEffect, useRef, useState, type CSSProperties, type PointerEvent as ReactPointerEvent } from "react";
import { Actions, CalmButton, CalmObject, Choice, DialogueLine, Heading, Mascot, Note } from "@/components/calm";
import { levels } from "@/lib/calm-catalog";
import { sliderPose } from "@/lib/calm";
import { learnApi, type DiagView, type Graded, type OverallLevel } from "@/lib/learn";
import { Frame } from "./parts";
import type { ScreenProps } from "./types";

// ── diagnostic-intro: overall level ──────────────────────────────────────────

const LEVELS: [OverallLevel, string, string, string][] = [
	["beginner", "Beginner", "I’m starting with the basics.", "sprout"],
	["intermediate", "Intermediate", "I’ve used these skills on my own.", "blocks"],
	["advanced", "Advanced", "I can tackle unfamiliar problems.", "map"],
];

export function DiagnosticIntro({ state, go, back }: ScreenProps) {
	const [level, setLevel] = useState<OverallLevel | null>(state.settings.overall_level);
	const goal = state.goals.find((g) => g.variant_id === state.settings.goal_variant_id);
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
			<div className="cw-choice-list" data-onboarding-options="up" role="group" aria-label="Overall level">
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
	const goal = state.goals.find((g) => g.variant_id === state.settings.goal_variant_id);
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
			<div className="cw-sliders" data-onboarding-options="up" style={{ "--cw-skill-slots": Math.min(size, skills.length) } as CSSProperties}>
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
			<Heading id="check-intro" title="Try a small skill check." intro="A few short questions help us choose a better starting point. You can ask to do this later." />
			<Note icon="notebook">Try each question at your pace. You can say “I’m not sure yet” or go straight to your starting plan.</Note>
		</Frame>
	);
}

// ── diagnostic: the adaptive check ───────────────────────────────────────────

/** A bank question's statement, split as the template shows it: the prompt as the title, any code below it. */
function splitStatement(md: string): { prompt: string; more: string; code: string | null } {
	const fence = md.match(/```[\w-]*\n([\s\S]*?)```/);
	const prose = md.replace(/```[\s\S]*?```/g, "").trim();
	const [prompt, ...rest] = prose.split(/\n\s*\n/);
	const plain = (s: string) => s.replace(/\*\*|__|`/g, "").replace(/^#+\s*/gm, "").trim();
	return { prompt: plain(prompt ?? ""), more: plain(rest.join(" ")), code: fence ? fence[1].trimEnd() : null };
}

export function Diagnostic({ go, back, setError }: ScreenProps) {
	const [view, setView] = useState<DiagView | null>(null);
	const [picked, setPicked] = useState<string | null>(null);
	const [graded, setGraded] = useState<(Graded & { answer: string }) | null>(null);
	const [nextView, setNextView] = useState<DiagView | null>(null);
	const [busy, setBusy] = useState(false);
	const shownAt = useRef(0);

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

	if (!view || !question) return <Frame screen="diagnostic">{null}</Frame>;

	const answer = async (option: string) => {
		if (busy) return;
		setBusy(true);
		try {
			const res = await learnApi.diagAnswer(question.id, option, Math.round(performance.now() - shownAt.current));
			if (res.graded) setGraded({ ...res.graded, answer: option });
			setNextView(res);
		} catch (e) {
			setError(e instanceof Error ? e.message : "Couldn’t save the answer");
		} finally {
			setBusy(false);
		}
	};
	const advance = () => {
		setView(nextView);
		setNextView(null);
		setGraded(null);
		setPicked(null);
	};

	const p = view.progress;
	const { prompt, more, code } = splitStatement(question.statement_md);
	const unknown = graded?.answer === "not_sure";
	return (
		<Frame
			screen="diagnostic"
			back={back}
			actions={
				<Actions>
					{graded ? (
						<CalmButton onClick={advance}>Next</CalmButton>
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
			<Heading id={`diagnostic:${question.id}`} kicker={`Quick check · ${p.asked + 1} of about ${p.max}`} title={prompt} intro={more || undefined} />
			{code && (
				<pre className="cw-code">
					<code>{code}</code>
				</pre>
			)}
			<form
				id="cw-step-form"
				className="cw-form cw-question"
				onSubmit={(e) => {
					e.preventDefault();
					if (picked) void answer(picked);
				}}
			>
				<fieldset key={question.id} data-onboarding-options="up" disabled={Boolean(graded)}>
					<legend className="cw-visually-hidden">Choose one answer</legend>
					{question.options.map((o) => (
						<label key={o.id} className="cw-answer">
							<input name="answer" type="radio" value={o.id} checked={picked === o.id} onChange={() => setPicked(o.id)} />
							<span>{o.text}</span>
						</label>
					))}
				</fieldset>
				{graded && (
					<div className="cw-answer-feedback cw-fold" role="status">
						<CalmObject name={graded.correct ? "review" : "notebook"} />
						<p>
							<strong>{unknown ? "That’s fine." : graded.correct ? "That’s right." : "Here’s how it works."}</strong>{" "}
							<DialogueLine
								id={`quick-check:${question.id}`}
								text={
									(unknown ? "We’ll start this topic from its basics. " : "") +
									(graded.counted === false ? "That was quick, so it won’t count; you’ll get another question on this topic. " : "") +
									(graded.explanation ?? `The answer is ${question.options.find((o) => o.id === graded.correct_option_id)?.text ?? ""}.`)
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

export function Results({ state, go, back, show }: ScreenProps) {
	const [diag, setDiag] = useState<DiagView | null | undefined>(undefined);
	useEffect(() => {
		learnApi
			.diagGet()
			.then(setDiag)
			.catch(() => setDiag(null)); // never started
	}, []);
	const goal = state.goals.find((g) => g.variant_id === state.settings.goal_variant_id);
	const tested = (diag?.progress.results ?? []).filter((r) => r.asked > 0);
	const count = tested.reduce((n, r) => n + r.asked, 0);
	const correct = tested.reduce((n, r) => n + r.correct, 0);

	// One card per goal skill the check touched (template `model.evidence`)
	const evidence = (goal?.skills ?? [])
		.map((s) => {
			const rows = tested.filter((r) => r.skill_id === s.skill_id);
			const asked = rows.reduce((n, r) => n + r.asked, 0);
			const right = rows.reduce((n, r) => n + r.correct, 0);
			const c = state.settings.skill_confidence[s.skill_id];
			return { ...s, asked, right, rows, reported: c === undefined ? "No rating yet" : c < 0 ? "Not sure" : levels[c] };
		})
		.filter((e) => e.asked > 0);
	const firstUp = (goal?.skills ?? []).filter((s) => s.importance === "MUST").slice(0, 2);

	return (
		<Frame
			screen="results"
			back={back}
			actions={
				<Actions>
					<CalmButton onClick={() => void go("preferences")}>Next</CalmButton>
					<CalmButton kind="text" onClick={() => show("skills-setup")}>
						Review confidence
					</CalmButton>
				</Actions>
			}
		>
			<Heading
				id="results"
				title="Here’s where we can begin."
				intro={count ? `${count} quick-check ${count === 1 ? "answer" : "answers"} informed this starting point. We’ll gather more evidence as you learn.` : "Your initial path can start with what you shared. A short check later can make the starting point more precise."}
			/>
			{diag !== undefined && (
				<>
					<div className="cw-readiness">
						<strong>{count ? `${Math.round((100 * correct) / count)}%` : "Pending"}</strong>
						<span>Starting readiness · {count ? "share of checked answers you demonstrated" : "take a quick check for an estimate"}</span>
					</div>
					<h2>Next milestones</h2>
					<ol>
						{firstUp.map((s) => (
							<li key={s.skill_id}>Build {s.name.toLowerCase()} with short, regular practice.</li>
						))}
					</ol>
					{evidence.length ? (
						<div className="cw-evidence" data-onboarding-options="across">
							{evidence.map((e) => (
								<details key={e.skill_id} className="cw-evidence-card">
									<summary>
										<CalmObject name="review" />
										<span>
											<strong>{e.name}</strong>
											<small>{e.right / e.asked >= 0.8 ? "A strong start" : e.right / e.asked >= 0.5 ? "Getting there" : "Worth a review first"}</small>
										</span>
									</summary>
									<div className="cw-fold">
										<dl>
											<dt>You reported</dt>
											<dd>{e.reported}</dd>
											<dt>Quick check</dt>
											<dd>
												{e.right} of {e.asked} answered correctly. Estimate only.
											</dd>
										</dl>
										{e.rows.map((r) => (
											<p key={r.topic_id}>
												{r.name}: {r.correct} of {r.asked}
											</p>
										))}
									</div>
								</details>
							))}
						</div>
					) : (
						<Note icon="notebook">Practice from your dashboard keeps refining this starting point.</Note>
					)}
				</>
			)}
		</Frame>
	);
}
