import { useState } from "react";
import { Chip, type ChipTone } from "@/components/ui";
import { fmtDate, hm, learnApi, type Change, type Proposal } from "@/lib/learn";
import { buttonClass, primaryButtonClass } from "@/lib/styles";

const CHANGE_TONE: Record<string, ChipTone> = {
	added: "upcoming",
	skipped: "done",
	dropped: "alert",
	shortened: "here",
	restored: "done",
	retimed: "plain",
	moved: "faint",
};

/** What changed between two roadmap versions, each line with its reason. */
export function ChangeList({ changes, limit = 25 }: { changes: Change[]; limit?: number }) {
	if (!changes.length) return <p className="text-[11px] text-map-muted">Only dates moved.</p>;
	return (
		<ul className="flex flex-col gap-1.5">
			{changes.slice(0, limit).map((c) => (
				<li key={`${c.module_id}-${c.change}`} className="grid grid-cols-[5.5rem_minmax(0,1fr)] items-start gap-2 text-[11px]">
					<Chip tone={CHANGE_TONE[c.change] ?? "plain"} className="text-center">
						{c.change}
					</Chip>
					<span>
						<b>{c.title}</b> <span className="text-map-muted">· {c.reason}</span>
					</span>
				</li>
			))}
			{changes.length > limit && <li className="text-[11px] text-map-muted">…and {changes.length - limit} more</li>}
		</ul>
	);
}

const STATUS_TONE: Record<Proposal["status"], ChipTone> = { pending: "here", accepted: "done", rejected: "faint", stale: "faint", impossible: "alert" };

/** A change the buddy proposed: the exact preview, and the student's accept or reject. */
export function ProposalCard({ proposal, onDecided }: { proposal: Proposal; onDecided?: (p: Proposal) => void }) {
	const [p, setP] = useState(proposal);
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);
	const [open, setOpen] = useState(false);

	const decide = async (accept: boolean) => {
		setBusy(true);
		setError(null);
		try {
			const res = await learnApi.decide(p.id, accept);
			const next = { ...p, status: res.status as Proposal["status"] };
			setP(next);
			onDecided?.(next);
			// pages showing the roadmap reload when a change is accepted
			if (accept) window.dispatchEvent(new Event("plan-changed"));
		} catch (e) {
			setError(e instanceof Error ? e.message : "Could not save your decision");
			if (e instanceof Error && /changed since|no longer passes/.test(e.message)) setP({ ...p, status: "stale" });
		} finally {
			setBusy(false);
		}
	};

	const delta = p.before.finish_date && p.after.finish_date ? Math.round((Date.parse(p.after.finish_date) - Date.parse(p.before.finish_date)) / 86400000) : 0;
	return (
		<div className={`border-[3px] bg-map-paper p-3 text-xs ${p.status === "impossible" ? "border-map-route" : "border-map-ink"} shadow-[3px_3px_0_var(--color-map-ink)]`}>
			<div className="flex items-start justify-between gap-2">
				<p className="font-bold uppercase leading-snug">{p.label}</p>
				<Chip tone={STATUS_TONE[p.status]}>{p.status === "pending" ? "preview" : p.status === "impossible" ? "not possible" : p.status}</Chip>
			</div>
			{p.note && <p className="mt-2 text-map-route">{p.note}</p>}
			<dl className="mt-2 grid grid-cols-3 gap-2 text-[11px]">
				<div>
					<dt className="text-map-muted">Finish</dt>
					<dd className="font-bold">
						{fmtDate(p.after.finish_date)} {delta !== 0 && <span className={delta > 0 ? "text-map-route" : "text-map-done"}>({delta > 0 ? "+" : ""}{delta}d)</span>}
					</dd>
				</div>
				<div>
					<dt className="text-map-muted">Goal work</dt>
					<dd className="font-bold">
						{p.after.goal_hours}h <span className="font-normal text-map-muted">was {p.before.goal_hours}h</span>
					</dd>
				</div>
				<div>
					<dt className="text-map-muted">Fits by {fmtDate(p.after.hard_date)}?</dt>
					<dd className={`font-bold ${p.after.status === "fits" ? "text-map-done" : "text-map-route"}`}>{p.after.status === "fits" ? `yes, ${p.after.slack_hours}h spare` : `no, ${p.after.shortfall_hours}h short`}</dd>
				</div>
			</dl>
			{p.alternatives && (
				<ul className="mt-2 list-disc pl-4 text-[11px]">
					{p.alternatives.fit_options?.more_minutes_per_day && <li>{hm(p.alternatives.fit_options.more_minutes_per_day)} more study a day would make it fit</li>}
					{p.alternatives.fit_options?.later_date && <li>or a target date of {fmtDate(p.alternatives.fit_options.later_date)}</li>}
					{p.alternatives.compress &&
						(p.alternatives.compress.status === "fits" ? (
							<li>
								or trim optional work: {p.alternatives.compress.dropped} modules dropped, {p.alternatives.compress.shortened} shortened, finishing {fmtDate(p.alternatives.compress.finish_date)}
							</li>
						) : (
							<li>trimming optional work isn't enough: the must-have topics alone don't fit</li>
						))}
				</ul>
			)}
			{(p.changes?.length ?? 0) > 0 && (
				<button type="button" onClick={() => setOpen(!open)} className="mt-2 cursor-pointer text-[11px] underline">
					{open ? "Hide" : "Show"} {p.changes.length} changes{p.moved ? ` (+${p.moved} only moved)` : ""}
				</button>
			)}
			{open && <div className="mt-2"><ChangeList changes={p.changes} /></div>}
			{error && <p className="mt-2 font-bold text-map-route">{error}</p>}
			{p.status === "pending" && (
				<div className="mt-3 flex gap-2">
					<button type="button" disabled={busy} onClick={() => void decide(true)} className={primaryButtonClass}>
						Accept
					</button>
					<button type="button" disabled={busy} onClick={() => void decide(false)} className={buttonClass}>
						Reject
					</button>
				</div>
			)}
		</div>
	);
}
