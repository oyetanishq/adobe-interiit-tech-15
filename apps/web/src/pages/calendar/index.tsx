/**
 * Calendar: the template's `calendar` screen (template/fork-react calendar.js: toolbar, week grid, day agenda,
 * month grid, the routine and weekly cards, the entry dialogs), on our data (docs/fork-redesign, Phase 5).
 *
 * Classes come from the timetable, exams and recess from the academic calendar, events and tasks are the
 * student's own, and sleep is the routine. The roadmap's work is planned by day, not at clock times, so it sits
 * above the hours (week) or in its own list (day) instead of being given a made-up time. Styled by calendar.css.
 */
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { CALENDAR_CHANGED } from "@/components/buddy/use-chat";
import {
	addDays,
	addMonths,
	calendarApi,
	clock,
	format,
	fromTimeField,
	timeField,
	weekdayName,
	weekOf,
	type CalendarDay,
	type CalendarItem,
	type CalendarView,
	type ClassBlock,
	type ItemDraft,
	type RoadmapEntry,
} from "@/lib/calendar";

type View = "day" | "week" | "month";
type Kind = "class" | "sleep" | "event" | "task";
type Block = { key: string; kind: Kind; title: string; start: number; end: number; done?: boolean; item?: CalendarItem; cls?: ClassBlock; morning?: boolean };
type Dialog = { type: "entry"; kind: "event" | "task"; item?: CalendarItem } | { type: "routine" } | { type: "class"; cls: ClassBlock; date: string } | null;

const LEGEND: [string, string][] = [
	["class", "Class"],
	["sleep", "Sleep"],
	["practice", "Roadmap"],
	["task", "Task"],
	["event", "Event"],
	["exam", "Academic"],
];
const DAY_MINUTES = 24 * 60;
const message = (err: unknown, fallback: string) => (err instanceof Error ? err.message : fallback);

function range(view: View, date: string): [string, string] {
	if (view === "month") {
		const first = `${date.slice(0, 7)}-01`;
		const last = addDays(addMonths(first, 1), -1);
		return [weekOf(first)[0], weekOf(last)[6]];
	}
	const week = weekOf(date);
	return [week[0], week[6]];
}

/** The timed things of a day: sleep from the routine, classes, and timed events and tasks */
function blocksOf(day: CalendarDay, routine: CalendarView["routine"]): Block[] {
	const out: Block[] = [];
	const { bedtime, wake } = routine;
	if (bedtime > wake) {
		if (wake > 0) out.push({ key: "sleep-am", kind: "sleep", title: "Sleep", start: 0, end: wake, morning: true });
		out.push({ key: "sleep-pm", kind: "sleep", title: "Sleep", start: bedtime, end: DAY_MINUTES });
	} else out.push({ key: "sleep", kind: "sleep", title: "Sleep", start: bedtime, end: wake });
	day.classes.forEach((c, i) => out.push({ key: `class-${i}`, kind: "class", title: c.title, start: c.start, end: c.end, cls: c }));
	for (const item of day.items) if (!item.all_day && item.start !== null && item.minutes !== null) out.push({ key: `item-${item.id}`, kind: item.kind, title: item.title, start: item.start, end: item.start + item.minutes, done: item.done, item });
	return out.sort((a, b) => a.start - b.start);
}

/** The template's layoutBlocks: overlapping blocks share the column in lanes */
function layout(blocks: Block[]) {
	const min = 30;
	const placed = blocks
		.map((b) => {
			const start = Math.min(b.start, DAY_MINUTES - min);
			return { b, start, end: Math.max(b.end, start + min), lane: 0, lanes: 1 };
		})
		.sort((x, y) => x.start - y.start || y.end - x.end);
	const groups: (typeof placed)[] = [];
	let groupEnd = 0;
	for (const p of placed) {
		if (p.start >= groupEnd) groups.push([]);
		groups[groups.length - 1].push(p);
		groupEnd = Math.max(groupEnd, p.end);
	}
	for (const group of groups) {
		const ends: number[] = [];
		for (const p of group) {
			const free = ends.findIndex((e) => e <= p.start);
			p.lane = free === -1 ? ends.length : free;
			ends[p.lane] = p.end;
		}
		for (const p of group) p.lanes = ends.length;
	}
	return placed;
}

const timeLabel = (b: Block) => `${clock(b.start)} – ${clock(b.end)}`;

export default function CalendarPage() {
	const [params, setParams] = useSearchParams();
	const view: View = (["day", "week", "month"] as const).find((v) => v === params.get("view")) ?? "week";
	const [data, setData] = useState<CalendarView | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [dialog, setDialog] = useState<Dialog>(null);
	const date = params.get("date") ?? data?.today ?? null;
	const navigate = useNavigate();

	const set = (next: { view?: View; date?: string }) => setParams({ view: next.view ?? view, date: next.date ?? date ?? "" }, { replace: true });
	const load = useCallback(
		() =>
			(date ? calendarApi.range(...range(view, date)) : calendarApi.range()).then(
				(next) => {
					setData(next);
					setError(null);
				},
				(err: unknown) => setError(message(err, "Couldn’t load your calendar")),
			),
		[view, date],
	);
	useEffect(() => {
		void load();
	}, [load]);
	// the buddy added an event or task from the chat drawer
	useEffect(() => {
		const onChanged = () => void load();
		window.addEventListener(CALENDAR_CHANGED, onChanged);
		return () => window.removeEventListener(CALENDAR_CHANGED, onChanged);
	}, [load]);

	const byDate = useMemo(() => new Map((data?.days ?? []).map((d) => [d.date, d])), [data]);
	const step = (dir: number) => date && set({ date: view === "month" ? addMonths(date, dir) : addDays(date, dir * (view === "week" ? 7 : 1)) });
	const openRoadmap = (e: RoadmapEntry) => navigate(e.route || "/");
	const openBlock = (b: Block, day: string) => {
		if (b.kind === "sleep") setDialog({ type: "routine" });
		else if (b.kind === "class" && b.cls) setDialog({ type: "class", cls: b.cls, date: day });
		else if (b.item) setDialog({ type: "entry", kind: b.item.kind, item: b.item });
	};
	const tick = async (item: CalendarItem) => {
		try {
			await calendarApi.tick(item.id, !item.done);
			await load();
		} catch (err) {
			setError(message(err, "Couldn’t update the task"));
		}
	};

	const period = !date ? "" : view === "month" ? format(date, { month: "long", year: "numeric" }) : view === "day" ? format(date, { weekday: "long", day: "numeric", month: "long", year: "numeric" }) : weekLabel(date);

	return (
		<div className="fork-container">
			<div className="fork-page calendar-page">
				<header className="view-header calendar-heading">
					<div>
						<h1 className="h1">Calendar</h1>
						<p className="sub">Make room for your roadmap around classes and sleep.</p>
					</div>
					<div className="calendar-actions">
						<button type="button" className="btn ghost" onClick={() => setDialog({ type: "entry", kind: "event" })}>
							+ Event
						</button>
						<button type="button" className="btn" onClick={() => setDialog({ type: "entry", kind: "task" })}>
							+ Task
						</button>
					</div>
				</header>
				{error && (
					<p className="practice-note" role="alert">
						{error}
					</p>
				)}

				<section className="card flush calendar-board" aria-labelledby="calendar-range">
					<div className="calendar-toolbar">
						<div className="calendar-period">
							<h2 id="calendar-range" aria-live="polite">
								{period}
							</h2>
							<div className="calendar-date-controls">
								<button type="button" className="calendar-nav" aria-label={`Previous ${view}`} onClick={() => step(-1)}>
									‹
								</button>
								<button type="button" className="calendar-nav" aria-label={`Next ${view}`} onClick={() => step(1)}>
									›
								</button>
								<button type="button" className="btn secondary sm" onClick={() => data && set({ date: data.today })}>
									Today
								</button>
							</div>
						</div>
						<div className="seg calendar-views" role="group" aria-label="Calendar view">
							{(["day", "week", "month"] as const).map((v) => (
								<button key={v} type="button" className={view === v ? "active" : ""} aria-pressed={view === v} onClick={() => set({ view: v })}>
									{v}
								</button>
							))}
						</div>
					</div>
					{data && date ? (
						view === "week" ? (
							<WeekGrid dates={weekOf(date)} byDate={byDate} data={data} onDay={(d) => set({ view: "day", date: d })} onBlock={openBlock} onTick={tick} onRoadmap={openRoadmap} onItem={(item) => setDialog({ type: "entry", kind: item.kind, item })} />
						) : view === "day" ? (
							<DayAgenda day={byDate.get(date)} data={data} onBlock={openBlock} onTick={tick} onRoadmap={openRoadmap} onItem={(item) => setDialog({ type: "entry", kind: item.kind, item })} />
						) : (
							<MonthGrid date={date} byDate={byDate} today={data.today} onDay={(d) => set({ view: "day", date: d })} onItem={(item) => setDialog({ type: "entry", kind: item.kind, item })} />
						)
					) : (
						<p className="practice-note" style={{ padding: 16 }}>
							Loading your calendar…
						</p>
					)}
					<div className="calendar-board-footer">
						<div className="calendar-legend" aria-label="Calendar categories">
							{LEGEND.map(([kind, label]) => (
								<span key={kind}>
									<i className={`calendar-dot kind-${kind}`} />
									{label}
								</span>
							))}
						</div>
						{view !== "month" && <span className="calendar-task-hint">Use ✓ to finish a task.</span>}
					</div>
				</section>

				{data && (
					<div className="card soft calendar-routine">
						<div className="circle-icon" aria-hidden>
							◷
						</div>
						<div className="calendar-routine-copy">
							<strong>Protected time</strong>
							<span>
								{data.weekly_classes} weekly {data.weekly_classes === 1 ? "class" : "classes"} <span className="calendar-divider">·</span> Sleep {clock(data.routine.bedtime)} – {clock(data.routine.wake)}
							</span>
						</div>
						<div className="calendar-routine-actions">
							<button type="button" className="link" onClick={() => setDialog({ type: "routine" })}>
								Edit routine
							</button>
						</div>
					</div>
				)}
				{data && date && <WeekCard dates={weekOf(date)} byDate={byDate} today={data.today} />}

				{dialog?.type === "entry" && data && date && <EntryDialog kind={dialog.kind} item={dialog.item} date={date} onClose={() => setDialog(null)} onSaved={() => void load()} />}
				{dialog?.type === "routine" && data && <RoutineDialog data={data} classes={(date ? weekOf(date) : []).flatMap((d) => byDate.get(d)?.classes ?? [])} onClose={() => setDialog(null)} onSaved={() => void load()} />}
				{dialog?.type === "class" && <ClassDialog cls={dialog.cls} date={dialog.date} onClose={() => setDialog(null)} />}
			</div>
		</div>
	);
}

function weekLabel(date: string) {
	const [start, end] = [weekOf(date)[0], weekOf(date)[6]];
	const sameMonth = start.slice(0, 7) === end.slice(0, 7);
	const first = sameMonth ? String(Number(start.slice(-2))) : format(start, { day: "numeric", month: "short", ...(start.slice(0, 4) !== end.slice(0, 4) ? { year: "numeric" } : {}) });
	return `${first}–${format(end, { day: "numeric", month: "short", year: "numeric" })}`;
}

type Handlers = { onBlock: (b: Block, day: string) => void; onTick: (item: CalendarItem) => void; onRoadmap: (e: RoadmapEntry) => void; onItem: (item: CalendarItem) => void };

function RoadmapChip({ e, onRoadmap }: { e: RoadmapEntry; onRoadmap: (e: RoadmapEntry) => void }) {
	const name = `${e.title} · ${e.minutes} min${e.done ? " · done" : ""}`;
	return (
		<button type="button" className={`calendar-chip kind-practice ${e.done ? "is-done" : ""}`} title={name} aria-label={name} onClick={() => onRoadmap(e)}>
			{e.title}
		</button>
	);
}

function AllDayChips({ day, onItem }: { day: CalendarDay | undefined; onItem: (item: CalendarItem) => void }) {
	if (!day) return null;
	return (
		<>
			{day.academic.map((a) => (
				<span key={a.title} className="calendar-chip kind-exam" title={a.title}>
					{a.title}
				</span>
			))}
			{day.items
				.filter((i) => i.all_day)
				.map((i) => (
					<button key={i.id} type="button" className="calendar-chip kind-event" title={i.title} onClick={() => onItem(i)}>
						{i.title}
					</button>
				))}
		</>
	);
}

function BlockView({ b, day, style, narrow, onBlock, onTick }: { b: Block; day: string; style: React.CSSProperties; narrow: boolean } & Pick<Handlers, "onBlock" | "onTick">) {
	const short = b.end - b.start < 50 || narrow;
	const name = `${b.title} · ${timeLabel(b)}${b.done ? " · done" : ""}`;
	return (
		<div className={`calendar-block kind-${b.kind} ${short ? "is-short" : ""} ${b.done ? "is-done" : ""} ${b.morning ? "ends-at-wake" : ""}`} style={style}>
			<button type="button" className="calendar-block-title" aria-label={name} title={name} onClick={() => onBlock(b, day)}>
				<span className="calendar-item-title">{b.title}</span>
				<span className="calendar-block-time">{b.morning ? `Until ${clock(b.end)}` : timeLabel(b)}</span>
			</button>
			{b.kind === "task" && b.item && (
				<button type="button" className="calendar-check" aria-pressed={b.done} aria-label={b.done ? `Reopen ${b.title}` : `Mark ${b.title} complete`} title={b.done ? "Reopen" : "Mark complete"} onClick={() => onTick(b.item!)}>
					✓
				</button>
			)}
		</div>
	);
}

function WeekGrid({ dates, byDate, data, onDay, ...h }: { dates: string[]; byDate: Map<string, CalendarDay>; data: CalendarView; onDay: (d: string) => void } & Handlers) {
	const scroll = useRef<HTMLDivElement>(null);
	// open on the hour before waking, as the template does
	useLayoutEffect(() => {
		const el = scroll.current;
		if (!el) return;
		const hour = parseFloat(getComputedStyle(el).getPropertyValue("--calendar-hour")) || 40;
		el.scrollTop = Math.max(0, (Math.floor(data.routine.wake / 60) - 1) * hour);
	}, [data.routine.wake]);
	return (
		<div className="calendar-week-scroll" ref={scroll} tabIndex={0} role="region" aria-label="Week timetable, scroll to see every hour">
			<div className="calendar-week-grid">
				<div className="calendar-week-head">
					<div className="calendar-time-head" aria-hidden>
						Time
					</div>
					{dates.map((d) => {
						const day = byDate.get(d);
						const roadmap = day?.roadmap ?? [];
						return (
							<div key={d} className={`calendar-day-head ${d === data.today ? "is-today" : ""}`}>
								<button type="button" className="calendar-week-date" aria-label={`Open ${format(d, { weekday: "long", day: "numeric", month: "long" })}`} aria-current={d === data.today ? "date" : undefined} onClick={() => onDay(d)}>
									<span>{weekdayName(d)}</span>
									<strong>{Number(d.slice(-2))}</strong>
								</button>
								<AllDayChips day={day} onItem={h.onItem} />
								{roadmap.slice(0, 3).map((e) => (
									<RoadmapChip key={e.id} e={e} onRoadmap={h.onRoadmap} />
								))}
								{roadmap.length > 3 && (
									<button type="button" className="calendar-day-more" onClick={() => onDay(d)}>
										+{roadmap.length - 3} more
									</button>
								)}
							</div>
						);
					})}
				</div>
				<div className="calendar-week-body">
					<div className="calendar-hours" aria-hidden>
						{Array.from({ length: 24 }, (_, hour) => (
							<div key={hour}>{clock(hour * 60).replace(":00", "")}</div>
						))}
					</div>
					{dates.map((d) => {
						const day = byDate.get(d);
						return (
							<div key={d} className={`calendar-day-column ${d === data.today ? "is-today" : ""}`} role="group" aria-label={format(d, { weekday: "long", day: "numeric", month: "long" })}>
								{day &&
									layout(blocksOf(day, data.routine)).map((p) => (
										<BlockView
											key={p.b.key}
											b={p.b}
											day={d}
											narrow={p.lanes > 1}
											onBlock={h.onBlock}
											onTick={h.onTick}
											style={
												{
													"--block-top": `${(p.start / DAY_MINUTES) * 100}%`,
													"--block-height": `${((p.end - p.start) / DAY_MINUTES) * 100}%`,
													"--block-left": `${(p.lane / p.lanes) * 100}%`,
													"--block-width": `${100 / p.lanes}%`,
												} as React.CSSProperties
											}
										/>
									))}
							</div>
						);
					})}
				</div>
			</div>
		</div>
	);
}

function DayAgenda({ day, data, ...h }: { day: CalendarDay | undefined; data: CalendarView } & Handlers) {
	if (!day) return null;
	const blocks = blocksOf(day, data.routine);
	const banners = day.academic.length + day.items.filter((i) => i.all_day).length;
	return (
		<div className="calendar-agenda">
			{banners > 0 && (
				<div className="calendar-day-banners" aria-label="All day">
					<AllDayChips day={day} onItem={h.onItem} />
				</div>
			)}
			{day.roadmap.length > 0 && (
				<>
					<p className="calendar-section-label">Roadmap today</p>
					<ul className="calendar-roadmap-list">
						{day.roadmap.map((e) => (
							<li key={e.id}>
								<RoadmapChip e={e} onRoadmap={h.onRoadmap} />
							</li>
						))}
					</ul>
				</>
			)}
			<ul className="calendar-agenda-list" aria-label="Day schedule">
				{blocks.map((b) => (
					<li key={b.key} className="calendar-agenda-row">
						<div className="calendar-agenda-time">
							<strong>{clock(b.start)}</strong>
							<span>{clock(b.end)}</span>
						</div>
						<div className={`calendar-agenda-item kind-${b.kind} ${b.done ? "is-done" : ""}`}>
							<button type="button" className="calendar-agenda-title" onClick={() => h.onBlock(b, day.date)}>
								<strong className="calendar-item-title">{b.title}</strong>
								<span>{b.kind === "sleep" ? "Protected time" : b.kind === "class" ? `Class · ${b.cls?.kind ?? "lecture"}` : b.kind === "task" ? `Task${b.done ? " · done" : ""}` : "Event"}</span>
							</button>
							{b.kind === "task" && b.item && (
								<button type="button" className="calendar-check" aria-pressed={b.done} aria-label={b.done ? `Reopen ${b.title}` : `Mark ${b.title} complete`} onClick={() => h.onTick(b.item!)}>
									✓
								</button>
							)}
						</div>
					</li>
				))}
			</ul>
		</div>
	);
}

function MonthGrid({ date, byDate, today, onDay, onItem }: { date: string; byDate: Map<string, CalendarDay>; today: string; onDay: (d: string) => void; onItem: (item: CalendarItem) => void }) {
	const month = date.slice(0, 7);
	const [start, end] = range("month", date);
	const cells: string[] = [];
	for (let d = start; d <= end; d = addDays(d, 1)) cells.push(d);
	return (
		<div className="calendar-month" role="group" aria-label="Month at a glance">
			{weekOf(start).map((d) => (
				<div key={d} className="calendar-month-weekday">
					{weekdayName(d)}
				</div>
			))}
			{cells.map((d) => {
				const day = byDate.get(d);
				const classes = day?.classes.length ?? 0;
				const roadmap = day?.roadmap.length ?? 0;
				const chips: ReactNode[] = [
					...(day?.academic ?? []).map((a) => (
						<span key={a.title} className="calendar-chip kind-exam">
							{a.title}
						</span>
					)),
					...(day?.items ?? []).map((i) => (
						<button key={i.id} type="button" className={`calendar-chip kind-${i.kind} ${i.done ? "is-done" : ""}`} onClick={() => onItem(i)}>
							{i.title}
						</button>
					)),
				];
				const kinds = new Set<string>([...(classes ? ["class"] : []), ...(roadmap ? ["practice"] : []), ...(day?.academic.length ? ["exam"] : []), ...(day?.items ?? []).map((i) => i.kind)]);
				const more = Math.max(0, chips.length - 2);
				const summary = [classes && `${classes} ${classes === 1 ? "class" : "classes"}`, roadmap && `${roadmap} roadmap`, more && `+${more} more`].filter(Boolean).join(" · ");
				return (
					<div key={d} className={`calendar-month-cell ${d.startsWith(month) ? "" : "is-outside"} ${d === today ? "is-today" : ""}`}>
						<button type="button" className="calendar-month-day" aria-label={`Open ${format(d, { weekday: "long", day: "numeric", month: "long" })}`} aria-current={d === today ? "date" : undefined} onClick={() => onDay(d)}>
							<span>{Number(d.slice(-2))}</span>
							<span className="calendar-month-dots" aria-hidden>
								{[...kinds].map((k) => (
									<i key={k} className={`calendar-dot kind-${k}`} />
								))}
							</span>
						</button>
						<div className="calendar-month-items">
							{chips.slice(0, 2)}
							{summary && (
								<button type="button" className="calendar-month-more" onClick={() => onDay(d)}>
									{summary}
								</button>
							)}
						</div>
					</div>
				);
			})}
		</div>
	);
}

/** The template's "Weekly practice" card, for the roadmap's work this week */
function WeekCard({ dates, byDate, today }: { dates: string[]; byDate: Map<string, CalendarDay>; today: string }) {
	const entries = dates.flatMap((d) => (byDate.get(d)?.roadmap ?? []).map((e) => ({ ...e, date: d })));
	const planned = entries.reduce((a, e) => a + e.minutes, 0);
	const done = entries.filter((e) => e.done).reduce((a, e) => a + e.minutes, 0);
	const missed = entries.filter((e) => !e.done && e.date < today).length;
	const percent = planned ? Math.min(100, (done / planned) * 100) : 0;
	return (
		<section className="card calendar-practice" aria-labelledby="calendar-practice-heading">
			<div className="calendar-practice-copy">
				<h2 id="calendar-practice-heading">Roadmap this week</h2>
				<p className="calendar-muted">{weekLabel(dates[0])}</p>
			</div>
			<div className="calendar-practice-progress">
				<strong>
					{done} <span>of {planned} min complete</span>
				</strong>
				<div className="calendar-progress" role="progressbar" aria-label="Roadmap work done this week" aria-valuenow={done} aria-valuemin={0} aria-valuemax={planned}>
					<span style={{ width: `${percent}%` }} />
					<span style={{ width: `${100 - percent}%` }} />
				</div>
				<p className="calendar-muted">{planned - done} min still to do</p>
			</div>
			<div className="calendar-practice-actions">
				{missed > 0 && (
					<Link to="/" className="btn secondary sm">
						Reschedule {missed} on your dashboard
					</Link>
				)}
			</div>
		</section>
	);
}

// ---------------------------------------------------------------- dialogs

function Shell({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
	const ref = useRef<HTMLDialogElement>(null);
	useEffect(() => {
		const d = ref.current;
		if (d && !d.open) d.showModal();
	}, []);
	return (
		<dialog ref={ref} className="calendar-dialog" aria-labelledby="calendar-dialog-title" onClose={(e) => e.target === e.currentTarget && onClose()} onClick={(e) => e.target === ref.current && onClose()}>
			<header className="calendar-dialog-header">
				<h2 id="calendar-dialog-title">{title}</h2>
				<button type="button" className="round-btn" aria-label="Close dialog" onClick={onClose}>
					×
				</button>
			</header>
			{children}
		</dialog>
	);
}

/** New or edit an event or task (the template's editEntry, without category, priority or reminders) */
function EntryDialog({ kind, item, date, onClose, onSaved }: { kind: "event" | "task"; item?: CalendarItem; date: string; onClose: () => void; onSaved: () => void }) {
	const isTask = kind === "task";
	const [title, setTitle] = useState(item?.title ?? "");
	const [allDay, setAllDay] = useState(item?.all_day ?? false);
	const [day, setDay] = useState(item?.date ?? date);
	const [start, setStart] = useState(timeField(item?.start ?? 17 * 60));
	const [minutes, setMinutes] = useState(String(item?.minutes ?? (isTask ? 30 : 60)));
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);
	const noun = isTask ? "task" : "event";
	const run = async (action: () => Promise<unknown>) => {
		setBusy(true);
		setError(null);
		try {
			await action();
			onSaved();
			onClose();
		} catch (err) {
			setError(message(err, `Couldn’t save the ${noun}`));
			setBusy(false);
		}
	};
	const draft = (): ItemDraft => ({ kind, title: title.trim(), date: day, all_day: !isTask && allDay, start: !isTask && allDay ? null : fromTimeField(start), minutes: !isTask && allDay ? null : Number(minutes), notes: item?.notes ?? "" });
	return (
		<Shell title={`${item ? "Edit" : "New"} ${noun}`} onClose={onClose}>
			<p className="calendar-dialog-note">{isTask ? "Something to get done in a set slot, like revising a topic; tick it off with ✓ when it’s finished." : "Something that happens at a set time, like a study circle or a fest day; it can last all day."}</p>
			<form
				onSubmit={(e) => {
					e.preventDefault();
					void run(() => (item ? calendarApi.edit(item.id, draft()) : calendarApi.add(draft())));
				}}
			>
				<label className="calendar-field">
					{isTask ? "Task name" : "Event name"}
					<input name="title" maxLength={100} required autoFocus value={title} onChange={(e) => setTitle(e.target.value)} placeholder={isTask ? "e.g. Review interview notes" : "e.g. Study circle"} />
				</label>
				{!isTask && (
					<label className="calendar-checkbox">
						<input type="checkbox" checked={allDay} onChange={(e) => setAllDay(e.target.checked)} />
						All-day event
					</label>
				)}
				<div className="calendar-fields">
					<label className="calendar-field">
						Date <input type="date" required value={day} onChange={(e) => setDay(e.target.value)} />
					</label>
					{(isTask || !allDay) && (
						<>
							<label className="calendar-field">
								Start <input type="time" required value={start} onChange={(e) => setStart(e.target.value)} />
							</label>
							<label className="calendar-field">
								Duration (min) <input type="number" min={5} max={720} required value={minutes} onChange={(e) => setMinutes(e.target.value)} />
							</label>
						</>
					)}
				</div>
				<p className="calendar-form-message" aria-live="polite">
					{error}
				</p>
				<div className="calendar-dialog-actions">
					{item && (
						<>
							<button type="button" className="btn ghost calendar-delete" disabled={busy} onClick={() => void run(() => calendarApi.remove(item.id))}>
								Delete
							</button>
							{isTask && (
								<button type="button" className="btn secondary" disabled={busy} onClick={() => void run(() => calendarApi.tick(item.id, !item.done))}>
									{item.done ? "Reopen task" : "✓ Mark complete"}
								</button>
							)}
						</>
					)}
					<div className="calendar-dialog-save">
						<button type="button" className="btn ghost" onClick={onClose}>
							Cancel
						</button>
						<button type="submit" className="btn" disabled={busy}>
							Save {noun}
						</button>
					</div>
				</div>
			</form>
		</Shell>
	);
}

/** Sleep hours, and this week's classes (from the timetable, so read-only) */
function RoutineDialog({ data, classes, onClose, onSaved }: { data: CalendarView; classes: ClassBlock[]; onClose: () => void; onSaved: () => void }) {
	const [bedtime, setBedtime] = useState(timeField(data.routine.bedtime));
	const [wake, setWake] = useState(timeField(data.routine.wake));
	const [error, setError] = useState<string | null>(null);
	const weekly = [...new Map(classes.map((c) => [`${c.day}${c.start}${c.course_id}`, c])).values()];
	const order = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
	weekly.sort((a, b) => order.indexOf(a.day) - order.indexOf(b.day) || a.start - b.start);
	return (
		<Shell title="Your routine" onClose={onClose}>
			<form
				onSubmit={(e) => {
					e.preventDefault();
					setError(null);
					calendarApi.routine(fromTimeField(bedtime), fromTimeField(wake)).then(
						() => {
							onSaved();
							onClose();
						},
						(err: unknown) => setError(message(err, "Couldn’t save your sleep hours")),
					);
				}}
			>
				<h3 className="calendar-dialog-section">Sleep hours</h3>
				<div className="calendar-sleep-fields">
					<label className="calendar-field">
						Bedtime <input type="time" required value={bedtime} onChange={(e) => setBedtime(e.target.value)} />
					</label>
					<label className="calendar-field">
						Wake time <input type="time" required value={wake} onChange={(e) => setWake(e.target.value)} />
					</label>
					<button type="submit" className="btn secondary">
						Save sleep
					</button>
				</div>
				<p className="calendar-form-message" aria-live="polite">
					{error}
				</p>
			</form>
			<div className="calendar-classes-heading">
				<h3 className="calendar-dialog-section">Weekly classes</h3>
			</div>
			<p className="calendar-dialog-note">From the timetable, for this week. Sleep is shown as protected time; it doesn’t change your roadmap yet.</p>
			<ul className="calendar-class-list">
				{weekly.map((c) => (
					<li key={`${c.day}${c.start}${c.course_id}`}>
						<span className="calendar-class-row">
							<span>
								<strong>{c.title}</strong>
								<small>
									{c.day} · {clock(c.start)} – {clock(c.end)} · {c.kind}
								</small>
							</span>
						</span>
					</li>
				))}
			</ul>
			{!weekly.length && <p className="calendar-muted">No classes this week.</p>}
		</Shell>
	);
}

function ClassDialog({ cls, date, onClose }: { cls: ClassBlock; date: string; onClose: () => void }) {
	return (
		<Shell title={cls.title} onClose={onClose}>
			<div className="calendar-class-facts">
				<p>
					<span>When</span> {format(date, { weekday: "long", day: "numeric", month: "long" })} · {clock(cls.start)} – {clock(cls.end)}
				</p>
				<p>
					<span>Session</span> {cls.kind.charAt(0).toUpperCase() + cls.kind.slice(1)} · {cls.course_id}
				</p>
			</div>
			<p className="calendar-dialog-note">Classes come from the timetable. See the course and its topics in Acads.</p>
			<div className="calendar-dialog-actions">
				<div className="calendar-dialog-save">
					<Link to="/acads" className="btn">
						Open Acads ↗
					</Link>
				</div>
			</div>
		</Shell>
	);
}

