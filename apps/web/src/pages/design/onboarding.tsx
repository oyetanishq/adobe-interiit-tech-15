import { useState } from "react";
import { Link, useNavigate } from "react-router";
import { Check } from "lucide-react";
import { BuddyFace } from "@/components/fork/buddy";
import { Button } from "@/components/fork/ui";
import { BackButton, OnboardingShell, OnboardingStage } from "@/layouts/onboarding-shell";
import { ANIMALS, COMPANIONS, type Animal } from "@/lib/buddy";
import { toast } from "@/lib/toast";
import { useMyBuddy } from "@/lib/use-my-buddy";

/** A sample onboarding screen in the calm-waters look, built from the Phase 0 shell. Nothing here is saved. */
export default function DesignOnboardingPage() {
	const navigate = useNavigate();
	const [animal, setAnimal] = useState<Animal>(useMyBuddy());
	const who = COMPANIONS[animal];

	return (
		<OnboardingShell
			phase="Meet your buddy"
			percent={14}
			exit={<Link to="/design">Save and exit</Link>}
			footer={
				<>
					<BackButton onClick={() => navigate("/design")} />
					<Button look="calm" arrow onClick={() => toast("A sample screen: nothing is saved here.")}>
						Let’s go, {who.name}
					</Button>
				</>
			}
		>
			<OnboardingStage pose="calm-waving" animal={animal} title={`Hi, I’m ${who.name}. Shall we get started?`} sub="Choose the buddy you’d like to take along. You can change your companion anytime.">
				<div role="radiogroup" aria-label="Companion" className="grid grid-cols-3 gap-3">
					{ANIMALS.map((a) => (
						<button
							key={a}
							type="button"
							role="radio"
							aria-checked={a === animal}
							onClick={() => setAnimal(a)}
							className={`relative flex cursor-pointer flex-col items-center gap-2 rounded-[17px] border p-4 transition-colors ${a === animal ? "border-calm-focus bg-[#eef3ee]" : "border-calm-line bg-calm-white hover:border-calm-sage"}`}
						>
							{a === animal && (
								<span className="absolute top-2 right-2 grid size-5 place-items-center rounded-full bg-calm-focus text-white">
									<Check size={12} />
								</span>
							)}
							<BuddyFace animal={a} size={84} />
							<span className="text-[15px] font-semibold">{COMPANIONS[a].name}</span>
						</button>
					))}
				</div>
				<div className="rounded-[14px] bg-calm-water px-4 py-3">
					<p className="text-[15px] font-semibold">Meet {who.name}.</p>
					<p className="text-[13px] text-calm-muted">{who.line}</p>
				</div>
			</OnboardingStage>
		</OnboardingShell>
	);
}
