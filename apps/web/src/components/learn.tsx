import { type ReactNode } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Chip, type ChipTone } from "@/components/ui";
import type { Band, GapBand } from "@/lib/learn";

/** Markdown from the bank or the buddy, in the poster style. */
export function Markdown({ children, className = "" }: { children: string; className?: string }) {
	return (
		<div className={`md text-[13px] leading-relaxed ${className}`}>
			<ReactMarkdown remarkPlugins={[remarkGfm]}>{children}</ReactMarkdown>
		</div>
	);
}

/** A big number with a label, for summary rows. */
export function Stat({ label, value, hint, tone }: { label: ReactNode; value: ReactNode; hint?: ReactNode; tone?: "route" | "done" }) {
	const colour = tone === "route" ? "text-map-route" : tone === "done" ? "text-map-done" : "text-map-ink";
	return (
		<div className="min-w-0">
			<p className="text-[10px] font-bold uppercase tracking-wider text-map-muted">{label}</p>
			<p className={`font-map-display text-3xl leading-tight font-black ${colour}`}>{value}</p>
			{hint && <p className="text-[11px] text-map-muted">{hint}</p>}
		</div>
	);
}

const BAND_TONE: Record<Band, ChipTone> = { LOW: "alert", DEVELOPING: "here", PROVISIONAL: "upcoming", READY: "done", UNKNOWN: "faint" };
const GAP_TONE: Record<GapBand, ChipTone> = { LARGE: "alert", MODERATE: "here", SMALL: "done", UNKNOWN: "faint" };

export function BandChip({ band }: { band: Band }) {
	return <Chip tone={BAND_TONE[band]}>{band.toLowerCase()}</Chip>;
}

export function GapChip({ band, prefix = "gap" }: { band: GapBand; prefix?: string }) {
	return <Chip tone={GAP_TONE[band]}>{band === "UNKNOWN" ? "no evidence yet" : `${prefix} ${band.toLowerCase()}`}</Chip>;
}

/** Level shown against the level the goal needs: a filled bar with a tick at the target. */
export function LevelBar({ shown, required, max = 5, faint }: { shown: number; required: number; max?: number; faint?: boolean }) {
	const pct = (v: number) => `${Math.min(100, (v / max) * 100)}%`;
	return (
		<div className="relative h-3 w-full border-2 border-map-ink bg-white/50" title={`level ${shown} of the ${required} the goal needs`}>
			<div className={`h-full ${faint ? "bg-map-ink/20" : shown >= required ? "bg-map-done" : "bg-map-here"}`} style={{ width: pct(shown) }} />
			<div className="absolute -top-1 -bottom-1 w-[3px] bg-map-route" style={{ left: `calc(${pct(required)} - 1.5px)` }} />
		</div>
	);
}

/** A share from 0 to 1 as a bar. */
export function ShareBar({ value, tone = "done" }: { value: number | null; tone?: "done" | "here" | "route" }) {
	const colour = tone === "done" ? "bg-map-done" : tone === "here" ? "bg-map-here" : "bg-map-route";
	return (
		<div className="h-2.5 w-full border-2 border-map-ink bg-white/50">
			<div className={`h-full ${value === null ? "" : colour}`} style={{ width: `${Math.round((value ?? 0) * 100)}%` }} />
		</div>
	);
}

