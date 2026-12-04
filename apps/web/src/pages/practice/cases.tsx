/**
 * The SQL story cases (docs/sql-story-questions.md): each case is a set of SQL practicals told as chapters of one
 * investigation. The board shows the chapters in order with this student's state, the clue each solved chapter
 * revealed, and the written debriefs that follow them. Chapters open in any order; the board points to the next.
 */
import { useEffect, useState } from "react";
import { Link, useParams } from "react-router";
import { Breadcrumb } from "@/components/breadcrumb";
import { Note } from "@/components/work-ui";
import { learnApi, type StoryCase } from "@/lib/learn";

const two = (n: number) => String(n).padStart(2, "0");
const STATE: Record<string, string> = { solved: "Solved", tried: "In progress", new: "Not started" };

export default function CasesPage() {
	const { caseId } = useParams();
	const [cases, setCases] = useState<StoryCase[] | null>(null);
	const [error, setError] = useState<string | null>(null);

	useEffect(() => {
		learnApi.cases().then(setCases, (e: Error) => setError(e.message));
	}, []);

	const shown = cases && caseId ? cases.filter((c) => c.case_id === caseId) : cases;
	return (
		<div className="fork-container">
			<div className="fork-page practice-page">
				<div className="view-header">
					<div>
						<Breadcrumb items={[{ label: "Practice", to: "/mastery" }, ...(caseId && shown?.[0] ? [{ label: "SQL cases", to: "/practice/cases" }, { label: shown[0].title }] : [{ label: "SQL cases" }])]} />
						<h1 className="h1">{caseId && shown?.[0] ? shown[0].title : "SQL cases"}</h1>
						<p className="sub" style={{ margin: "4px 0 8px" }}>
							Each case is an investigation told in nine case files. Every file is one SQL query on the case's data; solve it and it reveals the next clue. Your queries are checked on the sample data you see and on a hidden dataset from the same story.
						</p>
					</div>
					<Link to="/mastery" className="btn ghost sm">
						Back to Mastery <span className="arrow">↗</span>
					</Link>
				</div>
				{error && <Note alert>{error}</Note>}
				{shown && shown.length === 0 && <Note>{caseId ? "There's no such case." : "There are no SQL cases in the question bank yet."}</Note>}
				{shown?.map((c) => (
					<CaseCard key={c.case_id} c={c} open={Boolean(caseId) || shown.length === 1} />
				))}
			</div>
		</div>
	);
}

function CaseCard({ c, open }: { c: StoryCase; open: boolean }) {
	const next = c.chapters.find((ch) => ch.id === c.next);
	return (
		<section className="card practice-card story-case">
			<div className="spaced">
				<div>
					<span className="pill">{c.closed ? "CASE CLOSED" : `${two(c.solved)} OF ${two(c.chapters.length)} SOLVED`}</span>{" "}
					{!open && (
						<Link to={`/practice/cases/${encodeURIComponent(c.case_id)}`} className="link">
							<b>{c.title}</b>
						</Link>
					)}
				</div>
				{next && (
					<Link to={`/practice/q/${encodeURIComponent(next.id)}`} className="btn sm">
						{c.solved === 0 && next.chapter === 1 ? "Open the case" : `Continue: case file ${next.chapter}`} <span className="arrow">↗</span>
					</Link>
				)}
			</div>
			<ol className="story-board">
				{c.chapters.map((ch) => {
					const debriefs = c.debriefs.filter((d) => d.after_chapter === ch.chapter);
					return (
						<li key={ch.id} className={`is-${ch.state}${ch.id === c.next ? " is-next" : ""}`}>
							<div className="listline set-task">
								<span className={ch.state === "solved" ? "check is-right" : ch.state === "tried" ? "check is-wrong" : "opencheck"}>{two(ch.chapter)}</span>
								<div>
									<b>{ch.title.replace(/^Case file \d+: /, "")}</b>
									<div className="tiny muted">
										{STATE[ch.state]}
										{ch.level ? ` · level ${ch.level}` : ""}
									</div>
									{ch.clue && <p className="story-clue">{ch.clue}</p>}
								</div>
								<Link to={`/practice/q/${encodeURIComponent(ch.id)}`} className="btn ghost sm">
									{ch.state === "solved" ? "Open again" : ch.state === "tried" ? "Keep going" : "Open"} <span className="arrow">↗</span>
								</Link>
							</div>
							{debriefs.map((d) => (
								<div className="listline set-task story-debrief" key={d.id}>
									<span className={d.state === "done" ? "check is-right" : "opencheck"}>✎</span>
									<div>
										<b>{d.title}</b>
										<div className="tiny muted">Debrief: explain it in writing{d.level ? ` · level ${d.level}` : ""}</div>
									</div>
									<Link to={`/practice/q/${encodeURIComponent(d.id)}`} className="btn ghost sm">
										{d.state === "done" ? "Open again" : "Write it"} <span className="arrow">↗</span>
									</Link>
								</div>
							))}
						</li>
					);
				})}
			</ol>
		</section>
	);
}
