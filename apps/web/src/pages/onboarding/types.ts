import type { OnboardingScreen, OnboardingState, SettingsUpdate } from "@/lib/learn";

/** What every onboarding screen gets from the flow (pages/onboarding/index.tsx). */
export interface ScreenProps {
	state: OnboardingState;
	/** Save these answers (and the screen reached), then show `next` */
	go: (next: OnboardingScreen, save?: SettingsUpdate) => Promise<void>;
	/** Save answers while staying on this screen (sliders, notes): kept locally at once, sent in the background */
	patch: (save: SettingsUpdate) => void;
	/** The previous screen, without saving; undefined where there's no going back */
	back?: () => void;
	/** Move to a screen without saving answers (side trips such as comparing goals) */
	show: (screen: OnboardingScreen) => void;
	/** Show an error; null clears it */
	setError: (message: string | null) => void;
}
