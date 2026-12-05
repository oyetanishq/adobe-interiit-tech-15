import { useRef, useState, type PointerEvent as ReactPointerEvent } from "react";
import { useNavigate } from "react-router";
import { Actions, CalmButton, CalmDialog, CalmObject, Choice, Heading, Why } from "@/components/calm";
import { buddyPortrait, ANIMALS, COMPANIONS, faceCrop, type Animal } from "@/lib/buddy";
import { domainFor, domains, futures, goalIcon } from "@/lib/calm-catalog";
import { sceneSrc } from "@/lib/calm";
import { useMyBuddy } from "@/lib/use-my-buddy";
import { KiboWordmark } from "@/components/brand";
import { useAuthStore } from "@/store/auth";
import { baseGoalId, goalOf, learnApi, type GoalOption } from "@/lib/learn";
import { Frame } from "./parts";
import type { ScreenProps } from "./types";

// ── identity: the learner card and the buddy ────────────────────────────────

/** The companion's face for the picker (template `mascot.portrait`). */
function Portrait({ animal }: { animal: Animal }) {
	const framed = animal === "dragon" || animal === "cat";
	const crop = faceCrop(animal);
	return (
		<span className={`cw-companion-face${framed ? " cw-companion-face-framed" : ""}`} data-animal={animal} aria-hidden="true">
			<img className="cw-face-image" src={buddyPortrait(animal)} alt="" width={568} height={568} decoding="async" style={framed ? undefined : { width: crop.width, left: crop.left }} />
		</span>
	);
}

/**
 * The learner pass: tilts as you drag it (template pointer handler on `[data-cw-card]`), settles back when
 * you let go.
 */
function LearnerCard({ name, institution, programme, semester, cgpa, onEdit }: { name: string; institution: string; programme: string; semester: number | null; cgpa: number | null; onEdit: () => void }) {
	const card = useRef<HTMLElement>(null);
	const down = (e: ReactPointerEvent<HTMLElement>) => {
		const el = card.current;
		if (!el || (e.target as HTMLElement).closest("button, a, input") || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
		const origin = e.clientX;
		el.setPointerCapture(e.pointerId);
		el.classList.add("cw-id-moving");
		const move = (p: PointerEvent) => el.style.setProperty("--cw-tilt", `${Math.max(-8, Math.min(8, (p.clientX - origin) / 13))}deg`);
		const settle = () => {
			el.classList.remove("cw-id-moving");
			el.style.removeProperty("--cw-tilt");
			el.removeEventListener("pointermove", move);
		};
		el.addEventListener("pointermove", move);
		el.addEventListener("lostpointercapture", settle, { once: true });
	};
	return (
		<div className="cw-id-wrap">
			<article ref={card} className="cw-id" data-cw-card aria-label="Your Kibo learner card" onPointerDown={down}>
				<span className="cw-id-ribbon" aria-hidden="true">
					<span>
						<CalmObject name="sprout" />
					</span>
				</span>
				<div className="cw-id-header">
					<span>KIBO LEARNER PASS</span>
					<b aria-label="Kibo">
						<KiboWordmark on="light" className="cw-id-wordmark" />
					</b>
				</div>
				<div className="cw-id-person">
					<div className="cw-id-picture">
						<img src={sceneSrc("shore")} alt="" width={140} height={164} />
					</div>
					<div className="cw-id-details">
						<strong>{name || "Your name"}</strong>
						<span>{institution}</span>
						<span>{programme || "Your programme"}</span>
						<span>{semester ? `Semester ${semester}` : "Semester not added"}</span>
					</div>
				</div>
				<div className="cw-id-bottom">
					<dl>
						<div>
							<dt>CGPA</dt>
							<dd>
								{cgpa != null ? (
									<>
										{cgpa.toFixed(2)} <small>/ 10</small>
									</>
								) : (
									<small>After your first grades</small>
								)}
							</dd>
						</div>
					</dl>
					<button type="button" className="cw-id-edit" onClick={onEdit}>
						<span aria-hidden="true">↗</span> Edit details
					</button>
				</div>
			</article>
		</div>
	);
}

export function Identity({ state, go, setError }: ScreenProps) {
	const user = useAuthStore((s) => s.user);
	const setBuddy = useAuthStore((s) => s.setBuddy);
	const [animal, setAnimal] = useState<Animal>(useMyBuddy());
	const [panel, setPanel] = useState<"card" | "buddy">("card");
	const [editing, setEditing] = useState(false);
	const who = COMPANIONS[animal];
	const p = state.programme;
	const r = state.record;

	const pick = (a: Animal) => {
		setAnimal(a);
		void setBuddy(a).catch(() => setError("Couldn’t save your buddy"));
	};

	return (
		<Frame
			screen="identity"
			pose="calm-waving"
			actions={
				<Actions>
					<CalmButton className="cw-identity-next" onClick={() => setPanel("buddy")}>
						Choose your buddy
					</CalmButton>
					<CalmButton className="cw-identity-confirm" disabled={!state.has_profile} onClick={() => void go("goals")}>
						Let’s go, {who.name}
					</CalmButton>
				</Actions>
			}
		>
			<Heading id="identity" title={`Hi, I’m ${who.name}. Shall we get started?`} intro="Here’s your learner card. Choose the buddy you’d like to take along." />
			<div className="cw-identity-tabs" role="group" aria-label="Learner card and buddy">
				<button type="button" aria-pressed={panel !== "buddy"} onClick={() => setPanel("card")}>
					Your card
				</button>
				<button type="button" aria-pressed={panel === "buddy"} onClick={() => setPanel("buddy")}>
					Your buddy
				</button>
			</div>
			<div className="cw-identity-layout" data-panel={panel}>
				<section className="cw-learner-section" aria-labelledby="cw-learner-title">
					<h2 id="cw-learner-title">Your learner card</h2>
					<p className="cw-section-description">A little snapshot of where you’re starting.</p>
					<LearnerCard
						name={user?.name ?? ""}
						institution={p ? `Roll no. ${p.roll_no}` : "Your college"}
						programme={p?.programme.name ?? ""}
						semester={p?.current_semester ?? null}
						cgpa={r?.cgpa ?? null}
						onEdit={() => setEditing(true)}
					/>
					<p className="cw-id-source">{state.has_profile ? "Provided by your institute. Something wrong? Your admin can correct it." : "Your institute hasn’t added your record yet. Ask your admin, then log in again."}</p>
				</section>
				<section className="cw-companion-section" aria-labelledby="cw-companion-title">
					<h2 id="cw-companion-title">Choose your companion</h2>
					<p className="cw-section-description">Pick a buddy to keep you company as you learn.</p>
					<div className="cw-companion-picker" role="group" aria-label="Learning companions">
						{ANIMALS.map((a) => (
							<button key={a} type="button" className="cw-companion-option" aria-pressed={animal === a} aria-label={`${COMPANIONS[a].name} the ${COMPANIONS[a].species.toLowerCase()}`} onClick={() => pick(a)}>
								<span className="cw-companion-check" aria-hidden="true">
									✓
								</span>
								<Portrait animal={a} />
								<strong>{COMPANIONS[a].name}</strong>
							</button>
						))}
					</div>
					<div className="cw-companion-intro" role="status" aria-live="polite" aria-atomic="true">
						<div className="cw-companion-copy">
							<h3>Meet {who.name}.</h3>
							<p>{who.line}</p>
						</div>
					</div>
					<p className="cw-companion-note">You can change your companion anytime in My Buddy settings.</p>
				</section>
			</div>
			<CalmDialog open={editing} onClose={() => setEditing(false)} title="Review your student profile">
				<p className="cw-muted">Your learner card comes from your institute’s academic record, so your plan works from your real courses and grades.</p>
				<dl className="cw-profile-facts">
					<div>
						<dt>Programme</dt>
						<dd>{p?.programme.name ?? "Not added yet"}</dd>
					</div>
					<div>
						<dt>Semester</dt>
						<dd>{p ? `${p.current_semester} · batch of ${p.admission_year}` : "Not added yet"}</dd>
					</div>
					<div>
						<dt>CGPA</dt>
						<dd>{r?.cgpa != null ? r.cgpa.toFixed(2) : "After your first grades"}</dd>
					</div>
					<div>
						<dt>Credits earned</dt>
						<dd>{r?.credits_earned ?? 0}</dd>
					</div>
				</dl>
				<p className="cw-muted">To correct something, ask your admin: the change reaches your plan straight away.</p>
			</CalmDialog>
		</Frame>
	);
}

// ── goals: pick a direction ──────────────────────────────────────────────────

/** One card per domain: its "Just the basics" entry (or, for an old goal id, its own). */
function domainCards(goals: GoalOption[]): GoalOption[] {
	const seen = new Set<string>();
	const out: GoalOption[] = [];
	for (const g of goals) {
		const key = g.domain ?? g.variant_id;
		if (seen.has(key)) continue;
		seen.add(key);
		out.push(goals.find((x) => x.domain === key && x.kind === "basics") ?? g);
	}
	return out;
}

/** The career goals of a domain, then Just the basics (docs/roadmap/career-goals.md). */
function domainGoals(goals: GoalOption[], domain: string | undefined): GoalOption[] {
	const mine = goals.filter((g) => g.domain === domain);
	return [...mine.filter((g) => g.kind === "goal"), ...mine.filter((g) => g.kind !== "goal")];
}

export function Goals({ state, go, back }: ScreenProps) {
	const saved = state.settings.goal_variant_id;
	const savedDomain = goalOf(state.goals, saved)?.domain;
	const cards = domainCards(state.goals);
	const guided = state.guidance_goals ?? [];
	const keptGuide = guided.find((g) => g.goal_id === state.settings.guidance_goal);
	const [pick, setPick] = useState(cards.find((g) => (g.domain ?? g.variant_id) === (savedDomain ?? goalOf(state.goals, saved)?.variant_id))?.variant_id ?? "");
	const picked = cards.find((g) => g.variant_id === pick);
	const pickedGuide = guided.find((g) => g.goal_id === pick);
	const next = () => {
		// a guided goal (docs/guidance-goals/README.md) has its own screen: guide only, or a roadmap beside it
		if (pickedGuide) return void go("guidance-detail", { guidance_goal: pickedGuide.goal_id });
		void go("domain-detail", { goal_variant_id: picked?.domain && picked.domain === savedDomain && saved ? saved : pick });
	};
	return (
		<Frame
			screen="goals"
			back={back}
			actions={
				<Actions>
					{/* the same domain keeps the goal and the tracks already picked */}
					<CalmButton disabled={!picked && !pickedGuide} onClick={next}>
						Next
					</CalmButton>
				</Actions>
			}
		>
			<Heading id="goals" title="What would you like to explore?" intro="Choose a direction. Next you pick a goal in it, and you can change both later with your buddy." />
			<div className="cw-toolkit cw-toolkit-two" role="group" aria-label="Learning directions">
				{cards.map((g) => (
					<Choice key={g.variant_id} compact icon={goalIcon(g.variant_id)} label={g.domain_name ?? g.name} pressed={pick === g.variant_id} onClick={() => setPick(g.variant_id)} />
				))}
			</div>
			{guided.length > 0 && (
				<>
					<h2>Something else? I can guide these, without a roadmap</h2>
					{keptGuide && (
						<p className="cw-intro">
							<strong>{keptGuide.name}</strong> stays as your guided goal beside the roadmap you pick above.
						</p>
					)}
					<div className="cw-toolkit cw-toolkit-two" role="group" aria-label="Guided goals">
						{guided.map((g) => (
							<Choice
								key={g.goal_id}
								compact
								icon="signpost"
								label={g.name}
								description={`Guided, not tracked · ${g.tracked_areas} of ${g.areas} areas measured here`}
								pressed={pick === g.goal_id}
								onClick={() => setPick(g.goal_id)}
							/>
						))}
					</div>
				</>
			)}
		</Frame>
	);
}

// ── guidance-detail: a goal we guide but don't track ────────────────────────

/** What a guided goal is and isn't, then "Just guide me" (no roadmap). A tracked goal can be added later from Home or the Goal page. */
export function GuidanceDetail({ state, back, setError }: ScreenProps) {
	const navigate = useNavigate();
	const markOnboarded = useAuthStore((s) => s.markOnboarded);
	const [busy, setBusy] = useState(false);
	const g = (state.guidance_goals ?? []).find((x) => x.goal_id === state.settings.guidance_goal);
	if (!g) return null;
	const alone = async () => {
		setBusy(true);
		try {
			await learnApi.saveSettings({ guidance_goal: g.goal_id, goal_variant_id: "", screen: "guidance-detail" });
			await learnApi.finish();
			markOnboarded();
			navigate("/goal", { replace: true });
		} catch (e) {
			setError(e instanceof Error ? e.message : "Couldn’t save that");
			setBusy(false);
		}
	};
	return (
		<Frame
			screen="guidance-detail"
			back={back}
			actions={
				<Actions>
					<CalmButton disabled={busy} onClick={() => void alone()}>
						Just guide me
					</CalmButton>
				</Actions>
			}
		>
			<Heading id={`guidance-detail:${g.goal_id}`} title={g.name} intro={`${g.description} I guide this goal, but I don’t track it: there’s no roadmap or mastery for it here.`} />
			<div className="cw-toolkit cw-toolkit-two">
				<section>
					<h2>What I can check</h2>
					<ul>
						{g.can_verify.map((x) => (
							<li key={x}>{x}</li>
						))}
					</ul>
				</section>
				<section>
					<h2>What I can’t check</h2>
					<ul>
						{g.cannot_verify.map((x) => (
							<li key={x}>{x}</li>
						))}
					</ul>
				</section>
			</div>
			<p className="cw-intro">
				{g.tracked_areas} of its {g.areas} skill areas overlap topics I do track, so those get real quizzes. About {g.hours_per_week.low}–{g.hours_per_week.high} hours a week
				is a common load beside classes (an estimate).
				{g.tracked_companions.length > 0 && ` A roadmap for ${g.tracked_companions.map((c) => c.name).join(" or ")} goes well beside it.`}
			</p>
		</Frame>
	);
}

// ── domain-detail: pick a goal in the direction ─────────────────────────────

export function DomainDetail({ state, go, back, show }: ScreenProps) {
	const saved = state.settings.goal_variant_id;
	const current = goalOf(state.goals, saved);
	const [pick, setPick] = useState(current?.variant_id ?? "");
	if (!current) return null;
	const options = domainGoals(state.goals, current.domain);
	const g = options.find((x) => x.variant_id === pick) ?? current;
	const domain = domainFor(g.variant_id);
	// a goal picked again keeps the tracks added on top of it; any other pick starts from the goal alone
	const goalId = saved && baseGoalId(saved) === g.variant_id ? saved : g.variant_id;
	// with no questions in the bank for this goal there is no skill check: straight on to preferences
	const next = g.has_check === false ? "preferences" : "diagnostic-intro";
	const careers = options.filter((x) => x.kind === "goal");
	return (
		<Frame
			screen="domain-detail"
			back={back}
			actions={
				<Actions>
					<CalmButton disabled={!pick} onClick={() => void go(next, { goal_variant_id: goalId })}>
						Next
					</CalmButton>
				</Actions>
			}
		>
			<Heading
				id={`domain-detail:${current.domain ?? current.variant_id}`}
				title={current.domain_name ?? current.name}
				intro={`${domains[domain].work} Pick the goal closest to where you want to be. You can add areas like ${(g.suggested_tracks ?? []).slice(0, 2).join(" or ") || "a new track"} later, from My Journey.`}
			/>
			<div className="cw-toolkit cw-toolkit-two" role="group" aria-label="Goals">
				{options.map((x) => (
					<Choice
						key={x.variant_id}
						compact
						icon={x.kind === "goal" ? "signpost" : goalIcon(x.variant_id)}
						label={x.goal_name ?? x.name}
						description={`${Math.round(x.hours ?? 0)} h · ${x.description ?? ""}`}
						pressed={pick === x.variant_id}
						onClick={() => setPick(x.variant_id)}
					/>
				))}
			</div>
			{g.kind === "goal" && (g.suggested_tracks ?? []).length > 0 && (
				<p className="cw-intro">
					<strong>Often added to {g.goal_name}</strong> · {(g.suggested_tracks ?? []).join(", ")}. Add any of them later, at the depth you want.
				</p>
			)}
			<h2>Where could this take me?</h2>
			<div className="cw-futures">
				{futures[domain].map((line) => (
					<p key={line}>{line}</p>
				))}
			</div>
			{g.first_experiment && (
				<p className="cw-intro">
					<strong>A first experiment</strong> · {g.first_experiment.title} ({g.first_experiment.minutes} min, from {g.first_experiment.topic}).
				</p>
			)}
			{careers.length > 1 && (
				<CalmButton kind="text" onClick={() => show("career-compare")}>
					Compare two goals
				</CalmButton>
			)}
		</Frame>
	);
}

// ── career-compare: two goals of the direction side by side ─────────────────

export function CareerCompare({ state, go, back }: ScreenProps) {
	const current = goalOf(state.goals, state.settings.goal_variant_id);
	const options = domainGoals(state.goals, current?.domain);
	const list = options.length > 1 ? options : state.goals;
	const ids = list.map((g) => g.variant_id);
	const first = current && ids.includes(current.variant_id) ? current.variant_id : ids[0];
	const [pair, setPair] = useState<[string, string]>([first, ids.find((x) => x !== first) ?? first]);
	const goals = pair.map((id) => list.find((g) => g.variant_id === id)!);
	const inSecond = new Set(goals[1].skills.map((s) => s.skill_id));
	const shared = goals[0].skills.filter((s) => inSecond.has(s.skill_id)).map((s) => s.name);
	const title = (g: GoalOption) => g.goal_name ?? g.name;

	return (
		<Frame
			screen="career-compare"
			back={back}
			actions={
				<Actions>
					<CalmButton kind="secondary" arrow={false} onClick={back}>
						Back to goals
					</CalmButton>
				</Actions>
			}
		>
			<Heading id="career-compare" title="See where the paths meet." intro="Compare two goals before you start. Skills they share count for both." />
			<div className="cw-compare">
				{goals.map((g) => (
					<article key={g.variant_id}>
						<CalmObject name={goalIcon(g.variant_id)} />
						<h2>{title(g)}</h2>
						<p>{g.description ?? domains[domainFor(g.variant_id)].work}</p>
						<dl>
							{g.hours != null && (
								<>
									<dt>About</dt>
									<dd>{Math.round(g.hours)} h of study</dd>
								</>
							)}
							<dt>Start with</dt>
							<dd>
								{g.skills
									.filter((s) => s.importance === "MUST")
									.map((s) => s.name)
									.join(" · ")}
							</dd>
							{g.first_experiment && (
								<>
									<dt>Try for {g.first_experiment.minutes} minutes</dt>
									<dd>{g.first_experiment.title}</dd>
								</>
							)}
						</dl>
						<CalmButton kind="secondary" arrow={false} onClick={() => void go("domain-detail", { goal_variant_id: g.variant_id })}>
							Choose this goal
						</CalmButton>
					</article>
				))}
			</div>
			<div className="cw-shared cw-fold">
				<CalmObject name="bridge" />
				<p>
					<strong>{shared.length ? "Shared foundations" : "Room for both"}</strong> {shared.length ? `${shared.join(", ")} count for both goals.` : "These two goals don’t share skills; you can still switch later."}
				</p>
			</div>
			<Why title="Adjust goals">
				<div className="cw-settings-grid">
					{pair.map((id, i) => (
						<label key={i} htmlFor={`cw-compare-${i}`}>
							Goal {i + 1}
							<select id={`cw-compare-${i}`} value={id} onChange={(e) => setPair(i === 0 ? [e.target.value, pair[1]] : [pair[0], e.target.value])}>
								{list.map((g) => (
									<option key={g.variant_id} value={g.variant_id} disabled={g.variant_id === pair[1 - i]}>
										{title(g)}
									</option>
								))}
							</select>
						</label>
					))}
				</div>
				{goals.map((g) => (
					<p key={g.variant_id}>
						<strong>{title(g)}</strong> {domains[domainFor(g.variant_id)].rhythm}
					</p>
				))}
			</Why>
		</Frame>
	);
}
