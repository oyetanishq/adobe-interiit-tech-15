export const FORK_ILLUSTRATIONS = {
	first: "First steps",
	prototype: "Prototype",
	computation: "Computation",
	mastery: "Mastery",
	materials: "Materials",
	branch: "Branch",
	inquiry: "Inquiry",
	transfer: "Transfer",
	practice: "Practice",
	teammate: "Teamwork",
	plan: "Plan",
	second: "Second step",
	breakthrough: "Breakthrough",
	return: "Return",
	listener: "Listening",
	voice: "Voice",
} as const;

export type ForkIllustration = keyof typeof FORK_ILLUSTRATIONS;
