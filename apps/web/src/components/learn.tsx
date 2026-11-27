import { useEffect, useRef, useState, type ReactNode } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Chip, type ChipTone } from "@/components/ui";
import type { Band, GapBand, Graded, Question } from "@/lib/learn";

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

/**
 * One multiple-choice question. The student picks an option and checks it; the answer and explanation
 * come back from the server (the page never has them before).
 */
export function McqCard({
	question,
	onAnswer,
	onNext,
	nextLabel = "Next",
	footer,
}: {
	question: Question;
	onAnswer: (optionId: string, responseMs: number) => Promise<Graded>;
	onNext: () => void;
	nextLabel?: string;
	footer?: ReactNode;
}) {
	const [picked, setPicked] = useState<string | null>(null);
	const [graded, setGraded] = useState<Graded | null>(null);
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);
	const shownAt = useRef(0);

	useEffect(() => {
		shownAt.current = performance.now();
	}, [question.id]);

	const check = async () => {
		if (!picked) return;
		setBusy(true);
		setError(null);
		try {
			setGraded(await onAnswer(picked, Math.round(performance.now() - shownAt.current)));
		} catch (err) {
			setError(err instanceof Error ? err.message : "Could not check the answer");
		} finally {
			setBusy(false);
		}
	};

	const optionClass = (id: string) => {
		const base = "flex w-full cursor-pointer items-start gap-3 border-2 px-3 py-2.5 text-left text-[13px] transition-colors disabled:cursor-default";
		if (graded) {
			if (id === graded.correct_option_id) return `${base} border-map-done bg-map-done/15`;
			if (id === picked) return `${base} border-map-route bg-map-route/10`;
			return `${base} border-map-ink/30 opacity-70`;
		}
		return `${base} ${id === picked ? "border-map-route bg-map-route/10 shadow-[2px_2px_0_var(--color-map-route)]" : "border-map-ink/50 hover:border-map-ink hover:bg-map-could/50"}`;
	};

	return (
		<div className="flex flex-col gap-4">
			<Markdown>{question.statement_md}</Markdown>
			<div className="flex flex-col gap-2" role="radiogroup">
				{question.options.map((o) => (
					<button key={o.id} type="button" role="radio" aria-checked={picked === o.id} disabled={!!graded} onClick={() => setPicked(o.id)} className={optionClass(o.id)}>
						<span className="flex size-6 shrink-0 items-center justify-center rounded-full border-2 border-map-ink text-[11px] font-bold">{o.id}</span>
						<span className="min-w-0 pt-0.5 break-words">{o.text}</span>
					</button>
				))}
			</div>
			{error && <p className="text-xs font-bold text-map-route">{error}</p>}
			{graded && (
				<div className={`border-2 px-3 py-2 text-xs ${graded.correct ? "border-map-done bg-map-done/10" : "border-map-route bg-map-route/10"}`}>
					<p className="font-bold uppercase tracking-wider">{graded.correct ? "Correct" : `Not quite: the answer is ${graded.correct_option_id}`}</p>
					{graded.counted === false && <p className="mt-1">That was very quick, so it isn't counted. Here's another one.</p>}
					{graded.explanation && <p className="mt-1 leading-relaxed">{graded.explanation}</p>}
				</div>
			)}
			<div className="flex flex-wrap items-center justify-between gap-3">
				<div className="text-[11px] text-map-muted">{footer}</div>
				{graded ? (
					<button type="button" onClick={onNext} className={PRIMARY}>
						{nextLabel}
					</button>
				) : (
					<button type="button" onClick={() => void check()} disabled={!picked || busy} className={PRIMARY}>
						{busy ? "Checking…" : "Check"}
					</button>
				)}
			</div>
		</div>
	);
}

const PRIMARY =
	"cursor-pointer border-2 border-map-ink bg-map-route px-4 py-2 text-sm font-bold uppercase tracking-wider text-map-paper shadow-[3px_3px_0_var(--color-map-ink)] active:translate-[3px] active:shadow-none disabled:pointer-events-none disabled:opacity-60";
