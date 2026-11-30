import { DEFAULT_ANIMAL, isAnimal, type Animal } from "@/lib/buddy";
import { useStreakRewards } from "@/lib/use-streak-rewards";
import { useAuthStore } from "@/store/auth";

/** The logged-in student's buddy (Pip the penguin until they choose one). */
export function useMyBuddy(): Animal {
	const user = useAuthStore((s) => s.user);
	const { state } = useStreakRewards(user?.id);
	if (user?.onboarded && state.equipped.scout) return "otter";
	const buddy = user?.buddy;
	return isAnimal(buddy) ? buddy : DEFAULT_ANIMAL;
}
