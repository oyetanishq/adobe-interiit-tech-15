import type { ReactNode } from "react";

/** The top of a logged-in page: a small line above, the title in the map's lettering, and a line below. */
export function PageHeader({ eyebrow, title, intro, back, actions }: { eyebrow: ReactNode; title: ReactNode; intro?: ReactNode; back?: ReactNode; actions?: ReactNode }) {
	return (
		<header className="flex flex-wrap items-end justify-between gap-4">
			<div className="min-w-0">
				{back && <p className="mb-5 text-xs">{back}</p>}
				<p className="text-[11px] uppercase tracking-[0.18em] text-map-muted">{eyebrow}</p>
				<h1 className="mt-1 font-map-display text-5xl font-black uppercase leading-[0.9] break-words text-map-route sm:text-6xl">{title}</h1>
				{intro && <p className="mt-3 text-xs leading-relaxed text-map-muted">{intro}</p>}
			</div>
			{actions}
		</header>
	);
}

/** A sheet of paper on the sea. `flush` drops the padding, for a table that runs edge to edge. */
export function Panel({ title, aside, flush, children }: { title?: ReactNode; aside?: ReactNode; flush?: boolean; children: ReactNode }) {
	return (
		<section className="border-[3px] border-map-ink bg-map-paper shadow-[4px_4px_0_var(--color-map-ink)]">
			{title && (
				<div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 border-b-2 border-dashed border-map-ink/40 px-4 py-2">
					<h2 className="text-xs font-bold uppercase tracking-wider text-map-route">{title}</h2>
					{aside}
				</div>
			)}
			<div className={flush ? "" : "p-4"}>{children}</div>
		</section>
	);
}

const TONE = {
	done: "border-map-done bg-map-done text-map-paper", // went well
	here: "border-map-here bg-map-here text-map-ink", // happening now
	alert: "border-map-route bg-map-route text-map-paper", // went wrong
	upcoming: "border-map-route text-map-route", // needs something
	plain: "border-map-ink/60 text-map-ink",
	faint: "border-dashed border-map-ink/50 text-map-muted", // nothing there yet
};

export type ChipTone = keyof typeof TONE;

/** A small pill, like the status on a stop of the map. */
export function Chip({ tone, className = "", children }: { tone: ChipTone; className?: string; children: ReactNode }) {
	return <span className={`inline-block rounded-full border-2 px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider whitespace-nowrap ${TONE[tone]} ${className}`}>{children}</span>;
}

/** A request's error, in the page. */
export function ErrorNote({ children }: { children: ReactNode }) {
	return (
		<p role="alert" className="border-2 border-map-route bg-map-route/10 px-3 py-2 text-xs font-bold text-map-route">
			{children}
		</p>
	);
}

export function Loading() {
	return <p className="text-xs text-map-muted">Loading…</p>;
}
