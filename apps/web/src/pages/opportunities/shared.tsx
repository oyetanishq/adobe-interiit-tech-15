/**
 * The components the Catalogue and Window timeline tabs share: the source line and the item drawer. The data hook
 * and the wording helpers live in lib/opportunity-view.ts. An item always opens in
 * the drawer over the tab, so there is no individual page or route for it.
 */
import { useEffect, useRef, type CSSProperties } from "react";
import { ArrowUpRight, Bookmark, CalendarDays, CalendarRange, Check, Clock3, Info, Layers, MapPin, Minus, Users, X } from "lucide-react";
import Illustration from "@/components/fork/illustration";
import { Button } from "@/components/fork/ui";
import type { FitMode, OpportunityItem, OpportunityMatch } from "@/lib/opportunities";
import {
	CARD_ART,
	MODE_LABEL,
	dateLabel,
	daysBetween,
	effortLabel,
	eligibilityLines,
	hoursLabel,
	percent,
	teamLabel,
	windowLabel,
} from "@/lib/opportunity-view";

/** Act now, Prepare first or Not now */
export function ModeBadge({ mode }: { mode: FitMode }) {
	return (
		<span className={`opp-mode ${mode}`}>
			<i aria-hidden />
			{MODE_LABEL[mode]}
		</span>
	);
}

const HOW = [
	["Goal fit", "Each skill your goal needs has a gap: how much is still to show, weighted by how much the goal needs it. Goal fit is the share of that total this opportunity works on. A skill with no evidence yet counts as fully left to do."],
	["Readiness", "For each skill it asks for, how much of that level you have shown in the skill's topics on your roadmap. Skills outside your goal, or never tested, are left out and named."],
	["Time", "Free minutes in your plan from today to the end of the next window, against its prep and weekly load. If your roadmap is full, it can use the spare time your roadmap keeps before your goal date."],
] as const;

/** "Why this fits you": the three numbers, each required skill, and the sentences behind them */
function FitSection({ match }: { match: OpportunityMatch }) {
	const time = match.time;
	const timeValue = time.fits === null ? "Unknown" : time.fits ? "Fits" : "Too tight";
	const timeDetail =
		time.free_minutes === null
			? "Dates not announced"
			: time.borrowed_minutes
				? `${hoursLabel(time.needed_minutes)} needed, ${hoursLabel(time.borrowed_minutes)} from spare time`
				: `${hoursLabel(time.needed_minutes)} needed, ${hoursLabel(time.free_minutes)} free`;
	const measured = match.skills.length > 0 && match.fit > 0;
	return (
		<section className="opp-drawer-section opp-fit" aria-labelledby="opp-drawer-fit">
			<div className="opp-fit-head">
				<div className="opp-fit-dial" style={{ "--fit": match.fit } as CSSProperties} aria-hidden>
					<strong>{percent(match.fit)}</strong>
				</div>
				<div>
					<div className="opp-fit-title">
						<h3 id="opp-drawer-fit">Why this fits you</h3>
						{match.fit > 0 && <ModeBadge mode={match.mode} />}
					</div>
					<p>{match.why}</p>
				</div>
			</div>
			{match.fit > 0 && (
				<dl className="opp-score-grid">
					<div>
						<dt>Goal fit</dt>
						<dd>{percent(match.fit)}</dd>
						<small>of what's left for your goal</small>
					</div>
					<div>
						<dt>Readiness</dt>
						<dd>{match.readiness === null ? "Unknown" : percent(match.readiness)}</dd>
						<small>of the levels it asks for</small>
					</div>
					<div>
						<dt>Time</dt>
						<dd>{timeValue}</dd>
						<small>{timeDetail}</small>
					</div>
				</dl>
			)}
			{measured && (
				<ul className="opp-fit-skills" aria-label="Skills it asks for">
					{match.skills.map((skill) => (
						<li key={skill.skill_id}>
							<span>
								{skill.name} <small>· level {skill.required}</small>
							</span>
							<span className="opp-fit-bar" aria-hidden>
								<i style={{ width: percent(skill.ratio ?? 0) }} />
							</span>
							<strong>{skill.ratio === null ? (skill.tracked ? "Not tested" : "Not in goal") : percent(skill.ratio)}</strong>
						</li>
					))}
				</ul>
			)}
			{match.fit > 0 && match.reasons.length > 0 && (
				<ul className="opp-bullets">
					{match.reasons.map((reason) => (
						<li key={reason}>{reason}</li>
					))}
				</ul>
			)}
			{match.fit > 0 && match.next.length > 0 && (
				<div className="opp-fit-next">
					<strong>What to do next</strong>
					<ul className="opp-bullets">
						{match.next.map((step) => (
							<li key={step}>{step}</li>
						))}
					</ul>
				</div>
			)}
			{match.fit > 0 && (
				<details className="opp-fit-how">
					<summary>How this is worked out</summary>
					{HOW.map(([label, text]) => (
						<p key={label}>
							<strong>{label}.</strong> {text}
						</p>
					))}
				</details>
			)}
		</section>
	);
}

/** When the source was checked and a link to it; a source without a link is the illustrative institute calendar */
export function SourceLine({ item }: { item: OpportunityItem }) {
	const today = new Date().toISOString().slice(0, 10);
	return (
		<p className="opp-source">
			{item.source.url ? <span>Source checked {dateLabel(item.source.checked)}</span> : <span>Illustrative institute entry</span>}
			{item.source.url && (
				<a href={item.source.url} target="_blank" rel="noreferrer">
					{item.source.name} <ArrowUpRight size={12} aria-hidden />
				</a>
			)}
			{daysBetween(item.source.checked, today) > 365 && <span className="opp-stale">May be outdated</span>}
		</p>
	);
}

/**
 * The item drawer, styled after the template's detail page. Escape or the backdrop closes it, and the page behind
 * does not scroll while it is open. `onTimeline` adds a link to the item's row on the Window timeline.
 */
export function OpportunityDrawer({
	item,
	busy,
	onToggle,
	onClose,
	onTimeline,
}: {
	item: OpportunityItem;
	busy: boolean;
	onToggle: (item: OpportunityItem) => void;
	onClose: () => void;
	onTimeline?: (id: string) => void;
}) {
	const closeRef = useRef<HTMLButtonElement>(null);
	useEffect(() => {
		const onKey = (event: KeyboardEvent) => {
			if (event.key === "Escape") onClose();
		};
		document.addEventListener("keydown", onKey);
		const previous = document.body.style.overflow;
		document.body.style.overflow = "hidden";
		closeRef.current?.focus();
		return () => {
			document.removeEventListener("keydown", onKey);
			document.body.style.overflow = previous;
		};
	}, [onClose]);

	return (
<>
			<button type="button" className="opp-drawer-backdrop" aria-label="Close details" tabIndex={-1} onClick={onClose} />
			<aside className="opp-drawer" role="dialog" aria-modal="true" aria-labelledby="opp-drawer-title" data-domain={item.domain}>
				<header className="opp-drawer-head">
					<div className="opp-drawer-topline">
						<span className="opp-drawer-domain">{item.domain_label}</span>
						<button ref={closeRef} type="button" className="opp-drawer-close" aria-label="Close details" onClick={onClose}>
							<X size={18} aria-hidden />
						</button>
					</div>
					<div className="opp-drawer-title">
						<Illustration name={CARD_ART[item.type] ?? "computation"} size={64} className="opp-drawer-art" />
						<div>
							<h2 id="opp-drawer-title">{item.name}</h2>
							<p className="opp-meta">
								{item.type} · {item.location}
							</p>
						</div>
					</div>
					<div className="opp-drawer-actions">
						<Button
							size="sm"
							variant={item.saved ? "secondary" : "primary"}
							className={item.saved ? "" : "opp-primary"}
							aria-pressed={item.saved}
							disabled={busy}
							onClick={() => onToggle(item)}
						>
							<Bookmark size={15} fill={item.saved ? "currentColor" : "none"} aria-hidden />
							{item.saved ? "Saved" : "Save"}
						</Button>
						{onTimeline && (
							<button type="button" className="opp-drawer-visit" onClick={() => onTimeline(item.id)}>
								<CalendarRange size={14} aria-hidden /> See on timeline
							</button>
						)}
						{item.source.url && (
							<a className="opp-drawer-visit" href={item.source.url} target="_blank" rel="noreferrer">
								Official page <ArrowUpRight size={14} aria-hidden />
							</a>
						)}
					</div>
				</header>

				<div className="opp-drawer-body">
					<dl className="opp-drawer-facts">
						<div>
							<dt>
								<CalendarDays size={14} aria-hidden /> When
							</dt>
							<dd>{windowLabel(item.window)}</dd>
						</div>
						<div>
							<dt>
								<MapPin size={14} aria-hidden /> Where
							</dt>
							<dd>{item.location}</dd>
						</div>
						{item.eligibility?.team ? (
							<div>
								<dt>
									<Users size={14} aria-hidden /> Team
								</dt>
								<dd>{teamLabel(item.eligibility.team)}</dd>
							</div>
						) : (
							<div>
								<dt>
									<Layers size={14} aria-hidden /> Format
								</dt>
								<dd>{item.type}</dd>
							</div>
						)}
						<div>
							<dt>
								<Clock3 size={14} aria-hidden /> Effort
							</dt>
							<dd>{effortLabel(item.effort)}</dd>
						</div>
					</dl>

					{item.match && <FitSection match={item.match} />}

					<section className="opp-drawer-section" aria-labelledby="opp-drawer-about">
						<h3 id="opp-drawer-about">What you’ll do</h3>
						<p>{item.about}</p>
					</section>

					{item.window.kind === "annual" && item.window.confirmed && (
						<section className="opp-drawer-section" aria-labelledby="opp-drawer-dates">
							<h3 id="opp-drawer-dates">Key dates</h3>
							<ol className="opp-drawer-timeline">
								{(
									[
										["Applications open", item.window.confirmed.opens],
										["Applications close", item.window.confirmed.closes],
										["Starts", item.window.confirmed.starts],
										["Ends", item.window.confirmed.ends],
									] as const
								).map(([label, date]) => (
									<li key={label}>
										<span>{label}</span>
										<strong>{dateLabel(date)}</strong>
									</li>
								))}
							</ol>
						</section>
					)}

					<section className="opp-drawer-section" aria-labelledby="opp-drawer-eligibility">
						<h3 id="opp-drawer-eligibility">Eligibility</h3>
						{item.match?.eligibility.length ? (
							<ul className="opp-drawer-checks">
								{item.match.eligibility.map((row) => (
									<li key={row.label} className={row.pass === false ? "fail" : row.pass === null ? "confirm" : undefined}>
										<span>
											{row.pass === false ? (
												<X size={13} strokeWidth={2.6} aria-label="Not met" />
											) : row.pass ? (
												<Check size={13} strokeWidth={2.6} aria-label="Met" />
											) : (
												<Minus size={13} strokeWidth={2.6} aria-label="Confirm yourself" />
											)}
										</span>
										<div className="opp-check-text">
											{row.label}
											<small>{row.detail}</small>
										</div>
									</li>
								))}
							</ul>
						) : (
							<ul className="opp-drawer-checks">
								{eligibilityLines(item.eligibility && { ...item.eligibility, note: undefined }).map((line) => (
									<li key={line}>
										<span aria-hidden>
											<Check size={13} strokeWidth={2.6} />
										</span>
										{line}
									</li>
								))}
							</ul>
						)}
						{item.eligibility?.note && (
							<p className="opp-drawer-note">
								<Info size={14} aria-hidden />
								<span>{item.eligibility.note}</span>
							</p>
						)}
					</section>

					<section className="opp-drawer-section" aria-labelledby="opp-drawer-source">
						<h3 id="opp-drawer-source">Source</h3>
						<SourceLine item={item} />
						<p className="opp-meta">
							{item.source.url
								? "Confirm current dates and requirements with the organiser."
								: "These dates are illustrative. Confirm them with the institute."}
						</p>
					</section>
				</div>
			</aside>
		</>
	);
}
