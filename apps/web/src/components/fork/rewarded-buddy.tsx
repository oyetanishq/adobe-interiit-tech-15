/**
 * The buddy wearing its Streak Rewards (docs/achievements/README.md): the Sky Scarf, and the Victory Spark, which
 * turns a calm or cheerful pose into the celebrating one with a spark beside it. With nothing worn it is the plain
 * picture, so pages look as they did. Styled by styles/streak-rewards.css.
 */
import type { ImgHTMLAttributes } from "react";
import { buddySrc, type Animal, type Pose } from "@/lib/buddy";
import { REWARD_ART, useEquipped } from "@/lib/rewards";
import "@/styles/streak-rewards.css";

// Poses the Victory Spark replaces with the celebrating one: the buddy at rest or pleased, never mid-explanation
const CHEERFUL: Pose[] = ["idle", "welcoming", "celebrating", "calm-pleased", "calm-waving"];

function useDressedSrc(pose: Pose, animal: Animal): { src: string; scarf: boolean; victory: boolean } {
	const equipped = useEquipped();
	const victory = Boolean(equipped.victory);
	const src = buddySrc(victory && CHEERFUL.includes(pose) ? "celebrating" : pose, animal);
	return { src, scarf: Boolean(equipped.scarf), victory };
}

export default function RewardedBuddy({ pose, animal, className = "", imgProps = {} }: { pose: Pose; animal: Animal; className?: string; imgProps?: ImgHTMLAttributes<HTMLImageElement> }) {
	const { src, scarf, victory } = useDressedSrc(pose, animal);
	if (!scarf && !victory) return <img src={src} className={`fork-mascot ${className}`} alt="" width={144} height={144} decoding="async" {...imgProps} />;
	// the scarf sits on a square the size of the picture, so it lands on the neck whatever box the page gives it
	const set = src.includes("/calm-waters/") ? "calm" : "mascot";
	return (
		<span className={`fork-mascot rw-buddy ${className}`} data-animal={animal} data-set={set}>
			<span className={victory ? "rw-buddy-figure is-victory" : "rw-buddy-figure"}>
				<img src={src} className="rw-buddy-image" alt="" width={144} height={144} decoding="async" {...imgProps} />
				{scarf && <img src={`${REWARD_ART}/sky-scarf.webp`} className="rw-buddy-scarf" alt="" aria-hidden />}
				{victory && <img src={`${REWARD_ART}/victory-spark.webp`} className="rw-buddy-spark" alt="" aria-hidden />}
			</span>
		</span>
	);
}
