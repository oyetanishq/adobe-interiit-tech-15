import { useEffect, type ReactNode } from "react";
import { buddyPortrait, buddySrc, faceCrop, type Animal, type Pose } from "@/lib/buddy";
import { useMyBuddy } from "@/lib/use-my-buddy";
import type { Look } from "@/lib/fork-styles";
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
					className={`relative mb-2 max-w-60 rounded-[14px] border px-3.5 py-2 text-[12px] leading-snug shadow-[0_6px_18px_light-dark(#191d2912,#00000032)] ${look === "calm" ? "border-calm-line bg-calm-white text-calm-ink" : "border-fork-line bg-white text-fork-ink"}`}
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
		<span className={`relative block shrink-0 overflow-hidden rounded-full bg-[color:light-dark(#f1eee4,#24221c)] ${className}`} style={{ width: size, height: size }} aria-hidden>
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
			{message && <p className="rounded-[18px] bg-fork-ink px-[18px] py-[13px] text-[12px] text-white shadow-[0_12px_35px_light-dark(#191d292b,#00000069)]">{message}</p>}
		</div>
	);
}
