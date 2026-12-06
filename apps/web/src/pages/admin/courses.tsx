import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router";
import { ButtonLink, Card, Chip, ErrorNote, Input, Loading, PageHeader, Select } from "@/components/fork/ui";
import { dataApi, type CourseListRow } from "@/lib/admin";

const th = "px-4 py-2.5 text-[10px] font-bold uppercase tracking-[0.09em] text-fork-muted";
const td = "px-4 py-2.5";

/**
 * Admin: the course catalogue (docs/data-control/README.md). A course opens its form: its facts, the topics it
 * teaches and its prerequisites. Every edit is checked against the knowledge base before it is kept, and the students
 * it touches are re-processed. A new course is mapped onto the skill taxonomy, or saved as unmapped.
 */
export default function AdminCourses() {
	const [rows, setRows] = useState<CourseListRow[] | null>(null);
	const [meta, setMeta] = useState<{ unmapped: number; generation: number | null }>({ unmapped: 0, generation: null });
	const [error, setError] = useState<string | null>(null);
	const [q, setQ] = useState("");
	const [programme, setProgramme] = useState("");
	const [onlyUnmapped, setOnlyUnmapped] = useState(false);
	const [type, setType] = useState("");

	useEffect(() => {
		dataApi.courses().then(
			(d) => {
				setRows(d.courses);
				setMeta({ unmapped: d.unmapped, generation: d.generation });
			},
			(e: unknown) => setError(e instanceof Error ? e.message : "Could not load the courses"),
		);
	}, []);

	const programmes = useMemo(() => [...new Set((rows ?? []).map((r) => r.programme_id))].sort(), [rows]);
	const types = useMemo(() => [...new Set((rows ?? []).map((r) => r.type))].sort(), [rows]);
	const shown = (rows ?? []).filter(
		(r) =>
			(!programme || r.programme_id === programme) &&
			(!type || r.type === type) &&
			(!onlyUnmapped || r.mapping_status === "unmapped") &&
			(!q || `${r.id} ${r.name} ${r.department}`.toLowerCase().includes(q.toLowerCase())),
	);

	return (
		<div className="flex flex-col gap-7 font-fork text-fork-ink">
			<PageHeader
				eyebrow="Admin"
				title="Courses"
				sub={`The catalogue the roadmap plans with${meta.generation !== null ? ` (version ${meta.generation})` : ""}. A course opens its facts, topics and prerequisites.`}
				actions={
					<ButtonLink to="/admin/courses/new" arrow>
						New course
					</ButtonLink>
				}
			/>
			{error && <ErrorNote>{error}</ErrorNote>}
			{meta.unmapped > 0 && (
				<button type="button" onClick={() => setOnlyUnmapped(!onlyUnmapped)} className="cursor-pointer self-start text-left">
					<Chip tone="alert">
						{meta.unmapped} course{meta.unmapped === 1 ? "" : "s"} fit{meta.unmapped === 1 ? "s" : ""} no skill yet{onlyUnmapped ? " · showing only these" : " · show"}
					</Chip>
				</button>
			)}
			{rows === null ? (
				!error && <Loading />
			) : (
				<Card className="!p-0 overflow-hidden">
					<div className="flex flex-wrap items-center gap-3 border-b border-fork-line px-5 py-4">
						<Input placeholder="Search code, title or department" value={q} onChange={(e) => setQ(e.target.value)} className="max-w-xs" />
						<Select value={programme} onChange={(e) => setProgramme(e.target.value)} className="max-w-[14rem]">
							<option value="">Every programme</option>
							{programmes.map((p) => (
								<option key={p} value={p}>
									{p}
								</option>
							))}
						</Select>
						<Select value={type} onChange={(e) => setType(e.target.value)} className="max-w-[14rem]">
							<option value="">Every type</option>
							{types.map((t) => (
								<option key={t} value={t}>
									{t}
								</option>
							))}
						</Select>
						<span className="ml-auto text-[12px] text-fork-muted">{shown.length}</span>
					</div>
					<div className="overflow-x-auto">
						<table className="w-full min-w-[54rem] text-left text-[13px]">
							<thead>
								<tr className="border-b border-fork-line">
									<th className={th}>Code</th>
									<th className={th}>Title</th>
									<th className={`${th} text-center`}>Sem</th>
									<th className={th}>Type</th>
									<th className={`${th} text-right`}>Credits</th>
									<th className={`${th} text-right`}>Topics</th>
									<th className={`${th} text-right`}>Prereqs</th>
									<th className={`${th} text-right`}>Students</th>
								</tr>
							</thead>
							<tbody>
								{shown.map((r) => (
									<tr key={r.id} className="border-t border-fork-line first:border-t-0 hover:bg-fork-soft">
										<td className={`${td} font-semibold whitespace-nowrap`}>
											<Link to={`/admin/courses/${encodeURIComponent(r.id)}`} className="underline decoration-fork-line underline-offset-4 hover:decoration-fork-ink">
												{r.id}
											</Link>
										</td>
										<td className={td}>
											{r.name}
											{r.department && <p className="text-[11px] text-fork-muted">{r.department}</p>}
										</td>
										<td className={`${td} text-center`}>{r.semester}</td>
										<td className={td}>
											<span className="flex flex-wrap gap-1.5">
												<Chip tone={r.kind === "option" ? "calm" : "plain"}>{r.type}</Chip>
												{r.mode === "online" && <Chip>online</Chip>}
												{r.mapping_status === "unmapped" && <Chip tone="alert">unmapped</Chip>}
											</span>
										</td>
										<td className={`${td} text-right`}>{r.credits}</td>
										<td className={`${td} text-right`}>{r.topics || "—"}</td>
										<td className={`${td} text-right`}>{r.prerequisites || "—"}</td>
										<td className={`${td} text-right`}>{r.students || "—"}</td>
									</tr>
								))}
							</tbody>
						</table>
					</div>
				</Card>
			)}
		</div>
	);
}
