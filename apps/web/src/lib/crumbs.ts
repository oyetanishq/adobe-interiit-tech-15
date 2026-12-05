export interface Crumb {
	label: string;
	/** Where the part leads. The last part is where you are, so it never has one. */
	to?: string;
}

/**
 * Every practice page's trail starts at the Practice page (pages/practice/index.tsx), and its skill and topic lead
 * back to it, showing that skill's or that topic's questions of every kind:
 *
 *   Practice / skill / topic / what the page is        a topic's hands-on tasks, a check, a question
 *   Practice / SQL cases / the case / what the page is  a SQL case's debrief
 *   Practice / Timed sets / what the set is for         a timed set
 */
export const PRACTICE: Crumb = { label: "Practice", to: "/practice" };

/** The Practice page showing one skill's questions, or one topic's, from every topic (not only the goal's). */
export function practiceHref(skillId: string, topicId?: string): string {
	const p = new URLSearchParams({ scope: "all", skill: skillId });
	if (topicId) p.set("topic", topicId);
	return `/practice?${p.toString()}`;
}

/** Practice, the skill and the topic: the start of the trail of a page about one topic. */
export function topicCrumbs(t: { skill_id: string; skill_name: string; topic_id: string; topic_name: string }): Crumb[] {
	return [PRACTICE, { label: t.skill_name, to: practiceHref(t.skill_id) }, { label: t.topic_name, to: practiceHref(t.skill_id, t.topic_id) }];
}

/** What an item is called, by its software: in a trail, the Practice page's rows and a topic's task list. */
export const ITEM_LABEL: Record<string, string> = {
	code: "Coding task",
	sql: "SQL task",
	notebook: "Notebook task",
	dwsim: "DWSIM task",
	freecad: "FreeCAD task",
	openfoam: "OpenFOAM task",
	manual: "Written answer",
	mcq: "Quiz question",
};
