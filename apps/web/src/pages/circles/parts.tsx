/**
 * Study Circles' shared pieces (docs/community/study-circles.md): the seat ring (members sitting around a circle, empty seats
 * dashed), faces, the circle's accent tones, and the create and ask-to-join dialogs.
 */
import { useState, type ReactNode } from "react";
import { Globe2, Lock } from "lucide-react";
import Avatar from "@/components/avatar";
import { Button, Dialog, ErrorNote, Field, Input, Select, TextArea } from "@/components/fork/ui";
import { toast } from "@/lib/toast";
import { GOALS, message, tone, type CircleDraft, type Goal, type LiveEvent, type Person } from "@/lib/circles";

/** How the room hands live events to the open tab: subscribe, and get back an unsubscribe. */
export type Bus = { on: (fn: (e: LiveEvent) => void) => () => void };

/** A person's round photo or initials, at any size. */
export function Face({ person, size = 32, ring }: { person: Pick<Person, "id" | "name" | "avatar">; size?: number; ring?: string }) {
	return (
		<span style={{ width: size, height: size, fontSize: Math.max(9, size * 0.34), boxShadow: ring ? `0 0 0 2px light-dark(#fff, #161616), 0 0 0 3.5px ${ring}` : undefined }} className="inline-grid flex-none place-items-center overflow-hidden rounded-full bg-fork-sand font-bold text-fork-clay">
			<Avatar user={person} className="grid size-full place-items-center [&>img]:size-full [&>img]:object-cover" />
		</span>
	);
}

/**
 * Members around a circle, in seat order (owner first); free seats dashed. The middle says how full it is.
 * `held` seats (invites still waiting) are drawn dotted.
 */
export function SeatRing({ members, size, color, diameter = 108, held = 0, label = true }: { members: Pick<Person, "id" | "name" | "avatar">[]; size: number; color: number; diameter?: number; held?: number; label?: boolean }) {
	const t = tone(color);
	// seats shrink as there are more of them, so 7 or 8 never overlap: 90% of the gap between neighbours, at most 30% of the ring
	const gap = Math.sin(Math.PI / size);
	const seat = Math.round(Math.min(diameter * 0.3, (0.9 * diameter * gap) / (1 + 0.9 * gap)));
	const r = diameter / 2 - seat / 2;
	const seats = Array.from({ length: size }, (_, i) => {
		const a = -Math.PI / 2 + (i * 2 * Math.PI) / size;
		return { x: diameter / 2 + r * Math.cos(a) - seat / 2, y: diameter / 2 + r * Math.sin(a) - seat / 2 };
	});
	return (
		<div className="relative flex-none" style={{ width: diameter, height: diameter }} role="img" aria-label={`${members.length} of ${size} seats taken`}>
			<span className="absolute rounded-full" style={{ inset: seat / 2, background: t.wash, border: `1.5px solid ${t.line}` }} />
			{label && (
				<span className="absolute inset-0 grid place-items-center text-center leading-none" style={{ color: t.ink }}>
					<span>
						<b className="block font-fork text-[length:var(--n)] font-semibold tracking-tight" style={{ ["--n" as string]: `${Math.round(diameter * 0.17)}px` }}>
							{members.length}/{size}
						</b>
					</span>
				</span>
			)}
			{seats.map((p, i) => {
				const who = members[i];
				const dashed = i >= members.length;
				const isHeld = dashed && i < members.length + held;
				return (
					<span key={i} className="absolute" style={{ left: p.x, top: p.y }}>
						{who ? (
							<Face person={who} size={seat} ring="light-dark(#fff, #161616)" />
						) : (
							<span className="block rounded-full bg-white" style={{ width: seat, height: seat, border: `1.5px ${isHeld ? "dotted" : "dashed"} ${t.line}` }} />
						)}
					</span>
				);
			})}
		</div>
	);
}

export function GoalTag({ goal, color }: { goal: Goal; color: number }) {
	const t = tone(color);
	return (
		<span className="inline-flex items-center rounded-full px-2.5 py-[3px] text-[10.5px] font-semibold" style={{ background: t.wash, color: t.ink }}>
			{GOALS[goal]}
		</span>
	);
}

export function VisibilityTag({ visibility }: { visibility: "open" | "private" }) {
	return (
		<span className="inline-flex items-center gap-1 text-[11px] font-medium text-fork-muted">
			{visibility === "open" ? <Globe2 size={12} aria-hidden /> : <Lock size={12} aria-hidden />}
			{visibility === "open" ? "Open" : "Private"}
		</span>
	);
}

export function SectionTitle({ children, aside }: { children: ReactNode; aside?: ReactNode }) {
	return (
		<div className="flex flex-wrap items-end justify-between gap-3">
			<h2 className="fork-display text-[26px] text-fork-ink">{children}</h2>
			{aside}
		</div>
	);
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
	return (
		<div className="rounded-[17px] border border-dashed border-fork-line px-6 py-8 text-center">
			<p className="text-[14px] font-semibold text-fork-ink">{title}</p>
			{children && <div className="mx-auto mt-1.5 max-w-[420px] text-[12.5px] leading-relaxed text-fork-muted">{children}</div>}
		</div>
	);
}

/** Create a circle, or (with `initial`) edit one: name, what it's for, size and who can find it. */
export function CircleForm({ initial, submitLabel, onSubmit, minSize = 3 }: { initial?: CircleDraft; submitLabel: string; onSubmit: (d: CircleDraft) => Promise<void>; minSize?: number }) {
	const [d, setD] = useState<CircleDraft>(initial ?? { name: "", about: "", goal: "career", size: 5, visibility: "open" });
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState("");
	const set = <K extends keyof CircleDraft>(k: K, v: CircleDraft[K]) => setD((x) => ({ ...x, [k]: v }));
	return (
		<form
			className="flex flex-col gap-4"
			onSubmit={async (e) => {
				e.preventDefault();
				setBusy(true);
				setError("");
				try {
					await onSubmit(d);
				} catch (err) {
					setError(message(err));
				} finally {
					setBusy(false);
				}
			}}
		>
			<Field label="Name">
				<Input value={d.name} onChange={(e) => set("name", e.target.value)} maxLength={60} required placeholder="e.g. DSA before placements" />
			</Field>
			<Field label="What it's for" hint="One or two lines, so people know if it fits them.">
				<TextArea rows={2} value={d.about} onChange={(e) => set("about", e.target.value)} maxLength={280} placeholder="Two problems a day until placements…" />
			</Field>
			<div className="grid grid-cols-2 gap-3">
				<Field label="Focus">
					<Select value={d.goal} onChange={(e) => set("goal", e.target.value as Goal)}>
						{Object.entries(GOALS).map(([k, v]) => (
							<option key={k} value={k}>
								{v}
							</option>
						))}
					</Select>
				</Field>
				<Field label="Seats">
					<Select value={d.size} onChange={(e) => set("size", Number(e.target.value))}>
						{[3, 4, 5, 6, 7, 8].filter((n) => n >= minSize).map((n) => (
							<option key={n} value={n}>
								{n} people
							</option>
						))}
					</Select>
				</Field>
			</div>
			<fieldset className="flex flex-col gap-2">
				<legend className="mb-1.5 text-[12px] font-semibold">Who can find it</legend>
				{(
					[
						["open", "Open", "Shown in Discover. Anyone in your college can ask to join; you decide."],
						["private", "Private", "Hidden. Only people you invite can join."],
					] as const
				).map(([v, title, text]) => (
					<label key={v} className={`flex cursor-pointer items-start gap-3 rounded-[13px] border px-3.5 py-3 ${d.visibility === v ? "border-fork-ink bg-fork-soft" : "border-fork-line"}`}>
						<input type="radio" name="visibility" className="mt-0.5 accent-fork-ink" checked={d.visibility === v} onChange={() => set("visibility", v)} />
						<span>
							<span className="flex items-center gap-1.5 text-[13px] font-semibold">
								{v === "open" ? <Globe2 size={13} /> : <Lock size={13} />} {title}
							</span>
							<span className="text-[12px] text-fork-muted">{text}</span>
						</span>
					</label>
				))}
			</fieldset>
			{error && <ErrorNote>{error}</ErrorNote>}
			<div className="flex justify-end">
				<Button type="submit" disabled={busy || !d.name.trim()}>
					{submitLabel}
				</Button>
			</div>
		</form>
	);
}

export function AskDialog({ name, open, onClose, onSend }: { name: string; open: boolean; onClose: () => void; onSend: (note: string) => Promise<void> }) {
	const [note, setNote] = useState("");
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState("");
	return (
		<Dialog open={open} onClose={onClose} title={`Ask to join`}>
			<p className="text-fork-muted">
				The owner of <b className="text-fork-ink">{name}</b> sees your request and your note, and decides.
			</p>
			<div className="mt-4 flex flex-col gap-3">
				<Field label="A short note (optional)" hint="What you'd bring, or what you're hoping to get help with.">
					<TextArea rows={3} maxLength={200} value={note} onChange={(e) => setNote(e.target.value)} placeholder="I'm preparing for placements too and I'm good at DP…" />
				</Field>
				{error && <ErrorNote>{error}</ErrorNote>}
				<div className="flex justify-end gap-2">
					<Button variant="ghost" onClick={onClose}>
						Cancel
					</Button>
					<Button
						disabled={busy}
						onClick={async () => {
							setBusy(true);
							setError("");
							try {
								await onSend(note.trim());
								setNote("");
							} catch (e) {
								setError(message(e));
							} finally {
								setBusy(false);
							}
						}}
					>
						Send request
					</Button>
				</div>
			</div>
		</Dialog>
	);
}

export function ReportDialog({ open, onClose, onSend, about }: { open: boolean; onClose: () => void; onSend: (note: string) => Promise<void>; about: string }) {
	const [note, setNote] = useState("");
	const [error, setError] = useState("");
	return (
		<Dialog open={open} onClose={onClose} title="Report">
			<p className="text-fork-muted">Tell us what's wrong with {about}. The admins read every report; the person isn't told who sent it.</p>
			<div className="mt-4 flex flex-col gap-3">
				<TextArea rows={3} maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} placeholder="What happened?" aria-label="What happened" />
				{error && <ErrorNote>{error}</ErrorNote>}
				<div className="flex justify-end gap-2">
					<Button variant="ghost" onClick={onClose}>
						Cancel
					</Button>
					<Button
						disabled={!note.trim()}
						onClick={async () => {
							try {
								await onSend(note.trim());
								setNote("");
								onClose();
								toast("Report sent. Thank you.");
							} catch (e) {
								setError(message(e));
							}
						}}
					>
						Send report
					</Button>
				</div>
			</div>
		</Dialog>
	);
}

