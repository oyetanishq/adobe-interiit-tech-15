import { buddySrc, type Animal, type Pose } from "@/lib/buddy";
import { REWARD_ART } from "@/lib/streak-rewards";
import { useStreakRewards } from "@/lib/use-streak-rewards";
import { useAuthStore } from "@/store/auth";

export default function RewardedBuddy({ animal, pose, className = "" }: { animal: Animal; pose: Pose; className?: string }) {
	const userId = useAuthStore((state) => state.user?.id);
	const { state: { equipped } } = useStreakRewards(userId);
	const victory = equipped.victory && ["idle", "welcoming", "celebrating", "calm-pleased"].includes(pose);
	const src = buddySrc(victory ? "celebrating" : pose, animal);
	const styles = `fork-mascot ${className}`;
	if (!equipped.scarf && !victory) return <img src={src} className={styles} alt="" width={144} height={144} decoding="async" />;

	return (
		<span className={`${styles} rw-buddy`} data-animal={animal} aria-hidden="true">
			<span className={victory ? "rw-buddy-figure is-victory" : "rw-buddy-figure"}>
				<img src={src} className="rw-buddy-image" alt="" width={144} height={144} decoding="async" />
				{equipped.scarf && <img src={`${REWARD_ART}/sky-scarf.webp`} className="rw-buddy-scarf" alt="" />}
			</span>
			{victory && <img src={`${REWARD_ART}/victory-spark.webp`} className="rw-buddy-spark" alt="" />}
		</span>
	);
}
