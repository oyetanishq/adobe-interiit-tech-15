/**
 * The Window timeline tab, ported from the template (pages/opportunities/timeline.tsx): twelve months of
 * application windows, one row per opportunity, with the academic calendar's exam periods shaded behind them.
 * Confirmed windows are solid bars; typical and year-round ones are dashed. Students have no opportunity plans or
 * reminders here, so a row only adds a Saved tag. A name opens the shared drawer; `focus` (from the drawer's "See on
 * timeline") starts the range on that item's next window and highlights its row.
 */
import { useEffect, useRef, useState } from "react";
import { Bookmark, ChevronLeft, ChevronRight } from "lucide-react";
import { Button, Select } from "@/components/fork/ui";
import {
	addDays,
	cycleLabel,
	cyclesFor,
	dateLabel,
	daysBetween,
	earlierDate,
	laterDate,
	monthStart,
	today as todayIso,
} from "@/lib/opportunity-dates";
import type { OpportunitiesState } from "@/lib/opportunity-view";

const MONTHS = 12;
const monthYear = (date: string) => dateLabel(date, { month: "short", year: "numeric" });
type View = "goal" | "all" | "saved";

export default function Timeline({ state, focus, onOpen }: { state: OpportunitiesState; focus?: string; onOpen: (id: string) => void }) {
	const { data, error } = state;
	const today = todayIso();
	const items = data?.items ?? [];
	const goalDomain = data?.goal_domain ?? null;
	const goalLabel = goalDomain ? data?.domains[goalDomain] : undefined;

	const focused = items.find((item) => item.id === focus);
	const focusDate = focused && cyclesFor(focused.window, today).find((cycle) => cycle.closes >= today)?.opens;
	const defaultStart = monthStart(focusDate && focusDate >= monthStart(today, MONTHS) ? focusDate : today);
	const [range, setRange] = useState<string>();
	const [chosen, setChosen] = useState<View>();
	const view: View = chosen ?? (goalDomain ? "goal" : "all");
	const anchor = useRef<HTMLLIElement>(null);
	const start = range ?? defaultStart;
	const end = monthStart(start, MONTHS);
	const months = Array.from({ length: MONTHS }, (_, i) => monthStart(start, i));

	const relevant = items.filter((item) => {
		if (view === "saved") return item.saved;
		if (view === "goal") return item.domain === goalDomain || item.id === focus || item.saved;
		return true;
	});
	const rows = relevant
		.map((item) => ({
			item,
			cycles: cyclesFor(item.window, laterDate(start, today)).filter(
				(cycle) => cycle.confidence === "ongoing" || (cycle.opens < end && cycle.closes >= start),
			),
		}))
		.sort(
			(a, b) =>
				Number(b.item.id === focus) - Number(a.item.id === focus) ||
				(a.cycles[0]?.opens ?? "9999").localeCompare(b.cycles[0]?.opens ?? "9999") ||
				a.item.name.localeCompare(b.item.name),
		);
	const exams = (data?.exams ?? []).filter((exam) => exam.start < end && exam.end >= start);

	useEffect(() => {
		if (focus && data) anchor.current?.focus({ preventScroll: true });
	}, [focus, data]);

	const bar = (from: string, to: string) => {
		const length = daysBetween(start, end);
		const left = daysBetween(start, laterDate(start, from));
		const right = daysBetween(start, earlierDate(end, addDays(to, 1)));
		return { left: `${(left / length) * 100}%`, width: `${((right - left) / length) * 100}%` };
	};

	return (
		<section className="opp-stack" aria-labelledby="opp-timeline-title">
			<header className="opp-section-heading">
				<div>
					<h2 id="opp-timeline-title">Window timeline</h2>
					<p>Compare application windows with your exam periods.</p>
				</div>
			</header>

			<div className="opp-timeline-toolbar">
				<div className="opp-timeline-range">
					<Button
						variant="secondary"
						size="sm"
						className="opp-icon-button"
						aria-label="Previous six months"
						onClick={() => setRange(monthStart(start, -6))}
					>
						<ChevronLeft size={18} aria-hidden />
					</Button>
					<strong aria-live="polite">
						{monthYear(start)} – {monthYear(months[MONTHS - 1])}
					</strong>
					<Button
						variant="secondary"
						size="sm"
						className="opp-icon-button"
						aria-label="Next six months"
						onClick={() => setRange(monthStart(start, 6))}
					>
						<ChevronRight size={18} aria-hidden />
					</Button>
				</div>
				<Select aria-label="Timeline filter" value={view} onChange={(event) => setChosen(event.target.value as View)}>
					{goalDomain && <option value="goal">For my goal · {goalLabel}</option>}
					<option value="all">All opportunities</option>
					<option value="saved">Saved</option>
				</Select>
			</div>

			{error && <p className="opp-meta" role="alert">{error}</p>}
			{!data && !error && <p className="opp-meta">Loading the timeline…</p>}

			{data &&
				(rows.length ? (
					<div className="opp-timeline opp-surface">
						<div className="opp-timeline-axis">
							<span>Opportunity</span>
							<div className="opp-months" aria-hidden>
								{months.map((month) => (
									<span key={month}>{dateLabel(month, { month: "short" })}</span>
								))}
							</div>
						</div>
						{exams.length > 0 && (
							<div className="opp-timeline-exams">
								<div>
									<strong>Exam periods</strong>
									<small>{exams.map((exam) => `${dateLabel(exam.start)} – ${dateLabel(exam.end)}`).join(" · ")}</small>
								</div>
								<div className="opp-timeline-track" aria-hidden>
									{exams.map((exam) => (
										<i key={exam.start} className="opp-window-exam" style={bar(exam.start, exam.end)} />
									))}
								</div>
							</div>
						)}
						<ul>
							{rows.map(({ item, cycles }) => {
								const highlight = focus === item.id;
								return (
									<li
										key={item.id}
										className={`opp-timeline-row${highlight ? " is-focused" : ""}`}
										ref={highlight ? anchor : undefined}
										tabIndex={highlight ? -1 : undefined}
									>
										<div>
											<button type="button" className="opp-timeline-name" onClick={() => onOpen(item.id)} aria-haspopup="dialog">
												{item.name}
											</button>
											<small>
												{cycles.length
													? cycles.map((cycle) => cycleLabel(item.window, cycle)).join(" · ")
													: item.window.kind === "annual"
														? "Outside this range"
														: cycleLabel(item.window)}
											</small>
											{item.saved && (
												<span className="opp-timeline-tag">
													<Bookmark size={13} aria-hidden />
													Saved
												</span>
											)}
										</div>
										<div className="opp-timeline-track" aria-hidden>
											{exams.map((exam) => (
												<i key={exam.start} className="opp-window-exam" style={bar(exam.start, exam.end)} />
											))}
											{cycles.map((cycle) => (
												<i
													key={cycle.opens}
													className={`opp-window-bar ${cycle.confidence}`}
													style={cycle.confidence === "ongoing" ? { left: 0, width: "100%" } : bar(cycle.opens, cycle.closes)}
												/>
											))}
										</div>
									</li>
								);
							})}
						</ul>
						<ul className="opp-legend opp-window-legend">
							<li>
								<i className="confirmed" />
								Confirmed
							</li>
							<li>
								<i className="estimated" />
								Typical or year-round
							</li>
							{exams.length > 0 && (
								<li>
									<i className="exam" />
									Exams
								</li>
							)}
						</ul>
					</div>
				) : (
					<div className="opp-blank">
						<h3>{view === "saved" ? "No saved opportunities yet" : "No opportunities to show"}</h3>
						<div>
							<p>{view === "saved" ? "Save an opportunity from the catalogue and its windows appear here." : "Try another filter."}</p>
						</div>
					</div>
				))}
		</section>
	);
}
