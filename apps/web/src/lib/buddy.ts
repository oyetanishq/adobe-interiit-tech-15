/**
 * The buddy: six companion characters and their poses, ported from the template's `mascot` module
 * (template/index.html) so every animal and pose resolves to the same picture the design shows.
 * Pictures live in public/fork/ (copied there by template/extract_assets.py).
 */

/** "otter" is Otto, a Streak Rewards buddy (lib/rewards.ts): worn over the chosen animal, never saved as the choice */
export type Animal = "penguin" | "rabbit" | "fox" | "dragon" | "owl" | "cat" | "otter";

/** App poses: the `mascots/` art (and the full set for the dragon and the cat). */
export type AppPose = "idle" | "welcoming" | "curious" | "thinking" | "reading" | "focused" | "explaining" | "encouraging" | "celebrating" | "exploring" | "planning";
/** Onboarding poses: the watercolour `calm-waters/buddies/` art. */
export type CalmPose = "attentive" | "reflective" | "resting" | "determined" | "waving" | "encouraging" | "pleased" | "planning" | "exploring";
export type Pose = AppPose | `calm-${CalmPose}`;

export const ANIMALS: Animal[] = ["rabbit", "fox", "dragon", "penguin", "owl", "cat"]; // the template's picker order
export const DEFAULT_ANIMAL: Animal = "penguin";

export const COMPANIONS: Record<Animal, { name: string; species: string; line: string; traits: [string, string] }> = {
	rabbit: { name: "Bibo", species: "Rabbit", line: "A little encouragement for the big days.", traits: ["Warm & encouraging", "Small steps, together"] },
	fox: { name: "Finn", species: "Fox", line: "There’s always something new around the corner.", traits: ["Curious & inventive", "Ready to explore"] },
	dragon: { name: "Milo", species: "Dragon", line: "A little spark for whatever you’re learning.", traits: ["Gentle & curious", "Ready to explore"] },
	penguin: { name: "Pip", species: "Penguin", line: "Even the longest journey starts with a little waddle.", traits: ["Bright & determined", "Cheers you on"] },
	owl: { name: "Ollie", species: "Owl", line: "Room for every question, big or small.", traits: ["Thoughtful & patient", "Ever curious"] },
	cat: { name: "Miso", species: "Cat", line: "A quiet companion for your next chapter.", traits: ["Calm & observant", "A little curiosity"] },
	otter: { name: "Otto", species: "Otter", line: "Curiosity makes good company.", traits: ["Curious & playful", "Finds a way forward"] },
};

export const APP_POSES: AppPose[] = ["idle", "welcoming", "curious", "thinking", "reading", "focused", "explaining", "encouraging", "celebrating", "exploring", "planning"];
export const CALM_POSES: CalmPose[] = ["attentive", "reflective", "resting", "determined", "waving", "encouraging", "pleased", "planning", "exploring"];

// The dragon and the cat only have the watercolour set; app poses map onto it.
const FULL_SET: Partial<Record<string, string>> = { welcoming: "waving", curious: "exploring", thinking: "reflective", planning: "focused", celebrating: "pleased", listening: "attentive" };

// For the others, an app pose the animal wasn't drawn in falls back to the nearest one it was.
const SUBSTITUTES: Record<Animal, Partial<Record<string, string>> | "full"> = {
	rabbit: { welcoming: "celebrating", reading: "explaining", focused: "thinking", planning: "thinking", exploring: "curious" },
	fox: { encouraging: "welcoming" },
	dragon: "full",
	owl: { reading: "focused", exploring: "curious", planning: "thinking", encouraging: "welcoming", celebrating: "welcoming" },
	penguin: { curious: "exploring", reading: "focused", planning: "thinking", encouraging: "welcoming", celebrating: "welcoming" },
	cat: "full",
	otter: {},
};

export function isAnimal(value: unknown): value is Animal {
	return typeof value === "string" && Object.hasOwn(COMPANIONS, value);
}

/** The picture for an animal in a pose (same rules as the template's `assetPath`). */
export function buddySrc(pose: Pose = "idle", animal: Animal = DEFAULT_ANIMAL): string {
	if (!isAnimal(animal)) animal = DEFAULT_ANIMAL;
	if (animal === "otter") return "/fork/streak-rewards/scout-otter.webp"; // one picture for every pose
	const calm = pose.startsWith("calm-") ? (pose.slice(5) as CalmPose) : null;
	const subs = SUBSTITUTES[animal];
	if (subs === "full") {
		const requested = calm && CALM_POSES.includes(calm) ? calm : pose;
		const frame = FULL_SET[requested] ?? ((APP_POSES as string[]).includes(requested) || (CALM_POSES as string[]).includes(requested) ? requested : "idle");
		return `/fork/calm-waters/buddies/${animal}/${frame}.webp`;
	}
	if (calm && CALM_POSES.includes(calm)) return `/fork/calm-waters/buddies/${animal}/${calm}.webp`;
	const valid = (APP_POSES as string[]).includes(pose) ? pose : "idle";
	return `/fork/mascots/${animal}/${subs[valid] ?? valid}.webp`;
}

/** The round face used by the companion picker: a framed portrait for the dragon and the cat, else the idle pose. */
export function buddyPortrait(animal: Animal = DEFAULT_ANIMAL): string {
	return SUBSTITUTES[animal] === "full" ? `/fork/calm-waters/buddies/${animal}/portrait.webp` : buddySrc("idle", animal);
}

/**
 * How to crop the idle pose down to a face (the template's .cw-companion-face): the picture is drawn this
 * much wider than the circle and shifted left. Framed portraits fill the circle as they are.
 */
export function faceCrop(animal: Animal): { width: string; left: string } {
	if (animal === "otter") return { width: "142%", left: "-21%" };
	if (SUBSTITUTES[animal] === "full") return { width: "100%", left: "0%" };
	return { fox: { width: "227%", left: "-71%" }, owl: { width: "146%", left: "-22%" } }[animal as "fox" | "owl"] ?? { width: "190%", left: "-44%" };
}
