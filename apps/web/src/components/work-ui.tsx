/**
 * Small pieces shared by the hands-on task page (pages/practice/question.tsx) and Playground, in the template's
 * classes (card, pill), styled by styles/fork-page.css and styles/practice.css.
 */
import type { ReactNode } from "react";

export type Tone = "done" | "alert" | "faint" | "plain";

/** A card with a small heading and something beside it */
export function Box({ title, aside, children, className = "" }: { title: ReactNode; aside?: ReactNode; children: ReactNode; className?: string }) {
	return (
		<section className={`card work-box ${className}`}>
			<div className="work-box-head">
				<h2>{title}</h2>
				{aside}
			</div>
			{children}
		</section>
	);
}

/** A small status label: the template's pill, in a tone */
export function Tag({ tone = "plain", children }: { tone?: Tone; children: ReactNode }) {
	return <span className={`pill work-tag is-${tone}`}>{children}</span>;
}

/** A line of help or an error */
export function Note({ alert, children }: { alert?: boolean; children: ReactNode }) {
	return (
		<p className="practice-note" role={alert ? "alert" : undefined}>
			{children}
		</p>
	);
}
