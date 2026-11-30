/**
 * Calendar: the template's `calendar` screen (template/fork-react calendar.js: toolbar, week grid, day agenda,
 * month grid, the routine and weekly cards, the entry dialogs), on our data (docs/fork-redesign, Phase 5).
 *
 * Classes come from the timetable, exams and recess from the academic calendar, events and tasks are the
 * student's own. The week grid shows timed entries and links to each day's roadmap. The day agenda
 * includes protected sleep time and the full roadmap list. Styled by calendar.css.
 */
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { MessageCircle } from "lucide-react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { classDoneKey, eventDoneKey, loadCalendarDone, toggleCalendarDone } from "@/lib/calendar-done";
import { dashboardApi } from "@/lib/dashboard";
import { buildSkillTintMap, calendarVars, CLASS_TINT, skillKeyForCalendarTask, skillKeyForRoadmap } from "@/lib/task-colors";
import { toast } from "@/lib/toast";
import { useAuthStore } from "@/store/auth";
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
type Block = { key: string; colorKey?: string; kind: Kind; title: string; start: number; end: number; done?: boolean; item?: CalendarItem; cls?: ClassBlock };
type Dialog = { type: "entry"; kind: "event" | "task"; item?: CalendarItem } | { type: "routine" } | { type: "class"; cls: ClassBlock; date: string } | null;

const LEGEND: [string, string][] = [
	["class", "Class"],
	["practice", "Roadmap"],
	["task", "Task"],
	["event", "Event"],
	["exam", "Academic"],
];
const DAY_MINUTES = 24 * 60;
const message = (err: unknown, fallback: string) => (err instanceof Error ? err.message : fallback);

type ColorMap = Map<string, CSSProperties>;

function itemColorKey(item: CalendarItem): string {
	return item.kind === "event" ? "__event__" : skillKeyForCalendarTask(item);
}

function buildCalendarColorMap(days: CalendarDay[]): ColorMap {
	const skillKeys: string[] = [];
	for (const day of days) {
		for (const entry of day.roadmap) skillKeys.push(skillKeyForRoadmap(entry));
		for (const item of day.items) if (item.kind === "task") skillKeys.push(skillKeyForCalendarTask(item));
	}
	const bySkill = buildSkillTintMap(skillKeys);
	const out: ColorMap = new Map();
	for (const [k, tint] of bySkill) out.set(k, calendarVars(tint));
	return out;
}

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
function blocksOf(day: CalendarDay, doneSet: Set<string>, routine?: CalendarView["routine"]): Block[] {
	const out: Block[] = [];
	if (routine) {
		const { bedtime, wake } = routine;
		if (bedtime > wake) {
			if (wake > 0) out.push({ key: "sleep-am", kind: "sleep", title: "Sleep", start: 0, end: wake });
			out.push({ key: "sleep-pm", kind: "sleep", title: "Sleep", start: bedtime, end: DAY_MINUTES });
		} else out.push({ key: "sleep", kind: "sleep", title: "Sleep", start: bedtime, end: wake });
	}
	day.classes.forEach((c, i) =>
		out.push({
			key: `class-${i}`,
			colorKey: "__class__",
			kind: "class",
			title: c.title,
			start: c.start,
			end: c.end,
			done: doneSet.has(classDoneKey(day.date, c)),
			cls: c,
		}),
	);
	for (const item of day.items) {
		if (!item.all_day && item.start !== null && item.minutes !== null) {
			out.push({
				key: `item-${item.id}`,
				colorKey: itemColorKey(item),
				kind: item.kind,
				title: item.title,
				start: item.start,
				end: item.start + item.minutes,
				done: item.kind === "task" ? item.done : doneSet.has(eventDoneKey(item.id)),
				item,
			});
		}
	}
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
	const userId = useAuthStore((s) => s.user?.id);
	const [params, setParams] = useSearchParams();
	const view: View = (["day", "week", "month"] as const).find((v) => v === params.get("view")) ?? "week";
	const [data, setData] = useState<CalendarView | null>(null);
	const [doneSet, setDoneSet] = useState<Set<string>>(() => loadCalendarDone(userId));
	const [error, setError] = useState<string | null>(null);
	const [dialog, setDialog] = useState<Dialog>(null);
	const selectedDate = params.get("date") || null;
	const date = selectedDate ?? data?.today ?? null;
	// The default server response already contains the current week.
	const rangeDate = view === "month" ? date : selectedDate;
	const navigate = useNavigate();

	useEffect(() => {
		setDoneSet(loadCalendarDone(userId));
	}, [userId]);

	const set = (next: { view?: View; date?: string }) => setParams({ view: next.view ?? view, date: next.date ?? date ?? "" }, { replace: true });
	const load = useCallback(
		() =>
			(rangeDate ? calendarApi.range(...range(view, rangeDate)) : calendarApi.range()).then(
				(next) => {
					setData(next);
					setError(null);
				},
				(err: unknown) => setError(message(err, "Couldn’t load your calendar")),
			),
		[view, rangeDate],
	);
	useEffect(() => {
		void load();
		const sync = () => {
			setDoneSet(loadCalendarDone(userId));
			void load();
		};
		window.addEventListener("plan-changed", sync);
		window.addEventListener("calendar-changed", sync);
		return () => {
			window.removeEventListener("plan-changed", sync);
			window.removeEventListener("calendar-changed", sync);
		};
	}, [load, userId]);

	const byDate = useMemo(() => new Map((data?.days ?? []).map((d) => [d.date, d])), [data]);
	const colorMap = useMemo(() => buildCalendarColorMap(data?.days ?? []), [data]);
	const step = (dir: number) => date && set({ date: view === "month" ? addMonths(date, dir) : addDays(date, dir * (view === "week" ? 7 : 1)) });
	const openRoadmap = (e: RoadmapEntry) => navigate(e.route || "/");
	const openBlock = (b: Block, day: string) => {
		if (b.kind === "sleep") setDialog({ type: "routine" });
		else if (b.kind === "class" && b.cls) setDialog({ type: "class", cls: b.cls, date: day });
		else if (b.item) setDialog({ type: "entry", kind: b.item.kind, item: b.item });
	};
	const tick = async (item: CalendarItem) => {
		if (item.kind === "event") {
			const { next, done } = toggleCalendarDone(userId, eventDoneKey(item.id));
			setDoneSet(next);
			window.dispatchEvent(new Event("calendar-changed"));
			toast(done ? "Event marked complete." : "Event reopened.");
			return;
		}
		try {
			await calendarApi.tick(item.id, !item.done);
			await load();
			window.dispatchEvent(new Event("calendar-changed"));
			toast(!item.done ? "Task completed." : "Task reopened.");
		} catch (err) {
			setError(message(err, "Couldn’t update the task"));
		}
	};
	const toggleClassDone = (day: string, cls: ClassBlock) => {
		const { next, done } = toggleCalendarDone(userId, classDoneKey(day, cls));
		setDoneSet(next);
		window.dispatchEvent(new Event("calendar-changed"));
		toast(done ? `${cls.title} marked complete.` : `${cls.title} reopened.`);
	};
	const toggleBlock = (b: Block, day: string) => {
		if (b.kind === "class" && b.cls) toggleClassDone(day, b.cls);
		else if (b.item) void tick(b.item);
	};
	const completeRoadmap = async (e: RoadmapEntry) => {
		if (e.done && e.kind === "semester") {
			try {
				await dashboardApi.outcome(e.id, "upcoming");
				await load();
				window.dispatchEvent(new Event("plan-changed"));
				window.dispatchEvent(new Event("calendar-changed"));
				toast("Activity reopened.");
			} catch (err) {
				setError(message(err, "Couldn’t reopen the activity"));
			}
			return;
		}
		if (e.done) return;
		if (e.kind === "extra") {
			navigate(e.route || "/");
			return;
		}
		if (e.check) {
			navigate(`/?check=${encodeURIComponent(e.id)}`);
			return;
		}
		try {
			await dashboardApi.outcome(e.id, "done");
			await load();
			window.dispatchEvent(new Event("plan-changed"));
			window.dispatchEvent(new Event("calendar-changed"));
			toast("Activity completed.");
		} catch (err) {
			setError(message(err, "Couldn’t complete the activity"));
		}
	};

	const period = !date ? "" : view === "month" ? format(date, { month: "long", year: "numeric" }) : view === "day" ? format(date, { weekday: "long", day: "numeric", month: "long", year: "numeric" }) : weekLabel(date);

	return (
		<div className="fork-container">
			<div className="fork-page calendar-page">
				<img className="calendar-cover" src="/fork/calendar-night.webp" alt="" width={2172} height={724} decoding="async" />
				<header className="view-header calendar-heading">
					<h1 className="h1">Calendar</h1>
					<div className="calendar-actions">
						<button className="btn calendar-buddy" type="button" aria-haspopup="dialog" aria-controls="buddy-drawer" onClick={() => window.dispatchEvent(new Event("calendar-open-buddy"))}>
							<MessageCircle size={16} aria-hidden /> Plan with Buddy
						</button>
						<button type="button" className="btn ghost" onClick={() => setDialog({ type: "entry", kind: "event" })}>
							+ Event
						</button>
						<button type="button" className="btn secondary" onClick={() => setDialog({ type: "entry", kind: "task" })}>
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
							<div className="calendar-date-controls">
								<button type="button" className="btn secondary sm" onClick={() => data && set({ date: data.today })}>
									Today
								</button>
								<button type="button" className="calendar-nav" aria-label={`Previous ${view}`} onClick={() => step(-1)}>
									‹
								</button>
								<button type="button" className="calendar-nav" aria-label={`Next ${view}`} onClick={() => step(1)}>
									›
								</button>
							</div>
							<h2 id="calendar-range" aria-live="polite">
								{period || "Schedule"}
							</h2>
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
							<WeekGrid
								dates={weekOf(date)}
								byDate={byDate}
								doneSet={doneSet}
								colorMap={colorMap}
								today={data.today}
								wake={data.routine.wake}
								onDay={(d) => set({ view: "day", date: d })}
								onBlock={openBlock}
								onToggleBlock={toggleBlock}
								onTick={tick}
								onRoadmap={openRoadmap}
								onCompleteRoadmap={completeRoadmap}
								onItem={(item) => setDialog({ type: "entry", kind: item.kind, item })}
							/>
						) : view === "day" ? (
							<DayAgenda
								day={byDate.get(date)}
								data={data}
								doneSet={doneSet}
								colorMap={colorMap}
								onBlock={openBlock}
								onToggleBlock={toggleBlock}
								onTick={tick}
								onRoadmap={openRoadmap}
								onCompleteRoadmap={completeRoadmap}
								onItem={(item) => setDialog({ type: "entry", kind: item.kind, item })}
							/>
						) : (
							<MonthGrid
								date={date}
								byDate={byDate}
								doneSet={doneSet}
								colorMap={colorMap}
								today={data.today}
								onDay={(d) => set({ view: "day", date: d })}
								onItem={(item) => setDialog({ type: "entry", kind: item.kind, item })}
								onClass={(cls, d) => setDialog({ type: "class", cls, date: d })}
								onToggleClass={toggleClassDone}
								onTick={tick}
								onRoadmap={openRoadmap}
								onCompleteRoadmap={completeRoadmap}
							/>
						)
					) : (
						<p className="practice-note" style={{ padding: 16 }}>
							Loading your calendar…
						</p>
					)}
					{view === "month" && (
						<div className="calendar-legend" aria-label="Calendar categories">
							{LEGEND.map(([kind, label]) => (
								<span key={kind}>
									<i className={`calendar-dot kind-${kind}`} />
									{label}
								</span>
							))}
						</div>
					)}
				</section>

				<details className="calendar-week-details"><summary>Routine and weekly progress</summary>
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
				</details>

				{dialog?.type === "entry" && data && date && <EntryDialog kind={dialog.kind} item={dialog.item} date={date} onClose={() => setDialog(null)} onSaved={() => { void load(); window.dispatchEvent(new Event("calendar-changed")); }} />}
				{dialog?.type === "routine" && data && <RoutineDialog data={data} classes={(date ? weekOf(date) : []).flatMap((d) => byDate.get(d)?.classes ?? [])} onClose={() => setDialog(null)} onSaved={() => { void load(); window.dispatchEvent(new Event("calendar-changed")); }} />}
				{dialog?.type === "class" && (
					<ClassDialog
						cls={dialog.cls}
						date={dialog.date}
						done={doneSet.has(classDoneKey(dialog.date, dialog.cls))}
						onToggle={() => toggleClassDone(dialog.date, dialog.cls)}
						onClose={() => setDialog(null)}
					/>
				)}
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

type Handlers = {
	onBlock: (b: Block, day: string) => void;
	onToggleBlock: (b: Block, day: string) => void;
	onTick: (item: CalendarItem) => void;
	onRoadmap: (e: RoadmapEntry) => void;
	onCompleteRoadmap: (e: RoadmapEntry) => void;
	onItem: (item: CalendarItem) => void;
};

function RoadmapChip({ e, style, onRoadmap, onComplete }: { e: RoadmapEntry; style?: CSSProperties; onRoadmap: (e: RoadmapEntry) => void; onComplete: (e: RoadmapEntry) => void }) {
	const name = `${e.title} · ${e.minutes} min${e.done ? " · done" : ""}`;
	const reopenable = e.done && e.kind === "semester";
	const actionTitle = e.done
		? reopenable
			? "Reopen"
			: "Completed"
		: e.kind === "extra"
			? "Start test to complete"
			: e.check
				? "Take short check to complete"
				: "Mark complete";
	return (
		<div className={`calendar-roadmap-row kind-practice${e.done ? " is-done" : ""}`} style={style}>
			<button type="button" className={`calendar-chip kind-practice ${e.done ? "is-done" : ""}`} title={name} aria-label={name} onClick={() => onRoadmap(e)}>
				<span>{e.title}</span>
				<small>{e.category} · {e.minutes} min</small>
			</button>
			<button
				type="button"
				className="calendar-check"
				disabled={e.done && !reopenable}
				aria-pressed={e.done}
				aria-label={`${actionTitle}: ${e.title}`}
				title={actionTitle}
				onClick={() => onComplete(e)}
			>
				✓
			</button>
		</div>
	);
}

function allDayChips(day: CalendarDay | undefined, doneSet: Set<string>, colorMap: ColorMap, onItem: Handlers["onItem"]) {
	if (!day) return [];
	return [
		...day.academic.map((a) => (
			<span key={a.title} className="calendar-chip kind-exam" title={a.title}>{a.title}</span>
		)),
		...day.items.filter((i) => i.all_day).map((i) => {
			const done = i.kind === "task" ? i.done : doneSet.has(eventDoneKey(i.id));
			return (
				<button key={i.id} type="button" className={`calendar-chip kind-${i.kind}${done ? " is-done" : ""}`} style={colorMap.get(itemColorKey(i))} title={i.title} onClick={() => onItem(i)}>
					{i.title}
				</button>
			);
		}),
	];
}

function BlockView({ b, day, style, narrow, onBlock, onToggleBlock }: { b: Block; day: string; style: CSSProperties; narrow: boolean } & Pick<Handlers, "onBlock" | "onToggleBlock">) {
	const short = b.end - b.start < 50 || narrow;
	const name = `${b.title} · ${timeLabel(b)}${b.done ? " · done" : ""}`;
	const canComplete = b.kind !== "sleep";
	return (
		<div className={`calendar-block kind-${b.kind} ${short ? "is-short" : ""} ${b.done ? "is-done" : ""}`} style={style}>
			<button type="button" className="calendar-block-title" aria-label={name} title={name} onClick={() => onBlock(b, day)}>
				<span className="calendar-item-title">{b.title}</span>
				<span className="calendar-block-time">{clock(b.start)}</span>
			</button>
			{canComplete && (
				<button
					type="button"
					className="calendar-check"
					aria-pressed={Boolean(b.done)}
					aria-label={b.done ? `Reopen ${b.title}` : `Mark ${b.title} complete`}
					title={b.done ? "Reopen" : "Mark complete"}
					onClick={() => onToggleBlock(b, day)}
				>
					✓
				</button>
			)}
		</div>
	);
}

function WeekGrid({ dates, byDate, doneSet, colorMap, today, wake, onDay, ...h }: {
	dates: string[];
	byDate: Map<string, CalendarDay>;
	doneSet: Set<string>;
	colorMap: ColorMap;
	today: string;
	wake: number;
	onDay: (d: string) => void;
} & Handlers) {
	const scroll = useRef<HTMLDivElement>(null);
	const columns = dates.map((date) => {
		const day = byDate.get(date);
		return { date, timed: day ? blocksOf(day, doneSet) : [], chips: allDayChips(day, doneSet, colorMap, h.onItem), roadmap: day?.roadmap ?? [] };
	});
	const firstStart = Math.min(wake, ...columns.flatMap(({ timed }) => timed.map(({ start }) => start)));
	const firstHour = Math.floor(firstStart / 60);

	// Start in the morning while keeping the whole day available by scrolling.
	useLayoutEffect(() => {
		const el = scroll.current;
		const hour = el?.querySelector(".calendar-hours > div")?.getBoundingClientRect().height;
		if (el && hour) el.scrollTop = firstHour * hour;
	}, [firstHour]);

	return (
		<div className="calendar-week-scroll" ref={scroll} tabIndex={0} role="region" aria-label="Week timetable, scroll to see every day and hour">
			<div className="calendar-week-grid">
				<div className="calendar-week-head">
					<div className="calendar-time-head" aria-hidden />
					{columns.map(({ date: d, chips, roadmap }) => {
						const label = format(d, { weekday: "long", day: "numeric", month: "long" });
						const shownRoadmap = roadmap.slice(0, 2);
						const hiddenRoadmap = Math.max(0, roadmap.length - shownRoadmap.length);
						const moreChips = Math.max(0, chips.length - 1);
						const moreCount = hiddenRoadmap + moreChips;
						const summary = moreCount > 0 ? `+${moreCount} more` : "";
						return (
							<div key={d} className="calendar-day-head">
								<button type="button" className="calendar-week-date" aria-label={`Open ${label}`} aria-current={d === today ? "date" : undefined} onClick={() => onDay(d)}>
									<span>{weekdayName(d)}</span>
									<strong>{Number(d.slice(-2))}</strong>
								</button>
								{chips[0]}
								{shownRoadmap.length > 0 && (
									<div className="calendar-week-roadmap">
										{shownRoadmap.map((e, idx) => {
											const reopenable = e.done && e.kind === "semester";
											return (
												<div key={`${e.id}-${idx}`} className={`calendar-month-chip kind-practice${e.done ? " is-done" : ""}`} style={colorMap.get(skillKeyForRoadmap(e))}>
													<button type="button" className="calendar-month-chip-title" title={`${e.title} · ${e.minutes} min`} onClick={() => h.onRoadmap(e)}>
														{e.title}
													</button>
													<button
														type="button"
														className="calendar-check"
														disabled={e.done && !reopenable}
														aria-pressed={e.done}
														aria-label={e.done ? (reopenable ? `Reopen ${e.title}` : `${e.title} completed`) : `Complete ${e.title}`}
														title={e.done ? (reopenable ? "Reopen" : "Completed") : e.kind === "extra" ? "Start test" : e.check ? "Take short check" : "Mark complete"}
														onClick={() => h.onCompleteRoadmap(e)}
													>
														✓
													</button>
												</div>
											);
										})}
									</div>
								)}
								{summary && (
									<button type="button" className="calendar-day-more" aria-label={`${label}: ${summary}`} onClick={() => onDay(d)} title={summary}>
										{summary}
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
					{columns.map(({ date: d, timed }) => (
						<div key={d} className={`calendar-day-column ${d === today ? "is-today" : ""}`} role="group" aria-label={format(d, { weekday: "long", day: "numeric", month: "long" })}>
							{layout(timed).map((p) => {
								const tint = p.b.colorKey ? colorMap.get(p.b.colorKey) ?? {} : {};
								return (
									<BlockView
										key={p.b.key}
										b={p.b}
										day={d}
										narrow={p.lanes > 1}
										onBlock={h.onBlock}
										onToggleBlock={h.onToggleBlock}
										style={{
											...tint,
											"--block-top": `${(p.start / DAY_MINUTES) * 100}%`,
											"--block-height": `${((p.end - p.start) / DAY_MINUTES) * 100}%`,
											"--block-left": `${(p.lane / p.lanes) * 100}%`,
											"--block-width": `${100 / p.lanes}%`,
										} as CSSProperties}
									/>
								);
							})}
						</div>
					))}
				</div>
			</div>
		</div>
	);
}

function DayAgenda({ day, data, doneSet, colorMap, ...h }: { day: CalendarDay | undefined; data: CalendarView; doneSet: Set<string>; colorMap: ColorMap } & Handlers) {
	if (!day) return null;
	const blocks = blocksOf(day, doneSet, data.routine);
	const banners = allDayChips(day, doneSet, colorMap, h.onItem);
	return (
		<div className="calendar-agenda">
			{banners.length > 0 && (
				<div className="calendar-day-banners" aria-label="All day">
					{banners}
				</div>
			)}
			{day.roadmap.length > 0 && (
				<>
					<p className="calendar-section-label">Roadmap today</p>
					<ul className="calendar-roadmap-list">
						{day.roadmap.map((e) => (
							<li key={e.id}>
								<RoadmapChip e={e} style={colorMap.get(skillKeyForRoadmap(e)) ?? calendarVars(CLASS_TINT)} onRoadmap={h.onRoadmap} onComplete={h.onCompleteRoadmap} />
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
						<div
							className={`calendar-agenda-item kind-${b.kind} ${b.done ? "is-done" : ""}`}
							style={b.colorKey ? colorMap.get(b.colorKey) : undefined}
						>
							<button type="button" className="calendar-agenda-title" onClick={() => h.onBlock(b, day.date)}>
								<strong className="calendar-item-title">{b.title}</strong>
								<span>
									{b.kind === "sleep"
										? "Protected time"
										: b.kind === "class"
											? `Class · ${b.cls?.kind ?? "lecture"}${b.done ? " · done" : ""}`
											: b.kind === "task"
												? `Task${b.done ? " · done" : ""}`
												: `Event${b.done ? " · done" : ""}`}
								</span>
							</button>
							{b.kind !== "sleep" && (
								<button
									type="button"
									className="calendar-check"
									aria-pressed={Boolean(b.done)}
									aria-label={b.done ? `Reopen ${b.title}` : `Mark ${b.title} complete`}
									title={b.done ? "Reopen" : "Mark complete"}
									onClick={() => h.onToggleBlock(b, day.date)}
								>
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

function MonthGrid({
	date,
	byDate,
	doneSet,
	colorMap,
	today,
	onDay,
	onItem,
	onClass,
	onToggleClass,
	onTick,
	onRoadmap,
	onCompleteRoadmap,
}: {
	date: string;
	byDate: Map<string, CalendarDay>;
	doneSet: Set<string>;
	colorMap: ColorMap;
	today: string;
	onDay: (d: string) => void;
	onItem: (item: CalendarItem) => void;
	onClass: (cls: ClassBlock, d: string) => void;
	onToggleClass: (d: string, cls: ClassBlock) => void;
	onTick: (item: CalendarItem) => void;
	onRoadmap: (e: RoadmapEntry) => void;
	onCompleteRoadmap: (e: RoadmapEntry) => void;
}) {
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
				const classes = day?.classes ?? [];
				const roadmap = day?.roadmap ?? [];
				const items = day?.items ?? [];
				const academic = day?.academic ?? [];

				const entries: ReactNode[] = [
					...academic.map((a) => (
						<span key={`ac-${a.title}`} className="calendar-chip kind-exam">
							{a.title}
						</span>
					)),
					...items.map((i) => {
						const done = i.kind === "task" ? i.done : doneSet.has(eventDoneKey(i.id));
						return (
							<div key={`item-${i.id}`} className={`calendar-month-chip kind-${i.kind}${done ? " is-done" : ""}`} style={colorMap.get(itemColorKey(i))}>
								<button type="button" className="calendar-month-chip-title" title={i.title} onClick={() => onItem(i)}>
									{i.title}
								</button>
								<button
									type="button"
									className="calendar-check"
									aria-pressed={done}
									aria-label={done ? `Reopen ${i.title}` : `Mark ${i.title} complete`}
									title={done ? "Reopen" : "Mark complete"}
									onClick={() => onTick(i)}
								>
									✓
								</button>
							</div>
						);
					}),
					...classes.map((c, idx) => {
						const done = doneSet.has(classDoneKey(d, c));
						return (
							<div key={`cls-${c.course_id}-${c.start}-${idx}`} className={`calendar-month-chip kind-class${done ? " is-done" : ""}`} style={colorMap.get("__class__")}>
								<button type="button" className="calendar-month-chip-title" title={`${c.title} · ${clock(c.start)}`} onClick={() => onClass(c, d)}>
									{c.title}
								</button>
								<button
									type="button"
									className="calendar-check"
									aria-pressed={done}
									aria-label={done ? `Reopen ${c.title}` : `Mark ${c.title} complete`}
									title={done ? "Reopen" : "Mark complete"}
									onClick={() => onToggleClass(d, c)}
								>
									✓
								</button>
							</div>
						);
					}),
					...roadmap.map((e, idx) => {
						const reopenable = e.done && e.kind === "semester";
						return (
							<div key={`rm-${e.id}-${idx}`} className={`calendar-month-chip kind-practice${e.done ? " is-done" : ""}`} style={colorMap.get(skillKeyForRoadmap(e))}>
								<button type="button" className="calendar-month-chip-title" title={`${e.title} · ${e.minutes} min`} onClick={() => onRoadmap(e)}>
									{e.title}
								</button>
								<button
									type="button"
									className="calendar-check"
									disabled={e.done && !reopenable}
									aria-pressed={e.done}
									aria-label={e.done ? (reopenable ? `Reopen ${e.title}` : `${e.title} completed`) : `Complete ${e.title}`}
									title={e.done ? (reopenable ? "Reopen" : "Completed") : e.kind === "extra" ? "Start test" : e.check ? "Take short check" : "Mark complete"}
									onClick={() => onCompleteRoadmap(e)}
								>
									✓
								</button>
							</div>
						);
					}),
				];

				const kinds = new Set<string>([...(classes.length ? ["class"] : []), ...(roadmap.length ? ["practice"] : []), ...(academic.length ? ["exam"] : []), ...items.map((i) => i.kind)]);
				const visible = entries.slice(0, 3);
				const remaining = entries.length - visible.length;
				const summary = remaining > 0 ? `+${remaining} more` : "";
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
							{visible}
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

function ClassDialog({ cls, date, done, onToggle, onClose }: { cls: ClassBlock; date: string; done: boolean; onToggle: () => void; onClose: () => void }) {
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
			<p className="calendar-dialog-note">Classes come from your timetable.</p>
			<div className="calendar-dialog-actions">
				<button type="button" className="btn secondary" onClick={() => { onToggle(); onClose(); }}>
					{done ? "Reopen class" : "✓ Mark complete"}
				</button>
				<div className="calendar-dialog-save">
					<button type="button" className="btn ghost" onClick={onClose}>
						Close
					</button>
				</div>
			</div>
		</Shell>
	);
}

