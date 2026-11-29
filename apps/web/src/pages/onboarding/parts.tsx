import { useContext, useEffect, type ReactNode } from "react";
import { CalmButton, Mascot } from "@/components/calm";
import { CalmShell } from "@/layouts/onboarding-shell";
import type { Pose } from "@/lib/buddy";
import type { OnboardingScreen } from "@/lib/learn";
import { useAuthStore } from "@/store/auth";
import { PERCENT, PHASE } from "./flow";
import { StandaloneExit } from "./standalone";

// The buddy beside each step, as the template shows it (onboardingViews.illustration)
const POSE: Partial<Record<OnboardingScreen, Pose>> = { identity: "calm-waving", "check-done": "celebrating" };

/**
 * One onboarding screen in the calm-waters frame: the buddy on the left, the step on the right, Back and
 * the step's actions in the footer, "Save and exit" at the top (every answer is already saved).
 */
export function Frame({ screen, actions, back, exit, pose, children }: { screen: OnboardingScreen; actions?: ReactNode; back?: () => void; exit?: ReactNode; pose?: Pose; children: ReactNode }) {
	const logout = useAuthStore((s) => s.logout);
	const standalone = useContext(StandaloneExit);
	// Like the template, a new step puts focus on its title, so screen readers announce where you are
	useEffect(() => document.getElementById("cw-title")?.focus({ preventScroll: true }), [screen]);
	return (
		<CalmShell
			screen={screen}
			phase={screen === "first-action" || standalone ? undefined : PHASE[screen]}
			percent={PERCENT[screen]}
			illustration={<Mascot pose={pose ?? POSE[screen] ?? "explaining"} />}
			exit={
				exit ??
				standalone ?? (
					<CalmButton kind="text" onClick={() => void logout()}>
						Save and exit
					</CalmButton>
				)
			}
			back={
				back && (
					<CalmButton kind="text" onClick={back}>
						← Back
					</CalmButton>
				)
			}
			actions={actions}
		>
			{children}
		</CalmShell>
	);
}
