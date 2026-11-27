import { useEffect, useState } from "react";
import { Link } from "react-router";
import { CalendarClock, Check, FastForward, PlayCircle, RotateCcw } from "lucide-react";
import { Stat } from "@/components/learn";
import { ChangeList, ProposalCard } from "@/components/plan-bits";
import { Chip, ErrorNote, Loading, PageHeader, Panel } from "@/components/ui";
import { fmtDate, fmtDay, hm, learnApi, type PlanDay, type PlanEntry, type ReplanView, type TodayView, type UpdatePreview, type Proposal, type Suggestion } from "@/lib/learn";
import { buttonClass, linkClass, primaryButtonClass } from "@/lib/styles";
import { useAuthStore } from "@/store/auth";

/** Student home: today's work, anything missed, and whether new results change the roadmap. */
export default function Home() {
	const user = useAuthStore((s) => s.user);
	const [today, setToday] = useState<TodayView | null>(null);
	const [update, setUpdate] = useState<UpdatePreview | null>(null);
	const [replan, setReplan] = useState<ReplanView | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [busy, setBusy] = useState(false);
	const [tick, setTick] = useState(0); // bump to reload

	useEffect(() => {
		let live = true;
		(async () => {
			const t = await learnApi.today();
			const u = await learnApi.updatePreview();
			const r = t.missed_count ? await learnApi.replanOptions() : null;
			if (!live) return;
			setToday(t);
			setUpdate(u);
			setReplan(r);
			setError(null);
		})().catch((e: Error) => live && setError(e.message));
		return () => {
			live = false;
		};
	}, [tick]);

	useEffect(() => {
		const reload = () => setTick((t) => t + 1);
		window.addEventListener("plan-changed", reload);
		return () => window.removeEventListener("plan-changed", reload);
	}, []);

	const act = async (fn: () => Promise<unknown>) => {
		setBusy(true);
		try {
			await fn();
			setTick((t) => t + 1);
		} catch (e) {
			setError(e instanceof Error ? e.message : "That didn't work");
		} finally {
			setBusy(false);
		}
	};

	if (!today) return <>{error ? <ErrorNote>{error}</ErrorNote> : <Loading />}</>;
	const s = today.summary;

	return (
		<>
			<PageHeader
				eyebrow={`${fmtDay(today.today)} · roadmap v${today.version}`}
				title={<>Hi, {user?.name.split(" ")[0]}</>}
				actions={
					<div className="flex flex-col items-end gap-1.5">
						<span className="text-[10px] font-bold uppercase tracking-wider text-map-muted">Demo clock</span>
						<div className="flex gap-1.5">
							<button type="button" disabled={busy} onClick={() => void act(() => learnApi.advanceClock(1))} className={`${buttonClass} bg-map-paper`} title="Simulate the next day">
								<FastForward size={14} /> Next day
							</button>
							<button type="button" disabled={busy} onClick={() => void act(() => learnApi.advanceClock(7))} className={`${buttonClass} bg-map-paper`}>
								+7
							</button>
							<button type="button" disabled={busy} onClick={() => void act(() => learnApi.resetClock())} className={`${buttonClass} bg-map-paper`} title="Back to the start date">
								<RotateCcw size={14} />
							</button>
						</div>
					</div>
				}
			/>
			{error && <ErrorNote>{error}</ErrorNote>}

			<Panel>
				<div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
					<Stat label="On track?" value={s.status === "fits" ? "Yes" : "At risk"} tone={s.status === "fits" ? "done" : "route"} hint={s.status === "fits" ? `${s.slack_hours}h spare` : `short by ${s.shortfall_hours}h`} />
					<Stat label="Finishes" value={<span className="text-2xl">{fmtDate(s.finish_date)}</span>} hint={`target ${fmtDate(s.hard_date)}`} />
					<Stat label="Goal work left" value={`${s.goal_hours}h`} hint={`${s.modules} modules`} />
					<Stat label="Mode" value={<span className="text-2xl">{s.mode === "compress" ? "Trimmed" : "Full"}</span>} hint={s.cuts ? `${s.cuts} modules cut` : "nothing cut"} />
				</div>
			</Panel>

			{replan && today.missed_count > 0 && <MissedPanel view={replan} count={today.missed_count} busy={busy} onPick={(o) => void act(() => learnApi.replan(o))} />}
			{update?.changed && <UpdatePanel update={update} busy={busy} onApply={() => void act(() => learnApi.applyUpdate())} />}

			<PracticeSuggestions tick={tick} />

			<div className="grid gap-6 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
				<Panel title={`Today · ${fmtDay(today.today)}`} aside={today.day && <span className="text-[11px] text-map-muted">{hm(today.day.minutes.available)} planned · {today.day.kind}</span>}>
					{today.day ? <DayEntries day={today.day} busy={busy} onDone={(e) => void act(() => (e.block_id ? learnApi.courseBlock(e.block_id, !e.done) : learnApi.done(doneBody(e))))} /> : <p className="text-xs text-map-muted">Nothing planned today. Enjoy the break, or practise something on the Practice page.</p>}
				</Panel>
				<Panel title="Coming up" aside={<Link to="/roadmap" className={linkClass}>Full roadmap</Link>}>
					<div className="flex flex-col gap-4">
						{today.upcoming.map((d) => (
							<div key={d.date}>
								<p className="text-[11px] font-bold uppercase">
									{fmtDay(d.date)} <span className="font-normal text-map-muted">· {d.kind}</span>
								</p>
								<ul className="mt-1 flex flex-col gap-0.5 text-xs">
									{d.entries.map((e, i) => (
										<li key={i} className={`flex justify-between gap-2 ${e.kind === "semester" ? "text-map-muted" : ""}`}>
											<span className="min-w-0 truncate">{e.title}</span>
											<span className="shrink-0">{hm(e.minutes)}</span>
										</li>
									))}
								</ul>
							</div>
						))}
						{today.upcoming.length === 0 && <p className="text-xs text-map-muted">Nothing else planned: you're at the end of the roadmap.</p>}
					</div>
				</Panel>
			</div>
		</>
	);
}

function doneBody(e: PlanEntry) {
	if (e.task_id) return { task_id: e.task_id };
	return { module_id: e.module_id ?? e.modules?.[0], spent_minutes: e.minutes };
}

function DayEntries({ day, busy, onDone }: { day: PlanDay; busy: boolean; onDone: (e: PlanEntry) => void }) {
	return (
		<ul className="flex flex-col gap-2">
			{day.entries.map((e, i) => (
				<li key={i} className={`flex items-center gap-3 border-2 px-3 py-2 ${e.done ? "border-map-done/50 bg-map-done/10" : e.kind === "semester" ? "border-dashed border-map-ink/30" : "border-map-ink"}`}>
					<div className="min-w-0 flex-1">
						<p className={`text-[13px] ${e.done ? "line-through decoration-2" : ""} ${e.kind === "semester" ? "text-map-muted" : "font-bold"}`}>
							{e.title}
							{e.part && <span className="font-normal text-map-muted"> · part {e.part}</span>}
						</p>
						<p className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[11px] text-map-muted">
							<span>{hm(e.minutes)}</span>
							{e.kind === "semester" && <Chip tone="faint">course</Chip>}
							{e.kind === "extra" && <Chip tone="upcoming">test</Chip>}
							{e.kind === "one_shot" && <Chip tone="faint">quick version</Chip>}
							{e.class && <Chip tone={e.class === "MUST" ? "alert" : "plain"}>{e.class}</Chip>}
						</p>
					</div>
					{e.kind === "extra" && e.task_id && e.topic_id && !e.done && (
						<Link to={`/practice/quiz/${encodeURIComponent(e.topic_id)}?task=${encodeURIComponent(e.task_id)}`} className={`${buttonClass} bg-map-could`}>
							<PlayCircle size={14} /> Start
						</Link>
					)}
					{e.kind !== "semester" && e.kind !== "extra" && e.topic_id && !e.done && (
						<Link to={`/practice/${encodeURIComponent(e.topic_id)}`} className={linkClass} title="Practise this topic">
							<span className="text-[11px]">practise</span>
						</Link>
					)}
					{e.kind === "semester" && e.block_id && (
						<button type="button" disabled={busy} onClick={() => onDone(e)} className={`${buttonClass} ${e.done ? "bg-map-done/15" : "bg-map-paper"}`} title={e.done ? "Mark as not done" : "Mark this self-study block as done"}>
							<Check size={14} /> {e.done ? "Undo" : "Done"}
						</button>
					)}
					{e.kind !== "semester" && e.kind !== "extra" && !e.done && (
						<button type="button" disabled={busy} onClick={() => onDone(e)} className={`${buttonClass} bg-map-paper`} title="Mark as done">
							<Check size={14} /> Done
						</button>
					)}
					{e.done && e.kind !== "semester" && <Chip tone="done">done</Chip>}
				</li>
			))}
		</ul>
	);
}

function MissedPanel({ view, count, busy, onPick }: { view: ReplanView; count: number; busy: boolean; onPick: (o: "shift" | "compress") => void }) {
	return (
		<Panel title={<span className="flex items-center gap-2"><CalendarClock size={14} /> {count} planned items were missed</span>}>
			<p className="text-xs leading-relaxed">No problem: pick how to catch up. Nothing changes until you choose.</p>
			<div className="mt-3 grid gap-3 sm:grid-cols-2">
				<Choice
					title="Shift"
					offered={view.shift.offered}
					text={view.shift.offered ? `Keep all the work and finish on ${fmtDate(view.shift.finish_date)}.` : `Not possible: ${view.shift.why_not}.`}
					onPick={() => onPick("shift")}
					busy={busy}
				/>
				<Choice
					title="Compress"
					offered={view.compress.offered}
					text={
						view.compress.offered
							? `Finish on ${fmtDate(view.compress.finish_date)}${view.compress.keeps_previous_finish_date ? " as before" : ""}: ${view.compress.shortened ?? 0} optional modules shortened, ${view.compress.dropped ?? 0} dropped. Must-haves untouched.`
							: `Not possible: ${view.compress.why_not ?? "even the must-have work doesn't fit"}.`
					}
					onPick={() => onPick("compress")}
					busy={busy}
				/>
			</div>
			{view.other_options && (
				<p className="mt-3 text-[11px] text-map-muted">
					Other ways to fit everything: {view.other_options.more_minutes_per_day ? `${hm(view.other_options.more_minutes_per_day)} more a day` : null}
					{view.other_options.more_minutes_per_day && view.other_options.later_date ? ", or " : null}
					{view.other_options.later_date ? `a target date of ${fmtDate(view.other_options.later_date)}` : null}. Ask the buddy to set it up.
				</p>
			)}
		</Panel>
	);
}

function Choice({ title, text, offered, onPick, busy }: { title: string; text: string; offered: boolean; onPick: () => void; busy: boolean }) {
	return (
		<div className={`flex flex-col gap-2 border-2 p-3 ${offered ? "border-map-ink" : "border-dashed border-map-ink/40 text-map-muted"}`}>
			<p className="text-xs font-bold uppercase">{title}</p>
			<p className="flex-1 text-[11px] leading-relaxed">{text}</p>
			{offered && (
				<button type="button" disabled={busy} onClick={onPick} className={primaryButtonClass}>
					Choose {title.toLowerCase()}
				</button>
			)}
		</div>
	);
}

function UpdatePanel({ update, busy, onApply }: { update: UpdatePreview; busy: boolean; onApply: () => void }) {
	const [open, setOpen] = useState(false);
	return (
		<Panel title="Your recent results change your roadmap">
			<p className="text-xs leading-relaxed">
				{update.new_scores ? `${update.new_scores} new test result${update.new_scores > 1 ? "s" : ""} since this version. ` : "Your record or progress changed since this version. "}
				With them, the roadmap finishes on <b>{fmtDate(update.proposed.finish_date)}</b> instead of {fmtDate(update.current.finish_date)}, with {update.proposed.goal_hours}h of goal work ({update.current.goal_hours}h now).
			</p>
			<div className="mt-3 flex flex-wrap gap-2">
				<button type="button" onClick={() => setOpen(!open)} className={buttonClass}>
					{open ? "Hide" : "See"} the {update.changes.length} changes
				</button>
				<button type="button" disabled={busy} onClick={onApply} className={primaryButtonClass}>
					Update my roadmap
				</button>
			</div>
			{open && <div className="mt-3"><ChangeList changes={update.changes} /></div>}
		</Panel>
	);
}

/** Optional practice on this term's course topics: ranked by nearest exam, weakest topic and staleness. */
function PracticeSuggestions({ tick }: { tick: number }) {
	const [items, setItems] = useState<Suggestion[]>([]);
	const [proposals, setProposals] = useState<Record<string, Proposal>>({});
	const [error, setError] = useState<string | null>(null);

	useEffect(() => {
		let live = true;
		learnApi
			.suggestions(2)
			.then((s) => live && setItems(s.enabled ? s.items : []))
			.catch(() => live && setItems([]));
		return () => {
			live = false;
		};
	}, [tick]);

	if (!items.length) return null;
	const add = async (topic: string) => {
		setError(null);
		try {
			const p = await learnApi.addTestToPlan(topic);
			setProposals((ps) => ({ ...ps, [topic]: p }));
		} catch (e) {
			setError(e instanceof Error ? e.message : "Could not prepare it");
		}
	};
	return (
		<Panel title="Optional practice for your courses" aside={<Link to="/roadmap/map" className={linkClass}>See the semester island</Link>}>
			<p className="mb-3 text-[11px] text-map-muted">Not scheduled, so it doesn't take time from your plan. Results count as evidence.</p>
			<ul className="grid gap-3 md:grid-cols-2">
				{items.map((s) => (
					<li key={s.topic_id} className="flex flex-col gap-2 border-2 border-dashed border-map-ink/50 p-3">
						<p className="text-[10px] font-bold uppercase tracking-wider text-map-route">{s.course}</p>
						<p className="text-[13px] font-bold">{s.topic}</p>
						<p className="text-[11px] text-map-muted">{s.why}</p>
						<div className="mt-auto flex flex-wrap gap-2">
							<Link to={`/practice/quiz/${encodeURIComponent(s.topic_id)}?count=${s.questions}`} className={`${buttonClass} bg-map-could`}>
								<PlayCircle size={14} /> {s.questions} questions · ~{s.minutes} min
							</Link>
							{!proposals[s.topic_id] && (
								<button type="button" onClick={() => void add(s.topic_id)} className={`${buttonClass} bg-map-paper`}>
									Add to my plan
								</button>
							)}
						</div>
						{proposals[s.topic_id] && <ProposalCard proposal={proposals[s.topic_id]} />}
					</li>
				))}
			</ul>
			{error && <p className="mt-2 text-xs font-bold text-map-route">{error}</p>}
		</Panel>
	);
}
