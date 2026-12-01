import type { CSSProperties, ReactNode } from "react";
import { Toaster } from "@/components/fork/buddy";
import { KiboLockup } from "@/components/brand";

/** The five phases on the onboarding progress bar (template `phases`). */
const PHASES = ["Arrive", "Meet your buddy", "Find direction", "Shape your path", "Begin"] as const;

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
				{phase !== undefined && percent !== undefined && (
					<div className="cw-progress">
						<span>
							{PHASES[phase]} <b>{percent}%</b>
						</span>
						<div className="cw-progress-track" role="progressbar" aria-label="Onboarding progress" aria-valuemin={0} aria-valuemax={100} aria-valuenow={percent} style={{ "--setup-progress": `${percent}%` } as CSSProperties}>
							<i />
						</div>
					</div>
				)}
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
