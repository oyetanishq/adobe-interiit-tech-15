export interface Crumb {
	label: string;
	/** Where the part leads. The last part is where you are, so it never has one. */
	to?: string;
}

/** The first two parts of every trail: the skill (My Growth) and the topic (its list of hands-on tasks). */
export function topicCrumbs(skill: string, topic: string, topicId: string): Crumb[] {
	return [
		{ label: skill, to: "/mastery" },
		{ label: topic, to: `/practice/tasks/${encodeURIComponent(topicId)}` },
	];
}
