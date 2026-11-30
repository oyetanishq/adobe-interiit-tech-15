import { useState } from "react";
import { Link } from "react-router";
import { ArrowDown, ArrowLeft, ArrowUp, Check, LockKeyhole } from "lucide-react";
import Illustration from "@/components/fork/illustration";
import { availableFor, byCode, chanceOf, creditsOf, firstChoices, validate, type Draft, type Term } from "@/lib/semester/model";
import SemesterDialog from "./dialog";

export default function Preferences({ term, draft, editable, exploreHref, courseHref, add, arrange, save, confirm }: {
	term: Term; draft: Draft; editable: boolean; exploreHref: string; courseHref: (code: string) => string;
	add: (group: string, code: string) => void; arrange: (group: string, index: number, action: "up" | "down" | "remove") => void;
	save: () => void; confirm: () => boolean;
}) {
	const [review, setReview] = useState(false);
	const [ack, setAck] = useState(false);
	const issues = validate(term, draft);
	const choices = firstChoices(term, draft);
	const credits = creditsOf([...term.pinned, ...choices]);
	const needsFallback = term.groups.some((group) => !group.optional && (draft.order[group.id]?.length ?? 0) < 2);
	const sections = draft.locked?.groups ?? term.groups.map(({ id, name, optional }) => ({ id, name, optional, codes: draft.order[id] ?? [] }));
	const close = () => { setReview(false); setAck(false); };

	return (
		<>
			<Link to={exploreHref} className="sp-text-link"><ArrowLeft size={15} aria-hidden /> Elective explorer</Link>
			<header className="sp-preferences-header">
				<small>{term.label} / {draft.locked ? "Locked" : "Draft"}</small>
				<h1>Your preference order</h1>
				<p>{draft.locked ? "Your choices are locked on this device. Submit this list through your institute’s registration portal."
					: "Put your first choice at the top of each group. Alternatives are considered in order."}</p>
			</header>
			{draft.locked && <div className="sp-plan-award">
				<Illustration name="plan" size={42} /><div><strong>The Realistic Planner</strong><p>You locked a semester plan after reviewing its course checks.</p></div><Check size={17} aria-hidden />
			</div>}
			{sections.map((section) => {
				const { id, name, optional, codes: list } = section;
				const group = term.groups.find((entry) => entry.id === id);
				const available = editable && group ? availableFor(group, term, draft) : [];
				return (
					<section key={id} className="sp-preference-group">
						<small>{optional ? "Optional · Approval required" : "One course required"}</small>
						<h2>{name} preferences</h2>
						{list.length ? <ol>{list.map((code, index) => {
							const course = byCode(term, code);
							const label = course?.name ?? code;
							return <li key={code} className="sp-pref">
								<b aria-label={`Preference ${index + 1}`}>{index + 1}</b>
								<div>{course ? <Link to={courseHref(code)}>{label}</Link> : <strong>{label}</strong>}
									<small>{course ? `${code}${term.example ? ` · ${chanceOf(course)}` : ""}` : "Course unavailable"}</small></div>
								{editable && <div className="sp-pref-controls">
									<button type="button" aria-label={`Move ${label} up`} disabled={index === 0} onClick={() => arrange(id, index, "up")}><ArrowUp size={15} aria-hidden /></button>
									<button type="button" aria-label={`Move ${label} down`} disabled={index === list.length - 1} onClick={() => arrange(id, index, "down")}><ArrowDown size={15} aria-hidden /></button>
									<button type="button" aria-label={`Remove ${label}`} onClick={() => arrange(id, index, "remove")}>Remove</button>
								</div>}
							</li>;
						})}</ol> : <p className="sp-note">No preferences selected.</p>}
						{available.length > 0 && <select aria-label={`Add ${name} preference`} value="" onChange={(event) => add(id, event.target.value)}>
							<option value="" disabled>+ Add a course</option>
							{available.map(({ code, name, prerequisite }) => <option key={code} value={code}>{code} · {name}{prerequisite ? ` · Requires ${prerequisite}` : ""}</option>)}
						</select>}
					</section>
				);
			})}
			{!sections.length && <p className="sp-empty">This semester has no editable elective slots.</p>}
			{editable && term.groups.length > 0 && <section className="sp-summary" aria-labelledby="sp-review-title">
				<h2 id="sp-review-title">Review your choices</h2>
				{issues.length ? <ul className="sp-validation" aria-live="polite">{issues.map((issue) => <li key={issue}>{issue}</li>)}</ul>
					: <p className="sp-note" role="status">{term.example ? "All ranked combinations fit your timetable and credit limit." : "Your choices pass the checks for the available course and timetable data."}</p>}
				{needsFallback && <p className="sp-note">Consider a fallback choice in each required group.</p>}
				<div className="sp-actions">
					<button type="button" className="sp-primary" disabled={issues.length > 0} onClick={() => setReview(true)}><LockKeyhole size={14} aria-hidden /> Review &amp; lock choices</button>
					<button type="button" onClick={save}>Save draft</button>
				</div>
			</section>}
			{review && !draft.locked && <SemesterDialog term={term.label} title="Lock your choices?" onClose={close}>
				<p>{choices.map((course) => course.code).join(" · ")} · {credits} proposed credits</p>
				<label className="sp-ack"><input type="checkbox" checked={ack} onChange={(event) => setAck(event.target.checked)} /> I have reviewed the order and understand it will be locked on this device.</label>
				<div className="sp-actions">
					<button type="button" className="sp-primary" disabled={!ack || issues.length > 0 || !editable} onClick={() => { if (confirm()) close(); }}>Lock my choices</button>
					<button type="button" onClick={close}>Keep reviewing</button>
				</div>
			</SemesterDialog>}
		</>
	);
}
