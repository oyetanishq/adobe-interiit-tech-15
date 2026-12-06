import { DEFAULT_ANIMAL, isAnimal, type Animal } from "@/lib/buddy";
import { useEquipped } from "@/lib/rewards";
import { useAuthStore } from "@/store/auth";

/** The logged-in student's buddy (Pip the penguin until they choose one); Otto while they wear the Otto reward. */
export function useMyBuddy(): Animal {
	const buddy = useAuthStore((s) => s.user?.buddy);
	const otto = useEquipped().scout;
	if (otto) return "otter";
	return isAnimal(buddy) && buddy !== "otter" ? buddy : DEFAULT_ANIMAL;
}
