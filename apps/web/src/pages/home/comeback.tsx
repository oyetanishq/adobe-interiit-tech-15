/**
 * Home's "welcome back" card (strategy B19, api/comeback.py): shown after a few days without activity. An
 * optional question about what got in the way (always skippable, never guessed) and one small first step, sized
 * from how the student finishes short tasks. No count of missed work: if earlier work is still open, it links to
 * the existing reschedule preview, where nothing changes until the student picks an option.
 */
import { useEffect, useState } from "react";
import { request } from "@/lib/api";
import type { DashboardView } from "@/lib/dashboard";
import { toast } from "@/lib/toast";
import type { Mode } from "./panels";
import { DashButton, DashLink, Icon } from "./parts";

type Reason = "busy" | "content" | "navigation" | "other";

export interface Comeback {
	since: string;
	days: number;
	answered: boolean;
	reason: Reason | null;
	reasons: { id: Reason; label: string }[];
	tip: string;
	start: { minutes: number; fallback: boolean; entry_id: string | null; title: string | null; route: string };
	can_reschedule: boolean;
}

const base = "/api/me/dashboard/comeback";
const comebackApi = {
	get: () => request<{ comeback: Comeback | null }>(base),
	answer: (body: { reason?: Reason | null; close?: boolean }) => request<{ comeback: Comeback | null }>(base, { method: "POST", body }),
};

export function ComebackCard({ view, open }: { view: DashboardView; open: (m: Mode) => void }) {
	const [card, setCard] = useState<Comeback | null>(null);
	const [busy, setBusy] = useState(false);

	// reloaded with the day and with finished work: the demo clock or new activity can start or end a return
	const finished = view.activities.filter((a) => a.status === "done" || a.status === "verified").length + view.streak.learning;
	useEffect(() => {
		let live = true;
		comebackApi.get().then(
			(r) => live && setCard(r.comeback),
			() => live && setCard(null),
		);
		return () => {
			live = false;
		};
	}, [view.today, view.version, finished]);

	if (!card) return null;

	const answer = async (body: { reason?: Reason | null; close?: boolean }) => {
		setBusy(true);
		try {
			setCard((await comebackApi.answer(body)).comeback);
		} catch (e) {
			toast(e instanceof Error ? e.message : "That didn’t save. Try again.");
		} finally {
			setBusy(false);
		}
	};

	const { start } = card;
	const today = start.entry_id ? view.activities.find((a) => a.id === start.entry_id) : undefined;
	const step = start.title ? `${start.minutes} minutes on “${start.title}”` : `${start.minutes} minutes in My Journey`;
	return (
		<section className="dash-band dash-plan-band dash-band-closable dash-comeback" aria-labelledby="dash-comeback-title" style={{ marginBottom: 14 }}>
			<button type="button" className="dash-band-close" aria-label="Close the welcome back card" title="Close" disabled={busy} onClick={() => void answer({ close: true })}>
				<Icon name="close" size={13} />
			</button>
			<span className="dash-band-icon">
				<Icon name="sprout" size={21} />
			</span>
			<div>
				<h2 id="dash-comeback-title">Welcome back. Good to see you.</h2>
				<p>
					A small first step: {step}. That’s enough for today if it’s all you have. {card.answered ? card.tip : ""}
				</p>
				{!card.answered && (
					<>
						<p>If you’d like to say, what got in the way? It helps Kibo suggest the right kind of start.</p>
						<div className="dash-actions" role="group" aria-label="What got in the way (optional)" style={{ marginTop: 8 }}>
							{card.reasons.map((r) => (
								<DashButton key={r.id} kind="chip" disabled={busy} onClick={() => void answer({ reason: r.id })}>
									{r.label}
								</DashButton>
							))}
							<DashButton kind="chip" disabled={busy} onClick={() => void answer({ reason: null })}>
								Skip
							</DashButton>
						</div>
					</>
				)}
			</div>
			<div className="dash-actions">
				{today ? (
					<DashButton kind="secondary" arrow="arrow" onClick={() => open({ mode: "task", id: today.id })}>
						Start {start.minutes} min
					</DashButton>
				) : (
					<DashLink to={start.route || "/journey"} kind="secondary" arrow="arrow">
						Start {start.minutes} min
					</DashLink>
				)}
				{card.can_reschedule && (
					<DashButton arrow="time" onClick={() => open({ mode: "schedule" })}>
						Spread out earlier work
					</DashButton>
				)}
			</div>
		</section>
	);
}
