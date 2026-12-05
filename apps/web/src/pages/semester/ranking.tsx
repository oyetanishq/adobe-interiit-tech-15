/**
 * The ranking pop-up for one elective slot: every course on offer in the student's order of preference, first choice
 * first. Drag a course by its grip (or anywhere on the row with a mouse) to a new place, or use its arrow buttons from
 * the keyboard; the list reorders as the course passes the middle of another. "Save ranking" stores the whole list in the backend
 * (PUT /api/me/acads/planning/preferences/{slot}). Each course shows its credits, department, class times, any
 * clash with the semester's courses, and its goal fit (api/fit.py, F-041): a band, with the sentence and the two goal
 * skills behind it. Editable only while planning is open.
 *
 * The pop-up has two halves. The left one is the ranking: it starts in the saved ranking, or in goal-fit order when
 * there is none, and a sort (goal fit, rating, lightest workload, no attendance policy, grades) reorders it around the
 * courses the student locked, which keep their places (lib/semester/ranking-sort.ts). Picking a course shows, on the
 * right, what past students found in it (./course-details.tsx).
 */
import { useEffect, useRef, useState, type PointerEvent as ReactPointerEvent } from "react";
import { ArrowDown, ArrowUp, ChevronsUp, GripVertical, Lock, LockOpen } from "lucide-react";
import { acadsApi, fitLabel, hoursLabel, meetingTimes, type AcadsView, type ElectiveSlot, type GoalFit } from "@/lib/acads";
import { SORTS, sortAround, type SortKey } from "@/lib/semester/ranking-sort";
import { clashesWith, slotLabel, startingOrder } from "@/lib/semester/sections";
import CourseDetails from "./course-details";
import { toast } from "@/lib/toast";
import SemesterDialog from "./dialog";

export default function RankingDialog({ slot, view, editable, onClose, onSaved }: { slot: ElectiveSlot; view: AcadsView; editable: boolean; onClose: () => void; onSaved: () => void }) {
	const byId = new Map(slot.options.map((option) => [option.course_id, option]));
	const hasSaved = Boolean(slot.preference?.length);
	const [sort, setSort] = useState<SortKey>(hasSaved ? "saved" : "fit");
	const [locked, setLocked] = useState<ReadonlySet<string>>(new Set());
	const [order, setOrder] = useState(() => (hasSaved ? startingOrder(slot) : sortAround(startingOrder(slot), new Set(), "fit", byId)));
	const [selected, setSelected] = useState(() => order[0]);
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string>();
	const saved = slot.preference?.join() === order.join();
	const sorts = SORTS.filter((s) => s.key !== "saved" || hasSaved);

	function changeSort(key: SortKey) {
		setSort(key);
		setOrder((list) => sortAround(list, locked, key, byId, slot.preference));
	}
	// stacked on a narrow screen, the details are below the list: bring them into view
	const rightRef = useRef<HTMLDivElement>(null);
	function pick(id: string) {
		setSelected(id);
		if (window.matchMedia("(max-width: 900px)").matches) requestAnimationFrame(() => rightRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }));
	}
	function toggleLock(id: string) {
		setLocked((set) => {
			const next = new Set(set);
			if (!next.delete(id)) next.add(id);
			return next;
		});
	}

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
			// near the list's top or bottom edge, scroll it so a course can travel the whole list (only the list scrolls)
			const list = listRef.current;
			if (list) {
				const edge = list.getBoundingClientRect();
				if (event.clientY < edge.top + 40) list.scrollBy(0, -14);
				else if (event.clientY > edge.bottom - 40) list.scrollBy(0, 14);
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
		<SemesterDialog wide dismissable term={`${slotLabel(slot)} · ${slot.credits} credits`} title={`Rank the courses for ${slot.name}`} onClose={onClose}>
			<div className="sp-rank-split">
				<div className="sp-rank-left">
					<div className="sp-rank-top">
						<p className="sp-rank-intro">Put every course in your order of preference, your first choice at the top. The institute allots one of them; this list is what you'd like. Pick a course to see what past students found.</p>
						{editable && (
							<div className="sp-rank-sort">
								<label>
									<span>Sort by</span>
									<select value={sort} onChange={(e) => changeSort(e.target.value as SortKey)}>
										{sorts.map((s) => (
											<option key={s.key} value={s.key}>
												{s.label}
											</option>
										))}
									</select>
								</label>
								<span className="sp-note">{locked.size ? `${locked.size} locked: ${locked.size === 1 ? "it keeps its" : "they keep their"} place.` : "Lock a course to keep its place when you sort."}</span>
							</div>
						)}
					</div>
					<ol ref={listRef} className="sp-rank-list">
						{order.map((id, index) => {
							const course = byId.get(id);
							if (!course) return null;
							const clash = clashesWith(course.sessions, view);
							return (
								<li
									key={id}
									data-id={id}
									className={[index === 0 && "is-first", dragging === id && "is-dragging", editable && "is-draggable", selected === id && "is-selected", locked.has(id) && "is-locked"].filter(Boolean).join(" ") || undefined}
									onPointerDown={(event) => startDrag(event, id, false)}
									onClick={(event) => {
										if (!(event.target as HTMLElement).closest("button")) pick(id);
									}}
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
										<strong>
											<button type="button" className="sp-rank-pick" aria-pressed={selected === id} onClick={() => pick(id)}>
												{course.name}
											</button>
										</strong>
										<div className="sp-tags">
											<span>{course.sessions.length ? meetingTimes(course.sessions).join(" · ") : "Class times not out yet"}</span>
											{clash.length > 0 && <span className="sp-clash">Clashes with {clash.map((c) => `${c.course_id} (${c.minutes} min a week)`).join(", ")}</span>}
											<FitChip fit={course.fit} />
											{course.guidance && (
												<span className="sp-goal" title={`${course.guidance.why}. Matched from the course name: check the syllabus.`}>
													For {course.guidance.goal}
												</span>
											)}
											{slot.chosen?.course_id === id && <span>On your roadmap</span>}
											{course.roadmap && course.roadmap.modules > 0 && (
												<span className="sp-goal" title="Studied in the course, not twice: these come off your roadmap">
													Teaches {course.roadmap.modules} roadmap {course.roadmap.modules === 1 ? "module" : "modules"} · {hoursLabel(course.roadmap.minutes)} off your roadmap
												</span>
											)}
											{course.stats?.rating != null && <span title={`${course.stats.reviews} reviews`}>★ {course.stats.rating.toFixed(1)}</span>}
											{course.stats?.hours != null && <span title="Median independent study a week, from reviews">{course.stats.hours} h a week</span>}
										</div>
										<p className="sp-fit-why">{course.fit.why}</p>
									</div>
									{editable && (
										<div className="sp-rank-tools" role="group" aria-label={`Move ${course.name}`}>
											<button
												type="button"
												className="sp-rank-lock"
												aria-pressed={locked.has(id)}
												aria-label={locked.has(id) ? `Unlock ${course.name}` : `Lock ${course.name} in place`}
												title={locked.has(id) ? "Locked: keeps its place when you sort" : "Lock its place"}
												onClick={() => toggleLock(id)}
											>
												{locked.has(id) ? <Lock size={14} aria-hidden /> : <LockOpen size={14} aria-hidden />}
											</button>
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
					<div className="sp-rank-foot">
						{error && (
							<p className="sp-rank-error" role="alert">
								{error}
							</p>
						)}
						{editable ? (
							<button type="button" className="sp-primary" disabled={busy || saved} onClick={() => void save()}>
								{busy ? "Saving…" : saved ? "Saved" : slot.preference ? "Save changes" : "Save ranking"}
							</button>
						) : (
							<p className="sp-note">Planning is closed, so this ranking can’t be changed now.</p>
						)}
					</div>
				</div>
				<div ref={rightRef} className="sp-rank-right">{byId.get(selected) && <CourseDetails course={byId.get(selected)!} />}</div>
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
