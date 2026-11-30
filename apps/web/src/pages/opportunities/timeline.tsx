import { useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import { Bookmark, ChevronLeft, ChevronRight, Flag } from "lucide-react";
import { Button, Select } from "@/components/fork/ui";
import type { Opportunity } from "@/lib/opportunities/catalogue";
import {
	addDays,
	cyclesFor,
	dateLabel,
	dateRange,
	daysBetween,
	earlierDate,
	fullDate,
	laterDate,
	monthStart,
	windowLabel,
	type Decisions,
	type Profile,
} from "@/lib/opportunities/radar";
import { Blank, SectionHeading } from "./parts";

const MONTHS = 12;
const monthYear = (date: string) => dateLabel(date, { month: "short", year: "numeric" });

export default function Timeline({
	items,
	today,
	profile,
	decisions,
	focus,
	to,
}: {
	items: Opportunity[];
	today: string;
	profile?: Profile;
	decisions: Decisions;
	focus?: string;
	to: (id: string) => string;
}) {
	const focused = items.find((item) => item.id === focus);
	const focusDate = focused && cyclesFor(focused, today).find((cycle) => cycle.closes >= today)?.opens;
	const defaultStart = monthStart(focusDate && focusDate >= monthStart(today, MONTHS) ? focusDate : today);
	const [range, setRange] = useState<string>();
	const [view, setView] = useState("relevant");
	const anchor = useRef<HTMLLIElement>(null);
	const start = range ?? defaultStart;
	const end = monthStart(start, MONTHS);
	const months = Array.from({ length: MONTHS }, (_, i) => monthStart(start, i));
	const relevant = items.filter((item) => {
		const decision = decisions[item.id];
		const bookmarked = decision?.saved || decision?.participation || decision?.prep || decision?.reminder;
		return view === "saved" ? bookmarked : !profile?.domain || item.domain === profile.domain || item.id === focus || bookmarked;
	});
	const rows = relevant
		.map((item) => ({
			item,
			cycles: cyclesFor(item, laterDate(start, today)).filter(
				(cycle) => cycle.confidence === "ongoing" || (cycle.opens < end && cycle.closes >= start),
			),
			decision: decisions[item.id],
		}))
		.sort(
			(a, b) =>
				Number(b.item.id === focus) - Number(a.item.id === focus) ||
				(a.cycles[0]?.opens ?? "9999").localeCompare(b.cycles[0]?.opens ?? "9999") ||
				a.item.name.localeCompare(b.item.name),
		);
	const exams = (profile?.exams ?? []).filter((exam) => exam.start < end && exam.end >= start);
	useEffect(() => {
		if (focus) anchor.current?.focus({ preventScroll: true });
	}, [focus]);
	const bar = (from: string, to: string) => {
		const length = daysBetween(start, end);
		const left = daysBetween(start, laterDate(start, from));
		const right = daysBetween(start, earlierDate(end, addDays(to, 1)));
		return { left: `${(left / length) * 100}%`, width: `${((right - left) / length) * 100}%` };
	};
	return (
		<section className="opp-stack">
			<SectionHeading title="Window timeline" detail="Compare application windows, exams and opportunities in your plan." />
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
					<strong>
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
				<Select aria-label="Timeline filter" value={view} onChange={(event) => setView(event.target.value)}>
					<option value="relevant">{profile?.domain ? "For my goal" : "All opportunities"}</option>
					<option value="saved">Saved & planned</option>
				</Select>
			</div>
			{rows.length ? (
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
						{rows.map(({ item, cycles, decision }) => {
							const plans = [decision?.prep, decision?.participation].filter(
								(plan) => plan && plan.start < end && plan.end >= start,
							);
							const highlight = focus === item.id;
							return (
								<li
									key={item.id}
									className={`opp-timeline-row${highlight ? " is-focused" : ""}`}
									ref={highlight ? anchor : undefined}
									tabIndex={highlight ? -1 : undefined}
								>
									<div>
										<Link to={to(item.id)}>{item.name}</Link>
										<small>
											{cycles.length
												? cycles.map((cycle) => windowLabel(item, cycle)).join(" · ")
												: item.window.kind === "annual"
													? "Outside this range"
													: windowLabel(item)}
										</small>
										{decision?.saved && (
											<span className="opp-timeline-tag">
												<Bookmark size={13} aria-hidden />
												Saved
											</span>
										)}
										{plans.length > 0 && (
											<span className="opp-timeline-tag">
												<Flag size={13} aria-hidden />
												{plans.map((plan) => dateRange(plan!.start, plan!.end)).join(" · ")}
											</span>
										)}
										{decision?.reminder && <small>Reminder {fullDate(decision.reminder)}</small>}
									</div>
									<div className="opp-timeline-track" aria-hidden>
										{exams.map((exam) => (
											<i key={exam.start} className="opp-window-exam" style={bar(exam.start, exam.end)} />
										))}
										{cycles.map((cycle) => (
											<i
												key={cycle.opens}
												className={`opp-window-bar ${cycle.confidence}`}
												style={
													cycle.confidence === "ongoing" ? { left: 0, width: "100%" } : bar(cycle.opens, cycle.closes)
												}
											/>
										))}
										{plans.map((plan) => (
											<i key={plan!.start + plan!.name} className="opp-window-plan" style={bar(plan!.start, plan!.end)} />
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
						<li>
							<i className="exam" />
							Exams
						</li>
						<li>
							<i className="planned" />
							In your plan
						</li>
					</ul>
				</div>
			) : (
				<Blank title="No saved or planned opportunities yet">
					<p>Save a window from the catalogue or add an opportunity to your plan.</p>
				</Blank>
			)}
		</section>
	);
}
