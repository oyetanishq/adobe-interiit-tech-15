import { useEffect, useRef, useState, type ReactNode } from "react";
import { Bell } from "lucide-react";
import { buddyPortrait, buddySrc, faceCrop, type Animal, type Pose } from "@/lib/buddy";
import { useMyBuddy } from "@/lib/use-my-buddy";
import { iconButtonClass, type Look } from "@/lib/fork-styles";
import { useToast } from "@/lib/toast";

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

/** The bell, top right. Notifications arrive with the Calendar (Phase 5); until then it says so plainly. */
export function NotificationBell() {
	const [open, setOpen] = useState(false);
	const box = useRef<HTMLDivElement>(null);
	useEffect(() => {
		if (!open) return;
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
	return (
		<div ref={box} className="relative">
			<button type="button" aria-label="Notifications" aria-expanded={open} onClick={() => setOpen(!open)} className={iconButtonClass}>
				<Bell size={16} />
			</button>
			{open && (
				<div role="dialog" aria-label="Notifications" className="absolute top-12 right-0 z-50 w-72 rounded-[17px] border border-fork-line bg-white p-4 shadow-[0_16px_40px_#191d2918]">
					<p className="text-[13px] font-semibold text-fork-ink">You’re all caught up.</p>
					<p className="mt-1 text-[12px] text-fork-muted">Reminders for your study sessions will show up here.</p>
				</div>
			)}
		</div>
	);
}
