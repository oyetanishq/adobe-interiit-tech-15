import { useEffect, useRef, useState, type CSSProperties, type KeyboardEvent, type PointerEvent } from "react";
import { Actions, CalmButton, CalmDialog, Choice, Heading, Note } from "@/components/calm";
import { fmtDate, learnApi, type DatePreview } from "@/lib/learn";
import { MAX_DAY_MINUTES, shortDayNote } from "@/lib/short-days";
import { Frame } from "./parts";
import type { ScreenProps } from "./types";

const HOURS = [5, 7, 10];
/** The most a week can hold when no day may go past MAX_DAY_MINUTES: weekends take two shares of nine when they count double */
const customMax = (weekends: boolean) => Math.floor((MAX_DAY_MINUTES / 60) * (weekends ? 9 / 2 : 7));
/** learner_settings' column default (migration 0007): 25 hours, none of the choices here, so a new student starts on the middle one */
const DB_DEFAULT = [180, 180, 180, 180, 180, 300, 300];
const WEEKDAY = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

/** "1 h 30 min", "45 min" (template `minutes`). */
function minutes(value: number): string {
	return value < 60 ? `${value} min` : `${Math.floor(value / 60)} h${value % 60 ? ` ${value % 60} min` : ""}`;
}

/** Spread a weekly total over Mon..Sun in 5-minute steps that add up exactly; weekends count double if asked. */
function spread(hours: number, weekends: boolean): number[] {
	const weights = weekends ? [1, 1, 1, 1, 1, 2, 2] : [1, 1, 1, 1, 1, 1, 1];
	const sum = weights.reduce((a, b) => a + b, 0);
	const steps = Math.round((hours * 60) / 5);
	const out = weights.map((w) => Math.floor((steps * w) / sum));
	// the leftover 5-minute steps go to the heavier days first, then Monday onwards
	const order = weekends ? [5, 6, 0, 1, 2, 3, 4] : [0, 1, 2, 3, 4, 5, 6];
	for (let left = steps - out.reduce((a, b) => a + b, 0), k = 0; left > 0; left--, k = (k + 1) % 7) out[order[k]] += 1;
	return out.map((x) => x * 5);
}

function sameAs(a: number[], b: number[]): boolean {
	return a.every((m, i) => m === b[i]);
}

/** A local date as YYYY-MM-DD (toISOString would give the UTC date: the day before, east of Greenwich). */
function isoDay(d: Date): string {
	return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

/** This week, Monday to Sunday (the week today is in), as dates and Mon..Sun indexes into weekday_minutes. */
function nextDays(today: string): { iso: string; label: string; index: number }[] {
	const start = new Date(`${today}T00:00:00`);
	start.setDate(start.getDate() - ((start.getDay() + 6) % 7));
	return Array.from({ length: 7 }, (_, i) => {
		const d = new Date(start);
		d.setDate(start.getDate() + i);
		return { iso: isoDay(d), label: WEEKDAY[d.getDay()], index: i };
	});
}

export function WeekSetup({ state, go, back, setError }: ScreenProps) {
	const [mins, setMins] = useState<number[]>(() =>
		!state.settings.hard_date && sameAs(state.settings.weekday_minutes, DB_DEFAULT) ? spread(HOURS[1], true) : state.settings.weekday_minutes,
	);
	// Semester courses start out of the roadmap; a student who already built a plan keeps the choice they made
	const [include, setInclude] = useState(state.settings.hard_date ? state.settings.include_semester : false);
	const [editing, setEditing] = useState(false);
	const [date, setDateRaw] = useState(state.settings.hard_date ?? state.date_presets[1]?.date ?? state.date_presets[0]?.date ?? "");
	const [preview, setPreview] = useState<DatePreview | null>(null);
	const [checking, setChecking] = useState(false);
	const [choice, setChoice] = useState<"full" | "compress" | "minutes" | null>(null);

	const week = mins.reduce((a, b) => a + b, 0);
	const weekends = mins[5] > mins[0] && mins[6] > mins[0];
	const preset = HOURS.find((h) => sameAs(spread(h, weekends), mins));
	// Custom: any other weekly total, typed in (kept open once chosen, even if it lands on a preset)
	const [custom, setCustom] = useState(preset === undefined && week > 0);
	const [customText, setCustomText] = useState(preset === undefined && week > 0 ? String(Math.round((week / 60) * 2) / 2) : "");
	const setCustomHours = (text: string) => {
		setCustomText(text);
		const h = Number(text);
		if (Number.isFinite(h) && h >= 1 && h <= customMax(weekends)) setMins(spread(Math.round(h * 2) / 2, weekends));
	};
	// one day's time from its bar: keeps the weekly total and the custom box in step
	const setDay = (index: number, value: number) => {
		const next = mins.map((m, i) => (i === index ? value : m));
		setMins(next);
		if (custom) setCustomText(String(Math.round((next.reduce((a, b) => a + b, 0) / 60) * 4) / 4));
	};
	const setDate = (d: string) => {
		setDateRaw(d);
		setChoice(null);
	};

	// The fit check reads the saved week, so save it first, then ask whether the goal fits by the date
	useEffect(() => {
		if (!date || week === 0) return;
		let live = true;
		const t = setTimeout(async () => {
			setChecking(true);
			try {
				await learnApi.saveSettings({ weekday_minutes: mins, include_semester: include });
				const p = await learnApi.previewDate(date);
				if (!live) return;
				setPreview(p);
				setChoice(p.full.status === "fits" ? "full" : null);
			} catch (e) {
				if (live) setError(e instanceof Error ? e.message : "Couldn’t check the date");
			} finally {
				if (live) setChecking(false);
			}
		}, 450);
		return () => {
			live = false;
			clearTimeout(t);
		};
	}, [date, mins, include, week, setError]);

	const fits = preview?.full.status === "fits";
	// more time a day only while every day stays within what a day can hold (the API refuses more)
	const more = preview?.fit_options?.more_minutes_per_day ?? null;
	const extra = more !== null && Math.max(...mins) + more <= MAX_DAY_MINUTES ? more : null;
	const build = () => {
		if (!choice) return;
		const weekday_minutes = choice === "minutes" && extra ? mins.map((m) => m + extra) : mins;
		void go("plan-build", { weekday_minutes, include_semester: include, hard_date: date, mode: choice === "compress" ? "compress" : "full" });
	};
	const term = state.term;

	return (
		<Frame
			screen="week-setup"
			back={back}
			actions={
				<Actions>
					<CalmButton disabled={!choice || checking || week === 0} onClick={build}>
						Build my first week
					</CalmButton>
				</Actions>
			}
		>
			<Heading id="week-setup" title="Find a pace that fits your week." intro="How much time can you realistically give outside classes and other commitments?" />
			<div className="cw-time-grid" role="group" aria-label="Weekly hours">
				{HOURS.map((h) => (
					<button
						key={h}
						type="button"
						aria-pressed={!custom && preset === h}
						onClick={() => {
							setCustom(false);
							setMins(spread(h, weekends));
						}}
					>
						<strong>{h}</strong>
						<span>hours</span>
					</button>
				))}
				{custom ? (
					<label className="cw-time-custom">
						<input
							type="number"
							inputMode="decimal"
							min={1}
							max={customMax(weekends)}
							step={0.5}
							value={customText}
							autoFocus
							aria-label="Your own weekly hours"
							onChange={(e) => setCustomHours(e.target.value)}
						/>
						<span>hours</span>
					</label>
				) : (
					<button
						type="button"
						aria-pressed={false}
						onClick={() => {
							setCustom(true);
							setCustomText(String(Math.round((week / 60) * 2) / 2 || ""));
						}}
					>
						<strong>Custom</strong>
						<span>your own</span>
					</button>
				)}
			</div>
			<div className="cw-plan-controls">
				<label className="cw-visually-hidden" htmlFor="cw-spread">
					How to spread your hours
				</label>
				<select id="cw-spread" value={weekends ? "weekends" : "even"} onChange={(e) => setMins(spread(week / 60, e.target.value === "weekends"))}>
					<option value="even">A little each day</option>
					<option value="weekends">More time on weekends</option>
				</select>
				{term && (
					<label className="cw-check-label">
						<input type="checkbox" checked={include} onChange={(e) => setInclude(e.target.checked)} /> Plan this semester’s courses too
					</label>
				)}
			</div>
			<WeekPaper today={state.today} mins={mins} onChange={setDay} />
			{shortDayNote(mins, include && !!term) && <p className="cw-muted">{shortDayNote(mins, include && !!term)}</p>}
			{include && term && (
				<p className="cw-muted">
					{term.courses.length} courses this semester share this time, and exam weeks go to them.
				</p>
			)}
			<div className="cw-quick-links">
				<CalmButton kind="text" onClick={() => setEditing(true)}>
					Edit days
				</CalmButton>
			</div>

			<h2>Ready by</h2>
			<div className="cw-plan-controls">
				<label className="cw-visually-hidden" htmlFor="cw-due">
					Target date
				</label>
				<input id="cw-due" type="date" value={date} min={state.today} onChange={(e) => setDate(e.target.value)} />
				{state.date_presets.map((p) => (
					<CalmButton key={p.date} kind="secondary" arrow={false} aria-pressed={date === p.date} onClick={() => setDate(p.date)}>
						{p.label}
					</CalmButton>
				))}
			</div>
			{checking ? (
				<p className="cw-muted">Checking whether it fits…</p>
			) : (
				preview &&
				(fits ? (
					<Note icon="calendar">
						<strong>It fits.</strong> {preview.full.goal_hours} hours of goal work, done by {fmtDate(preview.full.finish_date)}, with {preview.full.slack_hours} hours to spare before {fmtDate(date)}.
					</Note>
				) : (
					<>
						<Note icon="brokenBridge">
							<strong>Not everything fits yet.</strong> Your goal needs about {preview.full.goal_hours} hours; by {fmtDate(date)} you’re about {preview.full.shortfall_hours} hours short. Choose one:
						</Note>
						<div className="cw-choice-list" role="group" aria-label="How to make it fit">
							{extra !== null && <Choice icon="clock" label={`Add ${minutes(extra)} a day`} description="Keeps your date and all the work." pressed={choice === "minutes"} onClick={() => setChoice("minutes")} />}
							{preview.fit_options?.later_date && <Choice icon="calendar" label={`Move the date to ${fmtDate(preview.fit_options.later_date)}`} description="The earliest date where everything fits." pressed={false} onClick={() => setDate(preview.fit_options!.later_date!)} />}
							{preview.compress?.status === "fits" && (
								<Choice
									icon="stones"
									label="Keep the date, trim optional work"
									description={`Every must-have stays. ${preview.compress.dropped} optional modules dropped and ${preview.compress.shortened} shortened.`}
									pressed={choice === "compress"}
									onClick={() => setChoice("compress")}
								/>
							)}
						</div>
					</>
				))
			)}

			<CalmDialog open={editing} onClose={() => setEditing(false)} title="Time for each day">
				<DayTargets
					mins={mins}
					onSave={(m) => {
						setMins(m);
						setEditing(false);
					}}
				/>
			</CalmDialog>
		</Frame>
	);
}

/** This week's total and its seven bars (the onboarding week screen, and Profile's "Time for each day") */
export function WeekPaper({ today, mins, onChange }: { today: string; mins: number[]; onChange: (index: number, minutes: number) => void }) {
	const days = nextDays(today);
	return (
		<div className="cw-week-paper">
			<div>
				<strong>{minutes(mins.reduce((a, b) => a + b, 0))} scheduled</strong>
				<small>
					{fmtDate(days[0].iso)} – {fmtDate(days[6].iso)}
				</small>
			</div>
			<DayBars days={days} mins={mins} onChange={onChange} />
			<p className="cw-day-bars-hint">Drag a bar up or down to set each day.</p>
		</div>
	);
}

const STEP = 15; // minutes per notch
const TOP = 6 * 60; // the bars' full height, unless a day already has more

/** The week as seven bars, each a vertical slider: drag it (or use the arrow keys) to set that day's time. */
export function DayBars({ days, mins, onChange }: { days: { iso: string; label: string; index: number }[]; mins: number[]; onChange: (index: number, minutes: number) => void }) {
	const top = Math.max(TOP, Math.ceil(Math.max(...mins) / 60) * 60);
	const dragging = useRef<number | null>(null);
	const valueAt = (track: HTMLElement, y: number) => {
		const box = track.getBoundingClientRect();
		const share = Math.min(1, Math.max(0, (box.bottom - y) / box.height));
		return Math.round((share * top) / STEP) * STEP;
	};
	const down = (index: number) => (e: PointerEvent<HTMLDivElement>) => {
		e.preventDefault();
		e.currentTarget.setPointerCapture(e.pointerId);
		e.currentTarget.focus();
		dragging.current = index;
		onChange(index, valueAt(e.currentTarget, e.clientY));
	};
	const move = (index: number) => (e: PointerEvent<HTMLDivElement>) => {
		if (dragging.current === index) onChange(index, valueAt(e.currentTarget, e.clientY));
	};
	const key = (index: number) => (e: KeyboardEvent<HTMLDivElement>) => {
		const by: Record<string, number> = { ArrowUp: STEP, ArrowRight: STEP, ArrowDown: -STEP, ArrowLeft: -STEP, PageUp: 60, PageDown: -60 };
		const now = mins[index];
		const next = e.key === "Home" ? 0 : e.key === "End" ? top : e.key in by ? now + by[e.key] : null;
		if (next === null) return;
		e.preventDefault();
		onChange(index, Math.min(top, Math.max(0, next)));
	};
	return (
		<div className="cw-week-chart cw-day-bars" role="group" aria-label="Time for each day">
			{days.map((d) => (
				<div key={d.iso}>
					<span>{d.label}</span>
					<div
						className="cw-week-track"
						role="slider"
						tabIndex={0}
						aria-label={`${d.label} study time`}
						aria-orientation="vertical"
						aria-valuemin={0}
						aria-valuemax={top}
						aria-valuenow={mins[d.index]}
						aria-valuetext={mins[d.index] ? minutes(mins[d.index]) : "Free"}
						onPointerDown={down(d.index)}
						onPointerMove={move(d.index)}
						onPointerUp={() => (dragging.current = null)}
						onPointerCancel={() => (dragging.current = null)}
						onKeyDown={key(d.index)}
					>
						<i style={{ "--cw-calendar-size": `${Math.min(100, (mins[d.index] / top) * 100)}%` } as CSSProperties} />
					</div>
					<strong>{mins[d.index] ? minutes(mins[d.index]) : "Free"}</strong>
				</div>
			))}
		</div>
	);
}

/** Minutes per day (template `day-targets` form). */
export function DayTargets({ mins, onSave }: { mins: number[]; onSave: (m: number[]) => void }) {
	const [draft, setDraft] = useState(mins.map(String));
	return (
		<form
			className="cw-form cw-day-form"
			onSubmit={(e) => {
				e.preventDefault();
				onSave(draft.map((v) => Math.max(0, Math.min(MAX_DAY_MINUTES, Math.round((Number(v) || 0) / 5) * 5))));
			}}
		>
			<div className="cw-day-fields">
				{["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((d, i) => (
					<label key={d}>
						{d}
						<input type="number" min={0} max={MAX_DAY_MINUTES} step={5} value={draft[i]} onChange={(e) => setDraft(draft.map((v, j) => (j === i ? e.target.value : v)))} aria-label={`${d} available minutes`} />
					</label>
				))}
			</div>
			<CalmButton type="submit">Use these times</CalmButton>
		</form>
	);
}
