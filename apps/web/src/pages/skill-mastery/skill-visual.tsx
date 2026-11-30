import { Check } from "lucide-react";
import Illustration from "@/components/fork/illustration";
import type { Skill } from "@/lib/skill-mastery/catalogue";
import { illustrationForSkill, skillAppearance } from "@/lib/skill-mastery/presentation";
import type { Progress } from "@/lib/skill-mastery/progress";

export function MasteryRing({ skill, progress, small = false }: { skill: Skill; progress: Progress; small?: boolean }) {
	const appearance = skillAppearance(progress);
	const recognized = progress.example ? progress.example.band === "mastered" : progress.status === "demonstrated";
	return (
		<span className={`ms-ring ms-tone-${appearance.tone}${small ? " is-small" : ""}`} aria-hidden="true">
			<svg viewBox="0 0 72 72">
				<circle className="ms-ring-track" cx="36" cy="36" r="32" />
				{appearance.score === undefined && progress.status !== "unknown" && <circle className="ms-ring-state" cx="36" cy="36" r="32" />}
				<circle className={`ms-ring-value${appearance.score === undefined ? " is-hidden" : ""}`} cx="36" cy="36" r="32" pathLength="100"
					strokeDasharray="100" strokeDashoffset={100 - (appearance.score ?? 0)} transform="rotate(-90 36 36)" />
			</svg>
			<Illustration name={illustrationForSkill(skill)} size={48} />
			{recognized && <span className="ms-ring-check"><Check size={10} strokeWidth={3} /></span>}
		</span>
	);
}

export function MasteryLabel({ progress }: { progress: Progress }) {
	const { tone, label, score } = skillAppearance(progress);
	return <span className={`ms-mastery-label ms-tone-${tone}`}>{score !== undefined && <strong>{score}%</strong>}{label}</span>;
}
