import type { ReactNode } from "react";
import { ArrowLeft } from "lucide-react";
import { Buddy, Toaster } from "@/components/fork/buddy";
import { ProgressBar } from "@/components/fork/ui";
import type { Animal, Pose } from "@/lib/buddy";

/** The five phases of onboarding, as the template labels its progress bar. */
export type OnboardingPhase = "Arrive" | "Meet your buddy" | "Find direction" | "Shape your path" | "Begin";

/** The calm-waters wordmark: "fork" in forest green with a sage full stop. */
function CalmLogo() {
	return (
		<span className="fork-display text-[28px] leading-none font-bold tracking-[-0.07em] text-calm-forest">
			fork<span className="text-calm-sage">.</span>
		</span>
	);
}

/**
 * The onboarding page frame (docs/fork-redesign, Phase 1): the wordmark, the phase progress and an exit
 * link along the top, the step in the middle, and the step's Back/Next row along the bottom.
 */
export function OnboardingShell({ phase, percent, exit, footer, children }: { phase?: OnboardingPhase; percent?: number; exit?: ReactNode; footer?: ReactNode; children: ReactNode }) {
	return (
		<div className="grid min-h-dvh grid-rows-[auto_1fr_auto] bg-calm-paper font-fork text-calm-ink antialiased">
			<header className="mx-auto grid w-full max-w-[1420px] grid-cols-[1fr_auto_1fr] items-center gap-4 px-5 py-5 sm:px-[clamp(20px,4vw,60px)]">
				<CalmLogo />
				<div>{phase && percent !== undefined && <ProgressBar label={phase} percent={percent} />}</div>
				<div className="justify-self-end text-[12px] font-semibold text-calm-forest">{exit}</div>
			</header>
			<main className="mx-auto w-full max-w-[1420px] px-5 py-6 sm:px-[clamp(20px,4vw,60px)]">{children}</main>
			{footer && (
				<footer className="border-t border-calm-line">
					<div className="mx-auto flex min-h-[64px] w-full max-w-[1100px] items-center justify-between gap-3 px-5 py-2.5 sm:px-[clamp(20px,4vw,60px)]">{footer}</div>
				</footer>
			)}
			<Toaster />
		</div>
	);
}

/** The footer's Back link: quiet, on the left. */
export function BackButton({ onClick, children = "Back" }: { onClick: () => void; children?: ReactNode }) {
	return (
		<button type="button" onClick={onClick} className="inline-flex cursor-pointer items-center gap-1.5 rounded-full px-3 py-2 text-[12px] font-semibold text-calm-forest hover:bg-calm-water focus-visible:outline-2 focus-visible:outline-calm-focus">
			<ArrowLeft size={13} /> {children}
		</button>
	);
}

/**
 * One onboarding step: the buddy on the left, a title card on the right, and the step's content under the
 * title. On a phone the buddy shrinks and sits above.
 */
export function OnboardingStage({ pose = "explaining", animal, title, sub, eyebrow, children }: { pose?: Pose; animal?: Animal; title: ReactNode; sub?: ReactNode; eyebrow?: ReactNode; children?: ReactNode }) {
	return (
		<div className="mx-auto grid w-full max-w-[1100px] gap-6 md:grid-cols-[200px_minmax(0,1fr)] md:gap-8">
			<div className="flex justify-center md:justify-end md:pt-2">
				<span className="md:hidden">
					<Buddy pose={pose} animal={animal} size={110} look="calm" />
				</span>
				<span className="max-md:hidden">
					<Buddy pose={pose} animal={animal} size={190} look="calm" />
				</span>
			</div>
			<div className="flex min-w-0 flex-col gap-4">
				<section className="rounded-[22px] border border-calm-line bg-calm-white px-6 py-6 sm:px-8">
					{eyebrow && <p className="mb-2 text-[10px] font-bold tracking-[0.12em] text-calm-muted uppercase">{eyebrow}</p>}
					<h1 className="fork-display text-[32px] text-calm-ink sm:text-[40px]">{title}</h1>
					{sub && <p className="mt-2.5 max-w-[620px] text-[13.5px] leading-relaxed text-calm-muted">{sub}</p>}
				</section>
				{children}
			</div>
		</div>
	);
}
