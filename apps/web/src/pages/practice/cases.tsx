/**
 * The SQL story cases (docs/assessment/sql-game/sql-story-questions.md): each case is a set of SQL practicals told as chapters of one
 * investigation. Here each case is a folder on the desk: its number, its line, how far this student has got, and its
 * case files in order. A case is played in the case room (pages/case-room, docs/assessment/sql-game/sql-case-room.md), full window.
 */
import { useEffect, useState } from "react";
import { Link } from "react-router";
import { Breadcrumb } from "@/components/breadcrumb";
import { PRACTICE } from "@/lib/crumbs";
import { Note } from "@/components/work-ui";
import { learnApi, type StoryCase } from "@/lib/learn";

const two = (n: number) => String(n).padStart(2, "0");
const STATE: Record<string, string> = { solved: "Solved", tried: "In progress", new: "Not started" };

export default function CasesPage() {
	const [cases, setCases] = useState<StoryCase[] | null>(null);
	const [error, setError] = useState<string | null>(null);

	useEffect(() => {
		learnApi.cases().then(setCases, (e: Error) => setError(e.message));
	}, []);

	return (
		<div className="fork-container">
			<div className="fork-page practice-page">
				<div className="view-header">
					<div>
						<Breadcrumb items={[PRACTICE, { label: "SQL cases" }]} />
						<h1 className="h1">SQL cases</h1>
						<p className="sub" style={{ margin: "4px 0 8px" }}>
							Each case is an investigation told in nine case files, played in its own case room. Every file is one SQL query on the case's records; solve it and it pins the next clue
							to the evidence board. Your queries are checked on the sample records you see and on hidden records from the same story.
						</p>
					</div>
					<Link to="/mastery" className="btn ghost sm">
						Back to Mastery <span className="arrow">↗</span>
					</Link>
				</div>
				{error && <Note alert>{error}</Note>}
				{cases && cases.length === 0 && <Note>There are no SQL cases in the question bank yet.</Note>}
				<div className="case-folders">
					{cases?.map((c) => (
						<CaseFolder key={c.case_id} c={c} />
					))}
				</div>
			</div>
		</div>
	);
}

function CaseFolder({ c }: { c: StoryCase }) {
	const room = `/practice/cases/${encodeURIComponent(c.case_id)}`;
	const next = c.chapters.find((ch) => ch.id === c.next);
	const pending = c.debriefs.filter((d) => d.state !== "done" && c.chapters.some((ch) => ch.chapter === d.after_chapter && ch.state === "solved"));
	return (
		<section className="case-folder">
			<span className="case-folder-tab">CASE FILE #{c.case_no ?? "—"}</span>
			<div className="case-folder-head">
				<div>
					<div className="case-folder-org">{c.org ?? "SQL case"}</div>
					<h2>{c.title}</h2>
					{c.tagline && <p className="case-folder-line">{c.tagline}</p>}
				</div>
				<span className={`case-folder-stamp ${c.closed ? "is-closed" : ""}`}>{c.closed ? "Closed" : c.solved ? "Open" : "New"}</span>
			</div>
			<ol className="case-folder-files" aria-label="Case files">
				{c.chapters.map((ch) => (
					<li key={ch.id} className={`is-${ch.state}${ch.id === c.next ? " is-next" : ""}`} title={`${ch.title.replace(/^Case file \d+: /, "")} · ${STATE[ch.state]}`}>
						{two(ch.chapter)}
					</li>
				))}
			</ol>
			<div className="case-folder-foot">
				<span className="tiny muted">
					{two(c.solved)} of {two(c.chapters.length)} case files solved
					{next ? ` · next: ${next.title.replace(/^Case file \d+: /, "")}` : ""}
					{pending.length ? ` · ${pending.length} debrief${pending.length > 1 ? "s" : ""} to write` : ""}
				</span>
				<Link to={room} className="btn sm">
					{c.closed ? "Open the case file" : c.solved === 0 ? "Open the case" : "Back to the case room"} <span className="arrow">↗</span>
				</Link>
			</div>
		</section>
	);
}
