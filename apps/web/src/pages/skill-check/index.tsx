/**
 * The skill check outside onboarding: skipped then ("Do this later"), or taken again for another round.
 * It shows onboarding's own screens (check intro, the questions, the results) in the same calm frame, with
 * a way back to Home where onboarding has "Save and exit". Nothing here changes the roadmap: Home then offers
 * the "your results change your roadmap" preview.
 */
import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router";
import { learnApi, type OnboardingScreen, type OnboardingState } from "@/lib/learn";
import { toast } from "@/lib/toast";
import { StandaloneExit } from "@/pages/onboarding/standalone";
import { CheckDone, CheckIntro, Diagnostic, Results } from "@/pages/onboarding/skills";

type Step = "check-intro" | "diagnostic" | "check-done" | "results";
const STEPS: Step[] = ["check-intro", "diagnostic", "check-done", "results"];
const SCREEN = { "check-intro": CheckIntro, diagnostic: Diagnostic, "check-done": CheckDone, results: Results };

export default function SkillCheck() {
	const navigate = useNavigate();
	const [state, setState] = useState<OnboardingState | null>(null);
	const [step, setStep] = useState<Step>("check-intro");

	const setError = useCallback((message: string | null) => {
		if (message) toast(message);
	}, []);

	useEffect(() => {
		// A check already finished opens on its results; one in progress (or none) on the intro
		Promise.all([learnApi.onboarding(), learnApi.diagSummary().catch(() => null)]).then(
			([s, sum]) => {
				setState(s);
				if (sum?.taken && sum.finished) setStep("results");
			},
			(e: Error) => setError(e.message),
		);
	}, [setError]);

	// Onboarding's screens ask for the next onboarding screen: the check's own steps stay here, anything else is Home
	const show = useCallback(
		(next: OnboardingScreen) => {
			if ((STEPS as string[]).includes(next)) setStep(next as Step);
			else void navigate("/");
			window.scrollTo({ top: 0 });
		},
		[navigate],
	);
	const go = useCallback(async (next: OnboardingScreen) => show(next), [show]);

	if (!state) return <div className="cw-shell" data-screen="loading" />;
	const Screen = SCREEN[step];
	return (
		<StandaloneExit.Provider
			value={
				<Link className="cw-button cw-text" to="/">
					Back to Home
				</Link>
			}
		>
			<Screen key={step} state={state} go={go} patch={() => undefined} back={step === "diagnostic" ? () => setStep("check-intro") : undefined} show={show} setError={setError} />
		</StandaloneExit.Provider>
	);
}
