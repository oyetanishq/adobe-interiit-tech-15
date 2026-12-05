/**
 * A circle's library (docs/community/study-circles.md, "Circle Library"): links only (Drive, GitHub, videos…), no uploads.
 * Filter by kind; the person who added a link, or the owner, can remove it.
 */
import { useCallback, useEffect, useState } from "react";
import { BookOpen, ExternalLink, FileQuestion, FolderGit2, Link2, NotebookPen, Plus, PlayCircle, Trash2 } from "lucide-react";
import { Button, Dialog, ErrorNote, Field, Input, Loading, Select, TextArea } from "@/components/fork/ui";
import { toast } from "@/lib/toast";
import { ago, circlesApi, firstName, LINK_KINDS, message, tone, type CircleDetail, type Link, type LinkKind } from "@/lib/circles";
import { Empty, type Bus } from "./parts";

const KIND_ICON: Record<LinkKind, typeof Link2> = {
	notes: NotebookPen,
	past_questions: FileQuestion,
	revision: BookOpen,
	project: FolderGit2,
	video: PlayCircle,
	other: Link2,
};

function host(url: string): string {
	try {
		return new URL(url).hostname.replace(/^www\./, "");
	} catch {
		return url;
	}
}

export default function Library({ circle, bus, resync, onChange }: { circle: CircleDetail; bus: Bus; resync: number; onChange: () => void }) {
	const [links, setLinks] = useState<Link[] | null>(null);
	const [kind, setKind] = useState<LinkKind | "">("");
	const [adding, setAdding] = useState(false);
	const [error, setError] = useState("");
	const t = tone(circle.color);

	const load = useCallback(() => circlesApi.links(circle.id).then(setLinks).catch((e) => setError(message(e))), [circle.id]);
	useEffect(() => void load(), [load, resync, circle.blocked.length]);
	useEffect(() => bus.on((e) => e.type === "links" && void load()), [bus, load]);

	const shown = links?.filter((l) => !kind || l.kind === kind) ?? [];
	const kinds = [...new Set(links?.map((l) => l.kind) ?? [])];

	return (
		<section className="flex flex-col gap-4" aria-label="Library">
			<div className="flex flex-wrap items-center justify-between gap-3">
				<div className="flex flex-wrap gap-1" role="group" aria-label="Filter by kind">
					{(["", ...kinds] as (LinkKind | "")[]).map((k) => (
						<button
							key={k || "all"}
							type="button"
							aria-pressed={kind === k}
							onClick={() => setKind(k)}
							className={`cursor-pointer rounded-full px-3 py-1.5 text-[11.5px] font-semibold transition-colors ${kind === k ? "bg-fork-ink text-white" : "bg-fork-soft text-fork-muted hover:text-fork-ink"}`}
						>
							{k ? LINK_KINDS[k] : `All · ${links?.length ?? 0}`}
						</button>
					))}
				</div>
				<Button size="sm" onClick={() => setAdding(true)}>
					<Plus size={13} /> Add a link
				</Button>
			</div>
			{error && <ErrorNote>{error}</ErrorNote>}
			{!links ? (
				<Loading />
			) : shown.length === 0 ? (
				<Empty title="The library is empty">Share notes, past papers or a good video as a link: Google Drive, GitHub, YouTube, anything with a web address.</Empty>
			) : (
				<ul className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
					{shown.map((l) => {
						const Icon = KIND_ICON[l.kind];
						const canRemove = l.author?.id === circle.me || circle.my_role === "owner";
						return (
							<li key={l.id} className="group relative flex flex-col rounded-[20px] border border-fork-line bg-white p-5 transition-shadow hover:shadow-[0_10px_28px_light-dark(#1a1f2c0d,#d2daec0d)]">
								<div className="flex items-start gap-3">
									<span className="grid size-10 flex-none place-items-center rounded-[12px]" style={{ background: t.wash, color: t.ink }}>
										<Icon size={18} strokeWidth={1.7} />
									</span>
									<div className="min-w-0 flex-1">
										<p className="text-[10.5px] font-bold tracking-[0.06em] text-fork-muted uppercase">{LINK_KINDS[l.kind]}</p>
										<a href={l.url} target="_blank" rel="noopener noreferrer nofollow" className="mt-0.5 block text-[14.5px] leading-snug font-semibold after:absolute after:inset-0 after:content-[''] hover:underline">
											{l.title}
										</a>
										<p className="mt-0.5 inline-flex items-center gap-1 text-[11.5px] text-fork-muted">
											{host(l.url)} <ExternalLink size={10} />
										</p>
									</div>
								</div>
								{l.note && <p className="mt-3 line-clamp-3 text-[12.5px] leading-relaxed text-fork-muted">{l.note}</p>}
								<div className="mt-auto flex items-center gap-2 pt-4 text-[11px] text-fork-muted">
									<span className="ml-auto whitespace-nowrap">
										{firstName(l.author?.name)} · {ago(l.created_at)}
									</span>
									{canRemove && (
										<button
											type="button"
											aria-label={`Remove ${l.title}`}
											title="Remove"
											className="relative z-10 grid size-7 cursor-pointer place-items-center rounded-full opacity-0 transition-opacity group-hover:opacity-100 hover:bg-fork-hover focus-visible:opacity-100"
											onClick={async () => {
												if (!window.confirm(`Remove “${l.title}” from the library?`)) return;
												try {
													await circlesApi.removeLink(circle.id, l.id);
													setLinks((ls) => ls && ls.filter((x) => x.id !== l.id));
													onChange();
												} catch (e) {
													toast(message(e));
												}
											}}
										>
											<Trash2 size={13} />
										</button>
									)}
								</div>
							</li>
						);
					})}
				</ul>
			)}
			<AddLink
				open={adding}
				onClose={() => setAdding(false)}
				onAdd={async (l) => {
					const made = await circlesApi.addLink(circle.id, l);
					setLinks((ls) => [made, ...(ls ?? []).filter((x) => x.id !== made.id)]);
					setAdding(false);
					onChange();
				}}
			/>
		</section>
	);
}

function AddLink({ open, onClose, onAdd }: { open: boolean; onClose: () => void; onAdd: (l: { title: string; url: string; kind: LinkKind; note: string; topic: string | null }) => Promise<void> }) {
	const [d, setD] = useState({ title: "", url: "", kind: "notes" as LinkKind, note: "" });
	const [error, setError] = useState("");
	const [busy, setBusy] = useState(false);
	return (
		<Dialog open={open} onClose={onClose} title="Add a link">
			<form
				className="flex flex-col gap-3.5"
				onSubmit={async (e) => {
					e.preventDefault();
					setBusy(true);
					setError("");
					try {
						await onAdd({ ...d, url: d.url.trim(), topic: null });
						setD({ title: "", url: "", kind: "notes", note: "" });
					} catch (err) {
						setError(message(err));
					} finally {
						setBusy(false);
					}
				}}
			>
				<Field label="Link" hint="Make sure the circle can open it (for Drive: “Anyone with the link”).">
					<Input type="url" required value={d.url} onChange={(e) => setD({ ...d, url: e.target.value })} placeholder="https://" />
				</Field>
				<Field label="Title">
					<Input required maxLength={120} value={d.title} onChange={(e) => setD({ ...d, title: e.target.value })} placeholder="Heat transfer · unit 3 notes" />
				</Field>
				<Field label="Kind">
					<Select value={d.kind} onChange={(e) => setD({ ...d, kind: e.target.value as LinkKind })}>
						{Object.entries(LINK_KINDS).map(([k, v]) => (
							<option key={k} value={k}>
								{v}
							</option>
						))}
					</Select>
				</Field>
				<Field label="Why it's useful (optional)">
					<TextArea rows={2} maxLength={280} value={d.note} onChange={(e) => setD({ ...d, note: e.target.value })} />
				</Field>
				{error && <ErrorNote>{error}</ErrorNote>}
				<div className="flex justify-end gap-2">
					<Button variant="ghost" onClick={onClose}>
						Cancel
					</Button>
					<Button type="submit" disabled={busy || !d.title.trim() || !d.url.trim()}>
						Add to library
					</Button>
				</div>
			</form>
		</Dialog>
	);
}
