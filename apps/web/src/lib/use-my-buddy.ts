import { DEFAULT_ANIMAL, isAnimal, type Animal } from "@/lib/buddy";
import { useAuthStore } from "@/store/auth";

/** The logged-in student's buddy (Pip the penguin until they choose one). */
export function useMyBuddy(): Animal {
	const buddy = useAuthStore((s) => s.user?.buddy);
	return isAnimal(buddy) ? buddy : DEFAULT_ANIMAL;
}
