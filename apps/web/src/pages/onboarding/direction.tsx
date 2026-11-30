import { useRef, useState, type PointerEvent as ReactPointerEvent } from "react";
import { Actions, CalmButton, CalmDialog, CalmObject, Choice, Heading, Why } from "@/components/calm";
import { buddyPortrait, ANIMALS, COMPANIONS, faceCrop, type Animal } from "@/lib/buddy";
import { domainFor, domains, futures, goalIcon } from "@/lib/calm-catalog";
import { sceneSrc } from "@/lib/calm";
import { useMyBuddy } from "@/lib/use-my-buddy";
import { useAuthStore } from "@/store/auth";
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
function LearnerCard({ name, institution, programme, semester, cpi, onEdit }: { name: string; institution: string; programme: string; semester: number | null; cpi: number | null; onEdit: () => void }) {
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
			<article ref={card} className="cw-id" data-cw-card aria-label="Your FORK learner card" onPointerDown={down}>
				<span className="cw-id-ribbon" aria-hidden="true">
					<span>
						<CalmObject name="sprout" />
					</span>
				</span>
				<div className="cw-id-header">
					<span>FORK LEARNER PASS</span>
					<b>
						fork<span>.</span>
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
							<dt>CPI</dt>
							<dd>
								{cpi != null ? (
									<>
										{cpi.toFixed(2)} <small>/ 10</small>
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
						cpi={r?.cpi ?? null}
						onEdit={() => setEditing(true)}
					/>
					<p className="cw-id-source">{state.has_profile ? "Provided by your institute. Something wrong? Your admin can correct it." : "Your institute hasn’t added your record yet. Ask your admin, then log in again."}</p>
				</section>
				<section className="cw-companion-section" aria-labelledby="cw-companion-title">
					<h2 id="cw-companion-title">Choose your companion</h2>
					<p className="cw-section-description">Pick a buddy to keep you company as you learn.</p>
					<div className="cw-companion-picker" data-onboarding-options="across" role="group" aria-label="Learning companions">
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
						<dt>CPI</dt>
						<dd>{r?.cpi != null ? r.cpi.toFixed(2) : "After your first grades"}</dd>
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

export function Goals({ state, go, back, show }: ScreenProps) {
	const [goal, setGoal] = useState(state.settings.goal_variant_id ?? "");
	return (
		<Frame
			screen="goals"
			back={back}
			actions={
				<Actions>
					<CalmButton disabled={!goal} onClick={() => void go("domain-detail", { goal_variant_id: goal })}>
						Next
					</CalmButton>
				</Actions>
			}
		>
			<Heading id="goals" title="What would you like to explore?" intro="Choose a direction. Your plan gets you ready for it, and you can change it later with your buddy." />
			<div className="cw-toolkit cw-toolkit-two" data-onboarding-options="across" role="group" aria-label="Learning directions">
				{state.goals.map((g) => (
					<Choice key={g.variant_id} compact icon={goalIcon(g.variant_id)} label={g.name} pressed={goal === g.variant_id} onClick={() => setGoal(g.variant_id)} />
				))}
			</div>
			<div className="cw-quick-links">
				{state.goals.length > 1 && (
					<CalmButton kind="text" onClick={() => show("career-compare")}>
						Compare two directions
					</CalmButton>
				)}
			</div>
		</Frame>
	);
}

// ── domain-detail: what a direction involves ────────────────────────────────

export function DomainDetail({ state, go, back, show }: ScreenProps) {
	const g = state.goals.find((x) => x.variant_id === state.settings.goal_variant_id);
	if (!g) return null;
	const domain = domainFor(g.variant_id);
	const must = g.skills.filter((s) => s.importance === "MUST").map((s) => s.name);
	return (
		<Frame
			screen="domain-detail"
			back={back}
			actions={
				<Actions>
					<CalmButton onClick={() => void go("diagnostic-intro")}>Next</CalmButton>
				</Actions>
			}
		>
			<Heading id={`domain-detail:${g.variant_id}`} title={g.name} intro={`${domains[domain].work} You’ll build ${g.skills.length} skills, starting with ${must.slice(0, 3).join(", ")}.`} />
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
			{state.goals.length > 1 && (
				<CalmButton kind="text" onClick={() => show("career-compare")}>
					Compare with another direction
				</CalmButton>
			)}
		</Frame>
	);
}

// ── career-compare: two directions side by side ─────────────────────────────

export function CareerCompare({ state, go, back }: ScreenProps) {
	const ids = state.goals.map((g) => g.variant_id);
	const first = state.settings.goal_variant_id && ids.includes(state.settings.goal_variant_id) ? state.settings.goal_variant_id : ids[0];
	const [pair, setPair] = useState<[string, string]>([first, ids.find((x) => x !== first) ?? first]);
	const goals = pair.map((id) => state.goals.find((g) => g.variant_id === id)!);
	const inSecond = new Set(goals[1].skills.map((s) => s.skill_id));
	const shared = goals[0].skills.filter((s) => inSecond.has(s.skill_id)).map((s) => s.name);

	return (
		<Frame
			screen="career-compare"
			back={back}
			actions={
				<Actions>
					<CalmButton kind="secondary" arrow={false} onClick={back}>
						Back to directions
					</CalmButton>
				</Actions>
			}
		>
			<Heading id="career-compare" title="See where the paths meet." intro="Try either direction, or adjust them before you start. Skills they share count for both." />
			<div className="cw-compare" data-onboarding-options="across">
				{goals.map((g) => (
					<article key={g.variant_id}>
						<CalmObject name={goalIcon(g.variant_id)} />
						<h2>{g.name}</h2>
						<p>{domains[domainFor(g.variant_id)].work}</p>
						<dl>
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
							Choose this direction
						</CalmButton>
					</article>
				))}
			</div>
			<div className="cw-shared cw-fold">
				<CalmObject name="bridge" />
				<p>
					<strong>{shared.length ? "Shared foundations" : "Room for both"}</strong> {shared.length ? `${shared.join(", ")} count for both directions.` : "These two directions don’t share skills; you can still switch later."}
				</p>
			</div>
			<Why title="Adjust directions">
				<div className="cw-settings-grid" data-onboarding-options="across">
					{pair.map((id, i) => (
						<label key={i} htmlFor={`cw-compare-${i}`}>
							Direction {i + 1}
							<select id={`cw-compare-${i}`} value={id} onChange={(e) => setPair(i === 0 ? [e.target.value, pair[1]] : [pair[0], e.target.value])}>
								{state.goals.map((g) => (
									<option key={g.variant_id} value={g.variant_id} disabled={g.variant_id === pair[1 - i]}>
										{g.name}
									</option>
								))}
							</select>
						</label>
					))}
				</div>
				{goals.map((g) => (
					<p key={g.variant_id}>
						<strong>{g.name}</strong> {domains[domainFor(g.variant_id)].rhythm}
					</p>
				))}
			</Why>
		</Frame>
	);
}
