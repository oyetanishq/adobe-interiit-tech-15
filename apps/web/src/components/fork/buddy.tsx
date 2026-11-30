import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Bell, Check, Clock, X } from "lucide-react";
import { useNavigate } from "react-router";
import { buddyPortrait, buddySrc, faceCrop, type Animal, type Pose } from "@/lib/buddy";
import { calendarApi, type CalendarItem, type CalendarView, type RoadmapEntry } from "@/lib/calendar";
import { loadCalendarDone, toggleCalendarDone } from "@/lib/calendar-done";
import { dashboardApi } from "@/lib/dashboard";
import {
	currentMinutes,
	extractTimedReminders,
	loadNotifiedKeys,
	pendingRoadmapTasks,
	reminderStatus,
	saveNotifiedKeys,
	timeRangeLabel,
	type LiveAlert,
	type ReminderKind,
} from "@/lib/notifications";
import { useMyBuddy } from "@/lib/use-my-buddy";
import { iconButtonClass, type Look } from "@/lib/fork-styles";
import { toast, useToast } from "@/lib/toast";
import { useAuthStore } from "@/store/auth";

/**
 * The buddy in a pose, optionally saying something. `animal` defaults to the student's own buddy.
 * Decorative unless `label` is given: the words in the bubble carry the meaning.
 */
export function Buddy({ pose = "idle", animal, size = 144, say, look = "app", label, className = "" }: { pose?: Pose; animal?: Animal; size?: number; say?: ReactNode; look?: Look; label?: string; className?: string }) {
	const mine = useMyBuddy();
	const who = animal ?? mine;
	return (
		<figure className={`relative m-0 inline-flex flex-col items-center ${className}`}>
			{say && (
				<figcaption
					className={`relative mb-2 max-w-60 rounded-[14px] border px-3.5 py-2 text-[12px] leading-snug shadow-[0_6px_18px_#191d2912] ${look === "calm" ? "border-calm-line bg-calm-white text-calm-ink" : "border-fork-line bg-white text-fork-ink"}`}
				>
					{say}
					<span aria-hidden className={`absolute -bottom-[6px] left-6 size-3 rotate-45 border-r border-b ${look === "calm" ? "border-calm-line bg-calm-white" : "border-fork-line bg-white"}`} />
				</figcaption>
			)}
			<img src={buddySrc(pose, who)} alt={label ?? ""} width={size} height={size} decoding="async" className={`object-contain select-none ${look === "calm" ? "mix-blend-multiply" : ""}`} style={{ width: size, height: size }} draggable={false} />
		</figure>
	);
}

/** The round face from the companion picker. */
export function BuddyFace({ animal, size = 40, className = "" }: { animal?: Animal; size?: number; className?: string }) {
	const mine = useMyBuddy();
	const who = animal ?? mine;
	return (
		<span className={`relative block shrink-0 overflow-hidden rounded-full bg-[#f1eee4] ${className}`} style={{ width: size, height: size }} aria-hidden>
			<img src={buddyPortrait(who)} alt="" decoding="async" className="absolute top-0 block h-auto max-w-none" style={{ width: faceCrop(who).width, left: faceCrop(who).left }} draggable={false} />
		</span>
	);
}

/** The toast from lib/toast, bottom right. */
export function Toaster() {
	const { message, id, clear } = useToast();
	useEffect(() => {
		if (!message) return;
		const t = window.setTimeout(clear, 2800);
		return () => window.clearTimeout(t);
	}, [message, id, clear]);
	return (
		<div aria-live="polite" className="pointer-events-none fixed right-6 bottom-6 z-[70]">
			{message && <p className="rounded-[18px] bg-fork-ink px-[18px] py-[13px] text-[12px] text-white shadow-[0_12px_35px_#191d292b]">{message}</p>}
		</div>
	);
}

const KIND_DOT: Record<ReminderKind, string> = {
	class: "bg-[#93add2]",
	task: "bg-[#a996cc]",
	event: "bg-[#7fb3ae]",
};

/** The bell, top right. Monitors today's scheduled classes, tasks, events and roadmap work and triggers live notifications on time. */
export function NotificationBell({ onSemester }: { onSemester?: () => void }) {
	const user = useAuthStore((s) => s.user);
	const isStudent = user?.role === "student";
	const navigate = useNavigate();
	const [open, setOpen] = useState(false);
	const [schedule, setSchedule] = useState<CalendarView | null>(null);
	const [doneSet, setDoneSet] = useState<Set<string>>(() => loadCalendarDone(user?.id));
	const [nowMin, setNowMin] = useState(() => currentMinutes());
	const [alerts, setAlerts] = useState<LiveAlert[]>([]);
	const [unread, setUnread] = useState(0);
	const [permission, setPermission] = useState<NotificationPermission | "unsupported">(() =>
		typeof window !== "undefined" && "Notification" in window ? Notification.permission : "unsupported",
	);
	const box = useRef<HTMLDivElement>(null);
	const notifiedRef = useRef<Set<string>>(new Set());

	useEffect(() => {
		notifiedRef.current = user?.id ? loadNotifiedKeys(user.id) : new Set();
		setDoneSet(loadCalendarDone(user?.id));
		setAlerts([]);
		setUnread(0);
	}, [user?.id]);

	const loadSchedule = useCallback(async () => {
		if (!isStudent) return;
		setDoneSet(loadCalendarDone(user?.id));
		try {
			const data = await calendarApi.range();
			setSchedule(data);
		} catch {
			// Ignore transient fetch errors; will retry on next focus/poll.
		}
	}, [isStudent, user?.id]);

	useEffect(() => {
		if (!isStudent) return;
		void loadSchedule();
		const onRefresh = () => void loadSchedule();
		window.addEventListener("plan-changed", onRefresh);
		window.addEventListener("calendar-changed", onRefresh);
		window.addEventListener("focus", onRefresh);
		const poll = window.setInterval(() => void loadSchedule(), 120_000);
		return () => {
			window.removeEventListener("plan-changed", onRefresh);
			window.removeEventListener("calendar-changed", onRefresh);
			window.removeEventListener("focus", onRefresh);
			window.clearInterval(poll);
		};
	}, [isStudent, loadSchedule]);

	// Keep the local minute clock fresh every 5 seconds so scheduled alerts trigger right on time.
	useEffect(() => {
		if (!isStudent) return;
		const tick = () => setNowMin(currentMinutes());
		tick();
		const timer = window.setInterval(tick, 5_000);
		return () => window.clearInterval(timer);
	}, [isStudent]);

	const todayDay = useMemo(
		() => (schedule ? schedule.days.find((d) => d.date === schedule.today) : undefined),
		[schedule],
	);
	const timed = useMemo(
		() => (schedule ? extractTimedReminders(schedule.today, todayDay, doneSet) : []),
		[schedule, todayDay, doneSet],
	);
	const roadmapTodo = useMemo(() => pendingRoadmapTasks(todayDay), [todayDay]);

	// Trigger live notifications whenever a scheduled work item is starting now or within 10 minutes.
	useEffect(() => {
		if (!isStudent || !schedule || !user?.id) return;
		const seen = notifiedRef.current;
		const triggered: LiveAlert[] = [];

		for (const r of timed) {
			const diff = r.start - nowMin;
			const isActive = nowMin >= r.start && nowMin < r.end;
			const isSoon = diff > 0 && diff <= 10;

			if (isActive) {
				const fireKey = `${r.key}:start`;
				if (!seen.has(fireKey)) {
					seen.add(fireKey);
					triggered.push({
						id: fireKey,
						doneKey: r.doneKey,
						heading: nowMin === r.start ? "Time to start" : "Happening now",
						title: r.title,
						time: timeRangeLabel(r.start, r.end),
						kind: r.kind,
						date: schedule.today,
						item: r.item,
					});
				}
			} else if (isSoon) {
				const fireKey = `${r.key}:soon`;
				if (!seen.has(fireKey)) {
					seen.add(fireKey);
					triggered.push({
						id: fireKey,
						doneKey: r.doneKey,
						heading: `Starting in ${diff} min`,
						title: r.title,
						time: timeRangeLabel(r.start, r.end),
						kind: r.kind,
						date: schedule.today,
						item: r.item,
					});
				}
			}
		}

		if (triggered.length > 0) {
			saveNotifiedKeys(user.id, seen);
			setAlerts((prev) => [...triggered, ...prev].slice(0, 3));
			setUnread((prev) => prev + triggered.length);
			if (typeof window !== "undefined" && "Notification" in window && Notification.permission === "granted") {
				for (const alert of triggered) {
					try {
						new Notification(alert.title, {
							body: `${alert.heading} · ${alert.time}`,
							tag: alert.id,
						});
					} catch {
						// Ignore if browser blocks Notification constructor.
					}
				}
			}
		}
	}, [isStudent, schedule, timed, nowMin, user?.id]);

	// Auto-dismiss live floating alerts after 10 seconds.
	useEffect(() => {
		if (!alerts.length) return;
		const t = window.setTimeout(() => setAlerts((prev) => prev.slice(0, -1)), 10_000);
		return () => window.clearTimeout(t);
	}, [alerts]);

	useEffect(() => {
		if (!open) return;
		setUnread(0);
		const close = (e: MouseEvent | KeyboardEvent) => {
			if (e instanceof KeyboardEvent ? e.key === "Escape" : !box.current?.contains(e.target as Node)) setOpen(false);
		};
		window.addEventListener("mousedown", close);
		window.addEventListener("keydown", close);
		return () => {
			window.removeEventListener("mousedown", close);
			window.removeEventListener("keydown", close);
		};
	}, [open]);

	const activeCount = timed.filter((r) => {
		const s = reminderStatus(r, nowMin).state;
		return s === "now" || s === "soon";
	}).length;
	const badgeCount = Math.max(unread, activeCount);

	const completeTimedReminder = async (target: { item?: CalendarItem; doneKey?: string; title: string }, alertId?: string) => {
		if (target.item) {
			try {
				await calendarApi.tick(target.item.id, true);
				if (alertId) setAlerts((prev) => prev.filter((a) => a.id !== alertId));
				await loadSchedule();
				window.dispatchEvent(new Event("calendar-changed"));
				toast("Task completed.");
			} catch {
				toast("Couldn’t complete the task.");
			}
			return;
		}
		if (target.doneKey) {
			const { next } = toggleCalendarDone(user?.id, target.doneKey);
			setDoneSet(next);
			if (alertId) setAlerts((prev) => prev.filter((a) => a.id !== alertId));
			window.dispatchEvent(new Event("calendar-changed"));
			toast(`${target.title} marked complete.`);
		}
	};

	const completeRoadmapEntry = async (entry: RoadmapEntry) => {
		if (entry.kind === "extra") {
			setOpen(false);
			navigate(entry.route || "/");
			return;
		}
		if (entry.check) {
			setOpen(false);
			navigate(`/?check=${encodeURIComponent(entry.id)}`);
			return;
		}
		try {
			await dashboardApi.outcome(entry.id, "done");
			await loadSchedule();
			window.dispatchEvent(new Event("plan-changed"));
			window.dispatchEvent(new Event("calendar-changed"));
			toast("Activity completed.");
		} catch {
			toast("Couldn’t complete the activity.");
		}
	};

	const enableDesktopAlerts = async () => {
		if (typeof window === "undefined" || !("Notification" in window)) return;
		try {
			const res = await Notification.requestPermission();
			setPermission(res);
			if (res === "granted") toast("Desktop alerts enabled.");
		} catch {
			// Ignore permission errors.
		}
	};

	return (
		<div ref={box} className="relative">
			<button
				type="button"
				aria-label={badgeCount > 0 ? `Notifications (${badgeCount} active)` : "Notifications"}
				aria-expanded={open}
				onClick={() => setOpen(!open)}
				className={`${iconButtonClass} relative`}
			>
				<Bell size={16} />
				{badgeCount > 0 && (
					<span
						aria-hidden
						className="absolute -top-0.5 -right-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-[#4d6e9b] px-1 text-[10px] font-semibold leading-none text-white"
					>
						{badgeCount > 9 ? "9+" : badgeCount}
					</span>
				)}
			</button>

			{alerts.length > 0 && !open && (
				<div aria-live="polite" className="fixed top-14 right-4 z-[65] flex w-80 max-w-[calc(100vw-24px)] flex-col gap-2">
					{alerts.map((alert) => (
						<div
							key={alert.id}
							role="status"
							className="flex items-start gap-2.5 rounded-[14px] border border-[#d6e1f0] bg-[#f8fbff] p-3 text-fork-ink shadow-[0_10px_28px_#191d2914]"
						>
							<span className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-[#e8f0fb] text-[#3d5c86]">
								<Clock size={14} aria-hidden />
							</span>
							<div className="min-w-0 flex-1">
								<p className="text-[10.5px] font-semibold tracking-wide text-[#4c678d] uppercase">{alert.heading}</p>
								<p className="mt-0.5 truncate text-[12.5px] font-semibold text-fork-ink">{alert.title}</p>
								<p className="mt-0.5 text-[11px] text-fork-muted">{alert.time}</p>
								<div className="mt-2 flex items-center gap-2">
									<button
										type="button"
										className="text-[11px] font-semibold text-[#3a5780] hover:underline"
										onClick={() => {
											setAlerts((prev) => prev.filter((a) => a.id !== alert.id));
											navigate(`/calendar?view=day&date=${alert.date}`);
										}}
									>
										Open schedule
									</button>
									{(alert.item || alert.doneKey) && (
										<button
											type="button"
											className="inline-flex items-center gap-1 rounded-full border border-[#d5e0ee] bg-white px-2 py-0.5 text-[11px] font-medium text-fork-ink hover:bg-[#eef4fb]"
											onClick={() => void completeTimedReminder(alert, alert.id)}
										>
											<Check size={11} aria-hidden /> Mark done
										</button>
									)}
								</div>
							</div>
							<button
								type="button"
								aria-label="Dismiss notification"
								className="rounded-full p-1 text-fork-muted hover:bg-[#eaf0f8] hover:text-fork-ink"
								onClick={() => setAlerts((prev) => prev.filter((a) => a.id !== alert.id))}
							>
								<X size={13} aria-hidden />
							</button>
						</div>
					))}
				</div>
			)}

			{open && (
				<div role="dialog" aria-label="Notifications" className="absolute top-12 right-0 z-50 w-80 max-w-[calc(100vw-24px)] rounded-[17px] border border-fork-line bg-white p-4 shadow-[0_16px_40px_#191d2918]">
					<div className="flex items-center justify-between gap-2">
						<p className="text-[13px] font-semibold text-fork-ink">Notifications</p>
						{isStudent && permission === "default" && (
							<button
								type="button"
								className="text-[11px] font-medium text-[#436088] hover:underline"
								onClick={() => void enableDesktopAlerts()}
							>
								Enable desktop alerts
							</button>
						)}
					</div>

					{!isStudent ? (
						<p className="mt-1.5 text-[12px] text-fork-muted">You’re all caught up.</p>
					) : (
						<div className="mt-3 max-h-[60dvh] space-y-3 overflow-auto pr-0.5">
							{timed.length > 0 && (
								<div>
									<p className="mb-1.5 text-[10.5px] font-semibold tracking-wide text-fork-muted uppercase">Scheduled today</p>
									<ul className="space-y-1.5">
										{timed.map((r) => {
											const status = reminderStatus(r, nowMin);
											const isNow = status.state === "now";
											const isSoon = status.state === "soon";
											return (
												<li
													key={r.key}
													className={`flex items-center gap-2 rounded-[10px] border px-2.5 py-2 ${
														isNow
															? "border-[#cfdcf0] bg-[#f2f7fe]"
															: isSoon
																? "border-[#e2dcf0] bg-[#f7f4fc]"
																: "border-[#eceef2] bg-[#fafbfc]"
													}`}
												>
													<span className={`h-2 w-2 shrink-0 rounded-full ${KIND_DOT[r.kind]}`} aria-hidden />
													<button
														type="button"
														className="min-w-0 flex-1 text-left"
														onClick={() => {
															setOpen(false);
															navigate(`/calendar?view=day&date=${schedule?.today ?? ""}`);
														}}
													>
														<span className="block truncate text-[12px] font-semibold text-fork-ink">{r.title}</span>
														<span className="block text-[10.5px] text-fork-muted">
															{timeRangeLabel(r.start, r.end)} · {r.subtitle}
														</span>
													</button>
													<span
														className={`shrink-0 rounded-full px-2 py-0.5 text-[10px] font-semibold ${
															isNow
																? "bg-[#e2ecfb] text-[#355682]"
																: isSoon
																	? "bg-[#ece5fa] text-[#55447a]"
																	: "bg-[#eff1f5] text-fork-muted"
														}`}
													>
														{status.label}
													</span>
													{(r.item || r.doneKey) && (
														<button
															type="button"
															title="Mark complete"
															aria-label={`Mark ${r.title} complete`}
															className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-[#d6dde8] bg-white text-fork-muted hover:border-[#8fa8cb] hover:text-fork-ink"
															onClick={() => void completeTimedReminder(r)}
														>
															<Check size={12} aria-hidden />
														</button>
													)}
												</li>
											);
										})}
									</ul>
								</div>
							)}

							{roadmapTodo.length > 0 && (
								<div>
									<p className="mb-1.5 text-[10.5px] font-semibold tracking-wide text-fork-muted uppercase">Today’s tasks</p>
									<ul className="space-y-1.5">
										{roadmapTodo.slice(0, 5).map((entry) => (
											<li
												key={entry.id}
												className="flex items-center gap-2 rounded-[10px] border border-[#e7edf5] bg-[#f8fafd] px-2.5 py-2"
											>
												<button
													type="button"
													className="min-w-0 flex-1 text-left"
													onClick={() => {
														setOpen(false);
														navigate(entry.route || "/");
													}}
												>
													<span className="block truncate text-[12px] font-semibold text-fork-ink">{entry.title}</span>
													<span className="block text-[10.5px] text-fork-muted">
														{entry.category} · {entry.minutes} min
													</span>
												</button>
												<button
													type="button"
													title={entry.kind === "extra" ? "Start test to complete" : entry.check ? "Take short check to complete" : "Mark complete"}
													aria-label={`Complete ${entry.title}`}
													className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-[#d6dde8] bg-white text-fork-muted hover:border-[#8fa8cb] hover:text-fork-ink"
													onClick={() => void completeRoadmapEntry(entry)}
												>
													<Check size={12} aria-hidden />
												</button>
											</li>
										))}
									</ul>
								</div>
							)}

							{timed.length === 0 && roadmapTodo.length === 0 && (
								<p className="text-[12px] text-fork-muted">No scheduled work or tasks remaining today.</p>
							)}
						</div>
					)}

					{onSemester && (
						<div className="mt-3 border-t border-fork-line pt-3">
							<button
								type="button"
								className="text-[13px] font-semibold text-fork-ink hover:underline"
								onClick={() => {
									setOpen(false);
									onSemester();
								}}
							>
								Review my semester ↗
							</button>
						</div>
					)}
				</div>
			)}
		</div>
	);
}
