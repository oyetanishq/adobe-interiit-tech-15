import { Fragment, useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { Button, Card, Chip, ErrorNote, Loading, PageHeader, Select } from "@/components/fork/ui";
import { dataApi, type Changes, type DataChange } from "@/lib/admin";
import { toast } from "@/lib/toast";
import { StatusChip } from "./student-data";

const th = "px-4 py-2.5 text-[10px] font-bold uppercase tracking-[0.09em] text-fork-muted";
const td = "px-4 py-2.5 align-top";
const when = (iso: string | null) => (iso ? new Date(iso).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", second: "2-digit" }) : "—");
const SOURCES: Record<string, string> = { admin_api: "Admin page / API", adminer: "Adminer / SQL", reprocess: "Catalogue fan-out" };
// Adminer (docker-compose.yml): the database viewer, on this machine's port 8088 (on the EC2 VM, through an SSH
// tunnel: deploy/ec2/README.md). An edit made there shows up on this page once it is re-processed.
const ADMINER = "http://localhost:8088/?pgsql=db&username=buddy&db=buddy";

/**
 * Admin: every change to the data an admin can edit (docs/data-control/README.md), wherever it was made: these pages,
 * the API, or Adminer. Each row says what changed, who made it and why, and what re-processing did; a failed one can
 * be retried. Refreshes every few seconds, so an edit made in Adminer shows up here as it is processed.
 */
export default function AdminChanges() {
	const [params, setParams] = useSearchParams();
	const [data, setData] = useState<Changes | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [open, setOpen] = useState<number | null>(null);
	const [tick, setTick] = useState(0);
	const filters = { student_id: params.get("student_id") ? Number(params.get("student_id")) : undefined, status: params.get("status") ?? undefined, source: params.get("source") ?? undefined };

	useEffect(() => {
		dataApi.changes(filters).then(
			(d) => {
				setData(d);
				setError(null);
			},
			(e: unknown) => setError(e instanceof Error ? e.message : "Could not load the changes"),
		);
		// eslint-disable-next-line react-hooks/exhaustive-deps -- the filters are the query string
	}, [params, tick]);

	useEffect(() => {
		const t = window.setInterval(() => document.visibilityState === "visible" && setTick((n) => n + 1), 5000);
		return () => window.clearInterval(t);
	}, []);

	const filter = (key: string, value: string) => {
		const next = new URLSearchParams(params);
		if (value) next.set(key, value);
		else next.delete(key);
		setParams(next);
	};

	const retry = async (c: DataChange) => {
		try {
			const out = await dataApi.retry(c.id);
			toast(out.change.status === "done" ? "Re-processed." : `Still ${out.change.status}: ${out.change.error ?? ""}`);
			setTick((n) => n + 1);
		} catch (e) {
			toast(e instanceof Error ? e.message : "Could not retry");
		}
	};

	return (
		<div className="flex flex-col gap-7 font-fork text-fork-ink">
			<PageHeader
				eyebrow="Admin"
				title="Changes"
				sub="Every edit to students, scores and courses, wherever it was made, and what was redone after it so the buddy shows it."
				actions={
					<a href={ADMINER} target="_blank" rel="noreferrer" className="text-[12px] font-semibold underline decoration-fork-line underline-offset-4">
						Open Adminer (database viewer)
					</a>
				}
			/>
			{error && <ErrorNote>{error}</ErrorNote>}
			{data && (
				<div className="flex flex-wrap items-center gap-2">
					{(["pending", "done", "failed", "skipped"] as const).map((s) => (
						<button key={s} type="button" className="cursor-pointer" onClick={() => filter("status", filters.status === s ? "" : s)}>
							<Chip tone={filters.status === s ? "dark" : s === "failed" && data.counts.failed ? "alert" : "plain"}>
								{s} · {data.counts[s] ?? 0}
							</Chip>
						</button>
					))}
					<Select value={filters.source ?? ""} onChange={(e) => filter("source", e.target.value)} className="!w-auto">
						<option value="">Every source</option>
						{Object.entries(SOURCES).map(([k, v]) => (
							<option key={k} value={k}>
								{v}
							</option>
						))}
					</Select>
					{filters.student_id && (
						<button type="button" className="cursor-pointer" onClick={() => filter("student_id", "")}>
							<Chip tone="dark">student {filters.student_id} ✕</Chip>
						</button>
					)}
					<span className="ml-auto text-[12px] text-fork-muted">
						Catalogue version {data.catalogue.generation}
						{data.catalogue.served !== null && data.catalogue.served !== data.catalogue.generation && ` (this server serves ${data.catalogue.served}: the last one that loaded)`}
					</span>
				</div>
			)}
			{!data ? (
				!error && <Loading />
			) : (
				<Card className="!p-0 overflow-hidden">
					{data.changes.length === 0 ? (
						<p className="px-5 py-4 text-[13px] text-fork-muted">No changes yet.</p>
					) : (
						<div className="overflow-x-auto">
							<table className="w-full min-w-[60rem] text-left text-[12.5px]">
								<thead>
									<tr className="border-b border-fork-line">
										<th className={th}>When</th>
										<th className={th}>What changed</th>
										<th className={th}>Student</th>
										<th className={th}>By</th>
										<th className={th}>Re-processing</th>
									</tr>
								</thead>
								<tbody>
									{data.changes.map((c) => (
										<Fragment key={c.id}>
											<tr className="cursor-pointer border-t border-fork-line first:border-t-0 hover:bg-fork-soft" onClick={() => setOpen(open === c.id ? null : c.id)}>
												<td className={`${td} whitespace-nowrap`}>{when(c.created_at)}</td>
												<td className={td}>
													<span className="font-semibold">{c.summary}</span>
													{c.reason && <p className="text-[11px] text-fork-muted">Why: {c.reason}</p>}
												</td>
												<td className={td}>{c.student_id ? <Link to={`/admin/students/${c.student_id}`} onClick={(e) => e.stopPropagation()} className="underline decoration-fork-line underline-offset-4">{c.student ?? `#${c.student_id}`}</Link> : "—"}</td>
												<td className={td}>
													{c.actor ?? "—"}
													<p className="text-[11px] text-fork-muted">{SOURCES[c.source] ?? c.source}</p>
												</td>
												<td className={td}>
													<span className="flex flex-wrap items-center gap-2">
														<StatusChip status={c.status} />
														<span className="text-[11px] text-fork-muted">{resultLine(c)}</span>
														{c.status === "failed" && (
															<Button size="sm" variant="secondary" onClick={(e) => (e.stopPropagation(), void retry(c))}>
																Retry
															</Button>
														)}
													</span>
												</td>
											</tr>
											{open === c.id && (
												<tr className="bg-fork-soft">
													<td colSpan={5} className="px-4 py-3">
														<div className="grid gap-3 text-[11.5px] md:grid-cols-3">
															<Json title="Before" value={c.before} />
															<Json title="After" value={c.after} />
															<Json title="Re-processing" value={c.error ? { error: c.error, ...c.result } : c.result} />
														</div>
													</td>
												</tr>
											)}
										</Fragment>
									))}
								</tbody>
							</table>
						</div>
					)}
				</Card>
			)}
		</div>
	);
}

function resultLine(c: DataChange): string {
	if (c.error) return c.error.slice(0, 120);
	const r = c.result ?? {};
	if (typeof r.students_queued === "number") return `catalogue v${r.generation}; ${r.students_queued} student${r.students_queued === 1 ? "" : "s"} re-checked`;
	if (typeof r.plan === "string") return `roadmap: ${r.plan}`;
	if (typeof r.note === "string") return r.note;
	return c.status === "pending" ? "waiting for the listener" : "";
}

function Json({ title, value }: { title: string; value: unknown }) {
	return (
		<div>
			<p className="mb-1 font-bold uppercase tracking-[0.09em] text-fork-muted">{title}</p>
			<pre className="max-h-64 overflow-auto rounded-[10px] bg-white p-2 font-map-mono whitespace-pre-wrap">{value ? JSON.stringify(value, null, 1) : "—"}</pre>
		</div>
	);
}
