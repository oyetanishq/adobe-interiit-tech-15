import type { OnboardingScreen } from "@/lib/learn";

/**
 * The onboarding route (docs/fork-redesign, Phase 1), following the template's screens: where each one sits
 * in the five phases, how far along the progress bar it is, and where Back goes.
 */

export const SCREENS: OnboardingScreen[] = [
	"identity",
	"goals",
	"domain-detail",
	"career-compare",
	"guidance-detail",
	"diagnostic-intro",
	"skills-setup",
	"check-intro",
	"diagnostic",
	"check-done",
	"results",
	"preferences",
	"practice-setup",
	"week-setup",
	"plan-build",
	"first-week",
	"first-action",
];

// The template's progress for each screen
export const PERCENT: Record<OnboardingScreen, number> = {
	identity: 8, // the bar starts where the buddies are presented
	goals: 21,
	"domain-detail": 27,
	"career-compare": 32,
	"guidance-detail": 32,
	"diagnostic-intro": 38,
	"skills-setup": 45,
	"check-intro": 52,
	diagnostic: 58,
	"check-done": 65,
	results: 70,
	preferences: 77,
	"practice-setup": 83,
	"week-setup": 90,
	"plan-build": 96,
	"first-week": 100,
	"first-action": 100,
};

/** Which of the five phases (layouts/onboarding-shell PHASES) each screen belongs to, as the template groups them. */
export const PHASE: Record<OnboardingScreen, number> = {
	identity: 1,
	goals: 2,
	"domain-detail": 2,
	"career-compare": 2,
	"guidance-detail": 2,
	"diagnostic-intro": 3,
	"skills-setup": 3,
	"check-intro": 3,
	diagnostic: 3,
	"check-done": 3,
	results: 3,
	preferences: 3,
	"practice-setup": 3,
	"week-setup": 3,
	"plan-build": 4,
	"first-week": 4,
	"first-action": 4,
};

/** Where Back goes. Comparing is a side trip, and once the plan is built there's no going back past it. */
export const PREVIOUS: Partial<Record<OnboardingScreen, OnboardingScreen>> = {
	goals: "identity",
	"domain-detail": "goals",
	"career-compare": "goals",
	"guidance-detail": "goals",
	"diagnostic-intro": "domain-detail",
	"skills-setup": "diagnostic-intro",
	"check-intro": "skills-setup",
	diagnostic: "check-intro",
	"check-done": "diagnostic",
	results: "check-intro",
	preferences: "results",
	"practice-setup": "preferences",
	"week-setup": "practice-setup",
	"first-action": "first-week",
};

/** Screens after the roadmap is built: the plan exists, so earlier answers can't change it from here. */
export const AFTER_BUILD = new Set<OnboardingScreen>(["first-week", "first-action"]);
