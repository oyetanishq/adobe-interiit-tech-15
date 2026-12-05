import { useCallback, useEffect, useState, type ComponentType } from "react";
import { goalOf, learnApi, type OnboardingScreen, type OnboardingState, type SettingsUpdate } from "@/lib/learn";
import { toast } from "@/lib/toast";
import { CareerCompare, DomainDetail, Goals, GuidanceDetail, Identity } from "./direction";
import { PREVIOUS, SCREENS } from "./flow";
import { FirstAction, FirstWeek, PlanBuild } from "./plan";
import { PracticeSetup, Preferences } from "./preferences";
import { CheckDone, CheckIntro, Diagnostic, DiagnosticIntro, Results, SkillsSetup } from "./skills";
import type { ScreenProps } from "./types";
import { WeekSetup } from "./week";

const SCREEN: Record<OnboardingScreen, ComponentType<ScreenProps>> = {
	identity: Identity,
	goals: Goals,
	"domain-detail": DomainDetail,
	"career-compare": CareerCompare,
	"guidance-detail": GuidanceDetail,
	"diagnostic-intro": DiagnosticIntro,
	"skills-setup": SkillsSetup,
	"check-intro": CheckIntro,
	diagnostic: Diagnostic,
	"check-done": CheckDone,
	results: Results,
	preferences: Preferences,
	"practice-setup": PracticeSetup,
	"week-setup": WeekSetup,
	"plan-build": PlanBuild,
	"first-week": FirstWeek,
	"first-action": FirstAction,
};

/**
 * First login, the FORK way (docs/fork-redesign, Phase 1): meet the buddy, find a direction, shape the
 * starting point, then build roadmap version 1. Every answer is saved as it is given, along with the
 * screen reached, so a refresh or "Save and exit" comes back to the same place.
 */
export default function Onboarding() {
	const [state, setState] = useState<OnboardingState | null>(null);
	const [screen, setScreen] = useState<OnboardingScreen>("identity");

	const setError = useCallback((message: string | null) => {
		if (message) toast(message);
	}, []);

	useEffect(() => {
		learnApi
			.onboarding()
			.then((s) => {
				setState(s);
				// ?screen=goals: "Add a tracked goal" from Home or the Goal page (docs/guidance-goals/README.md)
				const asked = new URLSearchParams(window.location.search).get("screen") as OnboardingScreen | null;
				if (asked && SCREENS.includes(asked)) {
					setScreen(asked);
					// read once: a reload later in the flow resumes from the saved screen, not this one
					window.history.replaceState(window.history.state, "", window.location.pathname);
				} else if (s.screen && SCREENS.includes(s.screen)) setScreen(s.screen === "plan-build" ? "first-week" : s.screen);
			})
			.catch((e: Error) => setError(e.message));
	}, [setError]);

	const show = useCallback((next: OnboardingScreen) => {
		setScreen(next);
		window.scrollTo({ top: 0 });
	}, []);

	const go = useCallback(
		async (next: OnboardingScreen, save: SettingsUpdate = {}) => {
			try {
				await learnApi.saveSettings({ ...save, screen: next });
				// skill_confidence also sets the engine's self_rating on the server; nothing here reads it
				setState((s) => (s ? { ...s, settings: { ...s.settings, ...save } as OnboardingState["settings"] } : s));
				show(next);
			} catch (e) {
				setError(e instanceof Error ? e.message : "Couldn’t save that");
			}
		},
		[show, setError],
	);

	// Keep an answer locally at once (so paging and Back never lose it), and save it in the background
	const patch = useCallback(
		(save: SettingsUpdate) => {
			setState((s) => (s ? { ...s, settings: { ...s.settings, ...save } as OnboardingState["settings"] } : s));
			learnApi.saveSettings(save).catch((e: Error) => setError(e.message));
		},
		[setError],
	);

	// a goal with no skill check skips its screens, so Back from preferences goes to the domain
	const noCheck = !!state && goalOf(state.goals, state.settings.goal_variant_id)?.has_check === false;
	const prev = screen === "preferences" && noCheck ? "domain-detail" : PREVIOUS[screen];
	const back = useCallback(() => prev && show(prev), [prev, show]);

	if (!state) return <div className="cw-shell" data-screen="loading" />;
	const Screen = SCREEN[screen];
	return <Screen key={screen} state={state} go={go} patch={patch} back={prev ? back : undefined} show={show} setError={setError} />;
}
