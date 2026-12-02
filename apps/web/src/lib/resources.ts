/** Where to learn a module (api/resources.py): every resource, the student's formats first. */
export interface Resource {
	name: string;
	section: string;
	url: string | null;
	kind: string;
	/** video, youtube, course, reading, problems, code, interactive, project */
	format: string;
	format_label: string;
	minutes: number | null;
	difficulty: string | null;
	/** The module's main resource (the one its lessons were cut from) */
	main: boolean;
	/** One of the formats the student picked */
	preferred: boolean;
}

/** A "where to learn it" list the buddy found (tools.find_resources), shown under its reply */
export interface ResourceCard {
	title: string;
	subtitle: string;
	resources: Resource[];
}
