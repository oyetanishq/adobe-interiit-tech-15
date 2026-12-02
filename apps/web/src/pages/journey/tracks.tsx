/**
 * The Tracks panel on My Journey (docs/domain-roadmaps): the student's domain, each track in or out of the
 * roadmap with its hours, and a preview card for adding or removing one. The card is the buddy's own
 * (Decision): nothing changes until "Apply change".
 */
import { useCallback, useEffect, useState } from "react";
import { Decision } from "@/components/buddy/chat";
import type { Proposal } from "@/lib/learn";
import { tracksApi, type Fit, type TrackOp, type TracksView } from "@/lib/tracks";

const day = (d: string) => new Date(`${d}T12:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
const mins = (m: number) => (m < 60 ? `${m} min` : `${Math.floor(m / 60)} h${m % 60 ? ` ${m % 60} min` : ""}`);

export function TracksPanel({ onClose }: { onClose(): void }) {
	const [view, setView] = useState<TracksView | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [card, setCard] = useState<Proposal | null>(null);
	// the change asked for, so a fix for it ("add 30 min a day") can go on the same card
	const [asked, setAsked] = useState<{ op: TrackOp; ref: string; name: string } | null>(null);
	const [busy, setBusy] = useState<string | null>(null);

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

	const preview = async (op: TrackOp, ref: string, name: string, fit?: Fit) => {
		setBusy(fit ? `fit:${fit.kind}` : ref);
		setError(null);
		if (!fit) setCard(null);
		setAsked({ op, ref, name });
		try {
			setCard(await tracksApi.preview(op, ref, fit));
		} catch (e) {
			setError(e instanceof Error ? e.message : "Couldn’t prepare that change");
		} finally {
			setBusy(null);
		}
	};

	return (
		<section className="journey-dialog journey-tracks" role="dialog" aria-label="Tracks">
			<header>
				<div>
					<p className="journey-tracks-over">{view ? `${view.domain_name} · about ${Math.round(view.hours)} h` : "Your roadmap"}</p>
					<h2>Tracks</h2>
				</div>
				<button type="button" className="journey-dialog-close" aria-label="Close" onClick={onClose}>
					<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden>
						<path d="M6 6l12 12M18 6 6 18" />
					</svg>
				</button>
			</header>
			<div className="journey-dialog-body">
				<p>Add a track and it comes after what you have now, with anything it needs first. Take one out and your finished work stays finished.</p>
				{error && (
					<p className="journey-note" role="alert">
						{error}
					</p>
				)}
				{card && card.status === "impossible" && asked ? (
					<FitChoices card={card} name={asked.name} busy={busy} onPick={(fit) => void preview(asked.op, asked.ref, asked.name, fit)} onCancel={() => setCard(null)} />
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
					<ul className="journey-tracks-list">
						{view.tracks.map((t) => (
							<li key={t.track_id} className={t.on ? "is-on" : ""}>
								<div>
									<strong>{t.name}</strong>
									<small>
										{t.always_on ? `${Math.round(t.hours)} h · always included` : t.on ? `In your roadmap · ${Math.round(t.hours)} h of its own` : `Adds about ${Math.round(t.hours)} h`}
									</small>
									<span>{t.description}</span>
								</div>
								{!t.always_on && (
									<button type="button" className={`journey-cta${t.on ? " is-quiet" : ""}`} disabled={busy !== null} onClick={() => void preview(t.on ? "remove_track" : "add_track", t.track_id, t.name)}>
										{busy === t.track_id ? "…" : t.on ? "Remove" : "Add"}
									</button>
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
									<button type="button" className="journey-cta is-quiet" disabled={busy !== null} onClick={() => void preview("remove_topic", t.topic_id, t.name)}>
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
									<button type="button" className="journey-cta" disabled={busy !== null} onClick={() => void preview("add_topic", t.topic_id, t.name)}>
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
