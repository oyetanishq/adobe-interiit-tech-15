/**
 * The ranking pop-up for one elective slot: every course on offer in the student's order of preference, first choice
 * first. Drag a course by its grip (or anywhere on the row with a mouse) to a new place, or use its arrow buttons from
 * the keyboard; the list reorders as the course passes the middle of another. "Save ranking" stores the whole list in the backend
 * (PUT /api/me/acads/planning/preferences/{slot}). Each course shows its credits, department, class times, any
 * clash with the semester's courses, and its goal fit (api/fit.py, F-041): a band, with the sentence and the two goal
 * skills behind it. Editable only while planning is open.
 */
import { useEffect, useRef, useState, type PointerEvent as ReactPointerEvent } from "react";
import { ArrowDown, ArrowUp, ChevronsUp, GripVertical } from "lucide-react";
import { acadsApi, fitLabel, meetingTimes, type AcadsView, type ElectiveSlot, type GoalFit } from "@/lib/acads";
import { clashesWith, slotLabel, startingOrder } from "@/lib/semester/sections";
import { toast } from "@/lib/toast";
import SemesterDialog from "./dialog";

export default function RankingDialog({ slot, view, editable, onClose, onSaved }: { slot: ElectiveSlot; view: AcadsView; editable: boolean; onClose: () => void; onSaved: () => void }) {
	const [order, setOrder] = useState(() => startingOrder(slot));
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string>();
	const byId = new Map(slot.options.map((option) => [option.course_id, option]));
	const saved = slot.preference?.join() === order.join();

	const move = (from: number, to: number) =>
		setOrder((list) => {
			if (to < 0 || to >= list.length) return list;
			const next = [...list];
			const [item] = next.splice(from, 1);
			next.splice(to, 0, item);
			return next;
		});

	// Drag and drop with pointer events, so a mouse, a pen and a finger all work. While a course is held, its new place
	// is the number of other rows whose middle lies above the pointer.
	const listRef = useRef<HTMLOListElement>(null);
	const [dragging, setDragging] = useState<string | null>(null);
	// the course last dropped, so a screen reader hears where it went
	const [dropped, setDropped] = useState<string | null>(null);
	const announce = dropped && !dragging ? `${byId.get(dropped)?.name ?? dropped} is now number ${order.indexOf(dropped) + 1}.` : "";
	useEffect(() => {
		if (!dragging) return;
		const onMove = (event: PointerEvent) => {
			// near the pop-up's top or bottom edge, scroll it so a course can travel the whole list
			const dialog = listRef.current?.closest("dialog");
			if (dialog) {
				const edge = dialog.getBoundingClientRect();
				if (event.clientY < edge.top + 56) dialog.scrollBy(0, -14);
				else if (event.clientY > edge.bottom - 56) dialog.scrollBy(0, 14);
			}
			const rows = [...(listRef.current?.querySelectorAll<HTMLLIElement>(":scope > li") ?? [])];
			const others = rows.filter((row) => row.dataset.id !== dragging);
			const target = others.filter((row) => {
				const box = row.getBoundingClientRect();
				return box.top + box.height / 2 < event.clientY;
			}).length;
			setOrder((list) => {
				const from = list.indexOf(dragging);
				if (from === target || from < 0) return list;
				const next = list.filter((id) => id !== dragging);
				next.splice(target, 0, dragging);
				return next;
			});
		};
		const onUp = () => {
			setDropped(dragging);
			setDragging(null);
		};
		window.addEventListener("pointermove", onMove);
		window.addEventListener("pointerup", onUp);
		window.addEventListener("pointercancel", onUp);
		return () => {
			window.removeEventListener("pointermove", onMove);
			window.removeEventListener("pointerup", onUp);
			window.removeEventListener("pointercancel", onUp);
		};
	}, [dragging]);

	function startDrag(event: ReactPointerEvent<HTMLElement>, id: string, fromHandle: boolean) {
		if (!editable || busy || event.button !== 0) return;
		if (!fromHandle && (event.pointerType !== "mouse" || (event.target as HTMLElement).closest("button"))) return;
		event.preventDefault();
		setDragging(id);
	}

	async function save() {
		setBusy(true);
		setError(undefined);
		try {
			await acadsApi.saveRanking(slot.slot_id, order);
			toast(`Your ${slotLabel(slot)} ranking is saved.`);
			onSaved();
			onClose();
		} catch (err) {
			setError(err instanceof Error ? err.message : "Couldn’t save your ranking");
		} finally {
			setBusy(false);
		}
	}

	return (
		<SemesterDialog wide term={`${slotLabel(slot)} · ${slot.credits} credits`} title={`Rank the courses for ${slot.name}`} onClose={onClose}>
			<p className="sp-rank-intro">Put every course in your order of preference, your first choice at the top. The institute allots one of them; this list is what you'd like.</p>
			<ol ref={listRef} className="sp-rank-list">
				{order.map((id, index) => {
					const course = byId.get(id);
					if (!course) return null;
					const clash = clashesWith(course.sessions, view);
					return (
						<li
							key={id}
							data-id={id}
							className={[index === 0 && "is-first", dragging === id && "is-dragging", editable && "is-draggable"].filter(Boolean).join(" ") || undefined}
							onPointerDown={(event) => startDrag(event, id, false)}
						>
							{editable && (
								<span
									className="sp-rank-grip"
									role="presentation"
									title="Drag to reorder"
									onPointerDown={(event) => {
										event.stopPropagation();
										startDrag(event, id, true);
									}}
								>
									<GripVertical size={16} aria-hidden />
								</span>
							)}
							<span className="sp-rank-number" aria-hidden>
								{index + 1}
							</span>
							<div className="sp-rank-main">
								<small>
									<b>{course.course_id}</b> · {course.credits} credits · {course.department}
								</small>
								<strong>{course.name}</strong>
								<div className="sp-tags">
									<span>{course.sessions.length ? meetingTimes(course.sessions).join(" · ") : "Class times not out yet"}</span>
									{clash.length > 0 && <span className="sp-clash">Clashes with {clash.map((c) => `${c.course_id} (${c.minutes} min a week)`).join(", ")}</span>}
									<FitChip fit={course.fit} />
									{slot.chosen?.course_id === id && <span>On your roadmap</span>}
								</div>
								<p className="sp-fit-why">{course.fit.why}</p>
							</div>
							{editable && (
								<div className="sp-rank-tools" role="group" aria-label={`Move ${course.name}`}>
									<button type="button" aria-label={`Move ${course.name} to the top`} disabled={index === 0} onClick={() => move(index, 0)}>
										<ChevronsUp size={14} aria-hidden />
									</button>
									<button type="button" aria-label={`Move ${course.name} up`} disabled={index === 0} onClick={() => move(index, index - 1)}>
										<ArrowUp size={14} aria-hidden />
									</button>
									<button type="button" aria-label={`Move ${course.name} down`} disabled={index === order.length - 1} onClick={() => move(index, index + 1)}>
										<ArrowDown size={14} aria-hidden />
									</button>
								</div>
							)}
						</li>
					);
				})}
			</ol>
			<p className="sr-only" aria-live="polite">
				{announce}
			</p>
			{error && (
				<p className="sp-rank-error" role="alert">
					{error}
				</p>
			)}
			<div className="sp-actions sp-rank-actions">
				{editable ? (
					<>
						<button type="button" className="sp-primary" disabled={busy || saved} onClick={() => void save()}>
							{busy ? "Saving…" : saved ? "Saved" : slot.preference ? "Save changes" : "Save ranking"}
						</button>
						<button type="button" onClick={onClose}>
							{saved ? "Close" : "Cancel"}
						</button>
					</>
				) : (
					<>
						<span className="sp-note">Planning is closed, so this ranking can’t be changed now.</span>
						<button type="button" onClick={onClose}>
							Close
						</button>
					</>
				)}
			</div>
		</SemesterDialog>
	);
}

/** The goal-fit band as a chip: green for high or medium, plain for low, dashed when it can't be scored */
function FitChip({ fit }: { fit: GoalFit }) {
	const tone = fit.band === "HIGH" || fit.band === "MEDIUM" ? "sp-goal" : fit.band === "INSUFFICIENT_DATA" ? "sp-unknown" : undefined;
	return (
		<span className={tone} title={fit.reasons.length ? `Mostly ${fit.reasons.map((r) => r.name).join(" and ")}` : fit.why}>
			{fitLabel(fit)}
			{fit.score !== null && ` · ${Math.round(100 * fit.score)}%`}
		</span>
	);
}
