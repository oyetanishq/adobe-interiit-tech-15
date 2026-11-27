import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router";
import { ChevronLeft, ChevronRight, Map as MapIcon } from "lucide-react";
import { Stat } from "@/components/learn";
import { ChangeList } from "@/components/plan-bits";
import { Chip, ErrorNote, Loading, PageHeader, Panel } from "@/components/ui";
import { fmtDate, fmtDay, hm, learnApi, WEEKDAYS, type HistoryRow, type PlanView } from "@/lib/learn";
import { buttonClass, iconButtonClass } from "@/lib/styles";

const KIND_TONE: Record<string, string> = {
	teaching: "",
	exam: "bg-map-route/10",
	exam_prep: "bg-map-here/10",
	off: "bg-map-ink/5",
};

/** The whole roadmap: settings it was built with, a week-by-week calendar, what was cut, and every version. */
export default function Roadmap() {
	const [view, setView] = useState<PlanView | null>(null);
	const [history, setHistory] = useState<HistoryRow[]>([]);
	const [error, setError] = useState<string | null>(null);
	const [week, setWeek] = useState(0);

	useEffect(() => {
		Promise.all([learnApi.plan(), learnApi.history()])
			.then(([p, h]) => {
				setView(p);
				setHistory(h);
				// open on the week that holds today
				const idx = p.plan.days.findIndex((d) => d.date >= p.today);
				setWeek(Math.max(0, Math.floor(Math.max(0, idx) / 7)));
			})
			.catch((e: Error) => setError(e.message));
	}, []);

	const weeks = useMemo(() => {
		if (!view) return [];
		const out = [];
		for (let i = 0; i < view.plan.days.length; i += 7) out.push(view.plan.days.slice(i, i + 7));
		return out;
	}, [view]);

	if (!view) return <>{error ? <ErrorNote>{error}</ErrorNote> : <Loading />}</>;
	const s = view.summary;
	const set = view.settings;
	const days = weeks[week] ?? [];

	return (
		<>
			<PageHeader
				eyebrow={`Roadmap v${view.version} · ${view.goal.name}`}
				title="Roadmap"
				intro={`Last change: ${view.reason}.`}
				actions={
					<Link to="/roadmap/map" className={`${buttonClass} bg-map-paper`}>
						<MapIcon size={14} /> Open the map
					</Link>
				}
			/>
			<Panel>
				<div className="grid grid-cols-2 gap-4 sm:grid-cols-5">
					<Stat label="Finishes" value={<span className="text-2xl">{fmtDate(s.finish_date)}</span>} tone={s.status === "fits" ? "done" : "route"} hint={s.status === "fits" ? "fits" : `${s.shortfall_hours}h short`} />
					<Stat label="Target" value={<span className="text-2xl">{fmtDate(s.hard_date)}</span>} hint={`${s.slack_hours}h spare`} />
					<Stat label="Goal work" value={`${s.goal_hours}h`} hint={`${s.modules} modules`} />
					<Stat label="Per week" value={hm(set.weekday_minutes.reduce((a, b) => a + b, 0))} hint={set.include_semester ? "shared with courses" : "all for the goal"} />
					<Stat label="Mode" value={<span className="text-2xl">{s.mode === "compress" ? "Trimmed" : "Full"}</span>} hint={`${view.plan.cuts.length} cut`} />
				</div>
				<div className="mt-4 flex flex-wrap gap-1.5 border-t-2 border-dashed border-map-ink/30 pt-3 text-[11px]">
					{WEEKDAYS.map((d, i) => (
						<Chip key={d} tone="plain">
							{d} {hm(set.weekday_minutes[i]) || "0"}
						</Chip>
					))}
					{set.breaks.map((b) => (
						<Chip key={b.from} tone="faint">
							break {fmtDate(b.from)}–{fmtDate(b.to)}
							{b.reason ? ` · ${b.reason}` : ""}
						</Chip>
					))}
					{set.extra_tasks.map((t) => (
						<Chip key={t.id} tone="upcoming">
							{t.title}
						</Chip>
					))}
				</div>
				<p className="mt-2 text-[11px] text-map-muted">To change any of this, ask the buddy in the chat: it shows you a preview first.</p>
			</Panel>

			<Panel
				title={days.length ? `${fmtDay(days[0].date)} – ${fmtDay(days[days.length - 1].date)}` : "Calendar"}
				aside={
					<div className="flex items-center gap-1.5">
						<button type="button" aria-label="Previous week" disabled={week === 0} onClick={() => setWeek(week - 1)} className={`${iconButtonClass} size-7 disabled:opacity-40`}>
							<ChevronLeft size={14} />
						</button>
						<span className="text-[11px] tabular-nums">
							week {week + 1}/{weeks.length}
						</span>
						<button type="button" aria-label="Next week" disabled={week >= weeks.length - 1} onClick={() => setWeek(week + 1)} className={`${iconButtonClass} size-7 disabled:opacity-40`}>
							<ChevronRight size={14} />
						</button>
					</div>
				}
			>
				<div className="grid gap-2 md:grid-cols-7">
					{days.map((d) => (
						<div key={d.date} className={`flex min-w-0 flex-col gap-1 border-2 p-2 ${d.date === view.today ? "border-map-route shadow-[2px_2px_0_var(--color-map-route)]" : "border-map-ink/40"} ${KIND_TONE[d.kind] ?? ""}`}>
							<p className="text-[10px] font-bold uppercase">
								{fmtDay(d.date)}
								<span className="block font-normal text-map-muted normal-case">{d.kind.replace("_", " ")} · {hm(d.minutes.available)}</span>
							</p>
							{d.entries.map((e, i) => (
								<p key={i} className={`border-l-[3px] pl-1.5 text-[10px] leading-snug break-words ${e.done ? "border-map-done line-through" : e.kind === "semester" ? "border-map-ink/30 text-map-muted" : e.kind === "extra" ? "border-map-here" : "border-map-route"}`} title={e.title}>
									{e.title} <span className="text-map-muted">{hm(e.minutes)}</span>
								</p>
							))}
						</div>
					))}
				</div>
			</Panel>

			<div className="grid gap-6 lg:grid-cols-2">
				<Panel title="Versions">
					<ol className="flex flex-col gap-3">
						{history.map((h) => (
							<HistoryItem key={h.version} row={h} current={h.version === view.version} />
						))}
					</ol>
				</Panel>
				<div className="flex flex-col gap-6">
					{view.plan.cuts.length > 0 && (
						<Panel title="Trimmed to fit">
							<ul className="flex flex-col gap-1 text-[11px]">
								{view.plan.cuts.map((c) => (
									<li key={c.title} className="flex justify-between gap-2">
										<span>
											<Chip tone={c.action === "dropped" ? "alert" : "here"}>{c.action}</Chip> {c.title}
										</span>
										<span className="shrink-0 text-map-muted">
											{c.class} · {hm(c.minutes_before)} → {hm(c.minutes_after)}
										</span>
									</li>
								))}
							</ul>
						</Panel>
					)}
					<Panel title="Credit checks">
						<ul className="flex flex-col gap-1 text-[11px]">
							{view.plan.rule_checks.map((r) => (
								<li key={r.term_id} className="flex justify-between">
									<span>{r.term_id}</span>
									<span>
										{r.credits} credits · <span className="text-map-muted">{r.status}</span>
									</span>
								</li>
							))}
						</ul>
					</Panel>
				</div>
			</div>
		</>
	);
}

function HistoryItem({ row, current }: { row: HistoryRow; current: boolean }) {
	const [open, setOpen] = useState(false);
	const changes = (row.changes ?? []).filter((c) => c.change !== "moved");
	return (
		<li className="border-l-[3px] border-map-ink/40 pl-3">
			<p className="text-xs">
				<b>v{row.version}</b> {current && <Chip tone="here">current</Chip>} <span className="text-map-muted">{fmtDate(row.created_at)}</span>
			</p>
			<p className="text-[11px]">{row.reason}</p>
			<p className="text-[11px] text-map-muted">
				finishes {fmtDate(row.summary?.finish_date)} · {hm(row.summary?.goal_minutes ?? 0)} goal work
			</p>
			{changes.length > 0 && (
				<>
					<button type="button" onClick={() => setOpen(!open)} className="mt-1 cursor-pointer text-[11px] underline">
						{open ? "Hide" : "Why it changed"} ({changes.length})
					</button>
					{open && <div className="mt-2"><ChangeList changes={changes} /></div>}
				</>
			)}
		</li>
	);
}
