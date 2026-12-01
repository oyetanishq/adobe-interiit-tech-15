import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { Toaster } from "@/components/fork/buddy";
import { KiboLockup } from "@/components/brand";

/** The five phases on the onboarding progress bar (template `phases`). */
const PHASES = ["Arrive", "Meet your buddy", "Find direction", "Shape your path", "Begin"] as const;

// Where the bar was on the previous screen: each screen mounts its own shell, so the bar would otherwise jump
let lastPercent: number | null = null;

/** The phase progress: the fill grows from where the last screen left it and the number counts up with it. */
function Progress({ phase, percent }: { phase: number; percent: number }) {
	const [shown, setShown] = useState(lastPercent ?? 0);
	const [count, setCount] = useState(lastPercent ?? 0);
	const raf = useRef(0);
	useEffect(() => {
		const from = lastPercent ?? 0;
		lastPercent = percent;
		const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
		// next frame, so the width transition runs from the old value; the number eases up alongside it
		const start = performance.now();
		const tick = (now: number) => {
			const t = reduce || from === percent ? 1 : Math.min(1, (now - start) / 700);
			setShown(percent);
			setCount(Math.round(from + (percent - from) * (1 - (1 - t) ** 3)));
			if (t < 1) raf.current = requestAnimationFrame(tick);
		};
		raf.current = requestAnimationFrame(tick);
		return () => cancelAnimationFrame(raf.current);
	}, [percent]);
	return (
		<div className="cw-progress">
			<span>
				{PHASES[phase]} <b>{count}%</b>
			</span>
			<div className="cw-progress-track" role="progressbar" aria-label="Onboarding progress" aria-valuemin={0} aria-valuemax={100} aria-valuenow={percent} style={{ "--setup-progress": `${shown}%` } as CSSProperties}>
				<i />
			</div>
		</div>
	);
}

/**
 * The calm-waters page frame, the same markup as the FORK template's onboarding shell (template/index.html,
 * `onboarding.mount`), styled by styles/calm-waters.css:
 *
 *   header: wordmark · phase progress · exit
 *   main:   illustration (the buddy, or a scene on the welcome screen) · content
 *   footer: Back · the step's actions
 */
export function CalmShell({
	screen,
	phase,
	percent,
	exit,
	illustration,
	back,
	actions,
	footerNote,
	children,
}: {
	/** The template's screen id: the stylesheet lays out some screens differently */
	screen: string;
	phase?: number;
	percent?: number;
	exit?: ReactNode;
	illustration: ReactNode;
	back?: ReactNode;
	/** The step's `.cw-actions` row, shown in the footer */
	actions?: ReactNode;
	/** Footer text instead of actions (the welcome screen) */
	footerNote?: ReactNode;
	children: ReactNode;
}) {
	return (
		<div className="cw-shell" data-screen={screen}>
			<header className="cw-header">
				<a className="cw-wordmark" href="/" aria-label="Kibo home">
					<KiboLockup on="light" />
				</a>
				{phase !== undefined && percent !== undefined && <Progress phase={phase} percent={percent} />}
				{exit ?? <span />}
			</header>
			<main className="cw-main" aria-labelledby="cw-title">
				<div className="cw-illustration">{illustration}</div>
				<div className="cw-content">{children}</div>
			</main>
			<footer className="cw-footer">
				{back ?? <span />}
				{footerNote ? <span>{footerNote}</span> : <div className="cw-step-controls">{actions}</div>}
			</footer>
			<Toaster />
		</div>
	);
}
