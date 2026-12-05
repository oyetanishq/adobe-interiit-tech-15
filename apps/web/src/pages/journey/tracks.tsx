/**
 * The Tracks panel on My Journey (docs/roadmap/career-goals.md): the student's career goal, why each of its topics is there,
 * switching goal, and the tracks they can add on top of it, at a depth (Basics, Working, Full), with the hours
 * each adds. Every change is a preview card, the buddy's own (Decision): nothing changes until "Apply change".
 */
import { useCallback, useEffect, useState } from "react";
import { Decision } from "@/components/buddy/chat";
import type { Proposal } from "@/lib/learn";
import { DEPTH_IDS, tracksApi, type Fit, type TrackOp, type TrackView, type TracksView } from "@/lib/tracks";

const day = (d: string) => new Date(`${d}T12:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
const mins = (m: number) => (m < 60 ? `${m} min` : `${Math.floor(m / 60)} h${m % 60 ? ` ${m % 60} min` : ""}`);
const hrs = (h: number) => `${Math.max(1, Math.round(h))} h`;

type Asked = { op: TrackOp; ref: string; name: string; depth?: number };

/** What a track's line says: in the roadmap (at what depth), covered by the goal, or the hours it adds. */
function trackLine(t: TrackView, goalName: string | null): string {
	if (t.locked) return `${hrs(t.hours)} · always included`;
	if (t.on) return `In your roadmap · ${t.depth_label} · ${hrs(t.hours)} of its own`;
	if (t.covered === "full") return goalName ? `Covered by ${goalName}` : "Already in your roadmap";
	const full = t.options[t.options.length - 1];
	return `${t.covered === "partly" ? "Partly covered · adds" : "Adds"} about ${hrs(full ? full.hours : t.hours)}`;
}

export function TracksPanel({ onClose }: { onClose(): void }) {
	const [view, setView] = useState<TracksView | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [card, setCard] = useState<Proposal | null>(null);
	// the change asked for, so a fix for it ("add 30 min a day") can go on the same card
	const [asked, setAsked] = useState<Asked | null>(null);
	const [busy, setBusy] = useState<string | null>(null);
	// the track whose depth choice is open, and whether the goal list is open
	const [choosing, setChoosing] = useState<string | null>(null);
	const [goals, setGoals] = useState(false);

	const load = useCallback(
		() =>
			tracksApi.get().then(
				(v) => {
					setView(v);
					setError(null);
				},
				(e: unknown) => setError(e instanceof Error ? e.message : "Couldn’t load your tracks"),
			),
		[],
	);
	useEffect(() => {
		void load();
	}, [load]);

	const preview = async (a: Asked, fit?: Fit) => {
		setBusy(fit ? `fit:${fit.kind}` : a.ref);
		setError(null);
		if (!fit) setCard(null);
		setAsked(a);
		setChoosing(null);
		setGoals(false);
		try {
			setCard(await tracksApi.preview(a.op, a.ref, fit, a.depth ? DEPTH_IDS[a.depth] : undefined));
		} catch (e) {
			setError(e instanceof Error ? e.message : "Couldn’t prepare that change");
		} finally {
			setBusy(null);
		}
	};

	const goal = view?.goal ?? null;
	// the depths a track can be added at, or changed to when it is in already
	const depthChoices = (t: TrackView) => t.options.filter((o) => !t.on || o.depth !== t.depth);
	const add = (t: TrackView) => {
		const choices = depthChoices(t);
		if (choices.length === 1) void preview({ op: "add_track", ref: t.track_id, name: t.name, depth: choices[0].depth });
		else setChoosing(choosing === t.track_id ? null : t.track_id);
	};

	return (
		<section className="journey-dialog journey-tracks" role="dialog" aria-label="Your goal and tracks">
			<header>
				<div>
					<p className="journey-tracks-over">{view ? `${view.domain_name} · about ${Math.round(view.hours)} h` : "Your roadmap"}</p>
					<h2>{view ? (goal ? goal.name : "Just the basics") : "Tracks"}</h2>
				</div>
				<button type="button" className="journey-dialog-close" aria-label="Close" onClick={onClose}>
					<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden>
						<path d="M6 6l12 12M18 6 6 18" />
					</svg>
				</button>
			</header>
			<div className="journey-dialog-body">
				{view && <p>{goal ? goal.description : "The foundations of your field. Pick a goal to aim them at, or add tracks on top."}</p>}
				{view && (
					<div className="journey-goal-actions">
						<button type="button" className="journey-cta is-quiet" disabled={busy !== null} aria-expanded={goals} onClick={() => setGoals(!goals)}>
							{goal ? "Change goal" : "Pick a goal"}
						</button>
					</div>
				)}
				{view && goals && (
					<ul className="journey-tracks-list" aria-label="Goals">
						{view.goals.map((g) => (
							<li key={g.variant_id} className={g.current ? "is-on" : ""}>
								<div>
									<strong>{g.name}</strong>
									<small>{g.current ? "Your goal" : `About ${hrs(g.hours)}`}</small>
									<span>{g.description}</span>
								</div>
								{!g.current && (
									<button type="button" className="journey-cta" disabled={busy !== null} onClick={() => void preview({ op: "set_goal", ref: g.variant_id, name: g.name })}>
										{busy === g.variant_id ? "…" : "Switch"}
									</button>
								)}
							</li>
						))}
					</ul>
				)}
				{goal && goal.topics.length > 0 && (
					<details className="journey-goal-why">
						<summary>Why these {goal.topics.length} topics</summary>
						<ul>
							{goal.topics.map((t) => (
								<li key={t.topic_id}>
									<strong>{t.name}</strong> <small>{t.importance === "MUST" ? "must" : t.importance === "SHOULD" ? "should" : "nice to have"}</small>
									{t.why && <span>{t.why}</span>}
									{t.source && (
										<a href={t.source} target="_blank" rel="noreferrer">
											Source
										</a>
									)}
								</li>
							))}
						</ul>
					</details>
				)}
				<p>{goal ? `Add a track on top of ${goal.name}, as deep as you want. It comes after your goal, and if time gets short it is trimmed first. Take one out and your finished work stays finished.` : "Add a track and it comes after what you have now, with anything it needs first. Take one out and your finished work stays finished."}</p>
				{error && (
					<p className="journey-note" role="alert">
						{error}
					</p>
				)}
				{card && card.status === "impossible" && asked ? (
					<FitChoices card={card} name={asked.name} busy={busy} onPick={(fit) => void preview(asked, fit)} onCancel={() => setCard(null)} />
				) : (
					card && (
						<div className="journey-tracks-card">
							<Decision
								key={card.id}
								proposal={card}
								onDecided={(accepted) => {
									if (accepted) void load();
									setCard(null);
								}}
							/>
						</div>
					)
				)}
				{!view && !error && <p>Loading…</p>}
				{view && (
					<ul className="journey-tracks-list" aria-label="Tracks">
						{view.tracks.map((t) => (
							<li key={t.track_id} className={`${t.on ? "is-on" : ""}${choosing === t.track_id ? " is-choosing" : ""}`}>
								<div>
									<strong>
										{t.name}
										{t.suggested && !t.on && <em className="journey-tag">Suggested</em>}
									</strong>
									<small>{trackLine(t, goal?.name ?? null)}</small>
									<span>{t.description}</span>
								</div>
								{!t.locked && !(t.covered === "full" && !t.on) && (
									<div className="journey-track-buttons">
										{t.on && depthChoices(t).length > 0 && (
											<button type="button" className="journey-cta is-quiet" disabled={busy !== null} aria-expanded={choosing === t.track_id} onClick={() => setChoosing(choosing === t.track_id ? null : t.track_id)}>
												Depth
											</button>
										)}
										<button
											type="button"
											className={`journey-cta${t.on ? " is-quiet" : ""}`}
											disabled={busy !== null}
											aria-expanded={!t.on && depthChoices(t).length > 1 ? choosing === t.track_id : undefined}
											onClick={() => (t.on ? void preview({ op: "remove_track", ref: t.track_id, name: t.name }) : add(t))}
										>
											{busy === t.track_id ? "…" : t.on ? "Remove" : "Add"}
										</button>
									</div>
								)}
								{choosing === t.track_id && (
									<div className="journey-depths" role="group" aria-label={`How deep to go in ${t.name}`}>
										{depthChoices(t).map((o) => (
											<button
												key={o.depth}
												type="button"
												className="journey-fit-choice"
												disabled={busy !== null}
												onClick={() => void preview({ op: "add_track", ref: t.track_id, name: `${t.name} (${o.label.toLowerCase()})`, depth: o.depth })}
											>
												<strong>
													{o.label}
													{t.on && t.depth != null ? (o.depth > t.depth ? " · go deeper" : " · less deep") : ""}
												</strong>
												<small>
													{o.topics} of its {t.topics.length} topics · {t.on ? "" : "adds "}about {hrs(o.hours)}
												</small>
											</button>
										))}
									</div>
								)}
							</li>
						))}
					</ul>
				)}
				{view && (view.added_topics.length > 0 || view.removed_topics.length > 0) && (
					<>
						<p>Single topics you changed</p>
						<ul className="journey-tracks-list">
							{view.added_topics.map((t) => (
								<li key={t.topic_id} className="is-on">
									<div>
										<strong>{t.name}</strong>
										<small>Added</small>
									</div>
									<button type="button" className="journey-cta is-quiet" disabled={busy !== null} onClick={() => void preview({ op: "remove_topic", ref: t.topic_id, name: t.name })}>
										Remove
									</button>
								</li>
							))}
							{view.removed_topics.map((t) => (
								<li key={t.topic_id}>
									<div>
										<strong>{t.name}</strong>
										<small>Taken out</small>
									</div>
									<button type="button" className="journey-cta" disabled={busy !== null} onClick={() => void preview({ op: "add_topic", ref: t.topic_id, name: t.name })}>
										Put back
									</button>
								</li>
							))}
						</ul>
					</>
				)}
			</div>
		</section>
	);
}

/** The change doesn't fit by the target date: what would make it fit, each becoming one card with the change (applied
 * only with that card's Apply). Built from the card's own alternatives (api/tools.store_proposal). */
function FitChoices({ card, name, busy, onPick, onCancel }: { card: Proposal; name: string; busy: string | null; onPick(fit: Fit): void; onCancel(): void }) {
	const fit = card.alternatives?.fit_options;
	const trim = card.alternatives?.compress;
	const choices: { key: string; fit: Fit; title: string; detail: string }[] = [];
	if (fit?.more_minutes_per_day) choices.push({ key: "more_minutes", fit: { kind: "more_minutes", minutes: fit.more_minutes_per_day }, title: `Add ${mins(fit.more_minutes_per_day)} a day`, detail: "Keeps your date and all the work." });
	if (fit?.later_date) choices.push({ key: "later_date", fit: { kind: "later_date", date: fit.later_date }, title: `Move your date to ${day(fit.later_date)}`, detail: "The earliest date where everything fits, at your current daily time." });
	if (trim?.status === "fits") choices.push({ key: "compress", fit: { kind: "compress" }, title: "Keep the date, trim optional work", detail: `Every must-have stays. ${trim.dropped} optional modules dropped and ${trim.shortened} shortened.` });
	return (
		<div className="journey-fit" role="group" aria-label="How to make it fit">
			<p className="journey-fit-head">
				<strong>{name} doesn’t fit by {card.before.hard_date ? day(card.before.hard_date) : "your date"} yet.</strong> You’d be about {card.after.shortfall_hours} h short. Pick a way to make room; you’ll see the change before anything is saved.
			</p>
			{choices.length ? (
				<div className="journey-fit-list">
					{choices.map((c) => (
						<button key={c.key} type="button" className="journey-fit-choice" disabled={busy !== null} onClick={() => onPick(c.fit)}>
							<strong>{busy === `fit:${c.key}` ? "Preparing…" : c.title}</strong>
							<small>{c.detail}</small>
						</button>
					))}
				</div>
			) : (
				<p className="journey-note">None of the usual fixes make room for it. Try a smaller track, or ask My Buddy.</p>
			)}
			<button type="button" className="journey-fit-cancel" onClick={onCancel}>
				Cancel
			</button>
		</div>
	);
}
