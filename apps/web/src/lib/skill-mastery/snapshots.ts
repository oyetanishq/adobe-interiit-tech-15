import type { Plan } from "@/components/journey-map/plan";
import type { Catalogue } from "./catalogue";
import { exampleFor } from "./example";
import { buildProgress, progressFor, topicIdsFor, type EvidenceMode, type ProgressBySkill } from "./progress";
import type { StartingPoint } from "./sources";

type Snapshot = {
	id: string;
	label: string;
	name: string;
	kind: "past" | "present" | "target";
	semester?: number;
};

export function semesterView({ catalogue, track, mode, progress, starting, current, plan, requested }: {
	catalogue: Catalogue; track: string; mode: EvidenceMode; progress: ProgressBySkill; starting?: StartingPoint; current?: number; plan?: Plan; requested: string | null;
}) {
	const example = mode === "example" ? exampleFor(track) : undefined;
	if (example) {
		const options: Snapshot[] = example.stages.map((stage) => ({
			id: String(stage.semester),
			semester: stage.semester,
			label: stage.semester === example.current ? `Sem ${stage.semester} · Now` : stage.target !== undefined ? `Sem ${stage.semester} · Target` : `Sem ${stage.semester}`,
			name: stage.title,
			kind: stage.semester === example.current ? "present" : stage.target !== undefined ? "target" : "past",
		}));
		const present = options.find((option) => option.kind === "present")!;
		const selected = options.find((option) => option.id === requested) ?? present;
		return { options, present, selected, progress: selected === present ? progress : buildProgress(catalogue, track, mode, undefined, undefined, selected.semester) };
	}

	const earlier = [...new Set(starting?.courses.flatMap((course) => course.semester && (current === undefined || course.semester < current) ? [course.semester] : []))]
		.sort((a, b) => a - b);
	const options: Snapshot[] = earlier.map((semester) => ({
		id: String(semester), label: `Sem ${semester}`, name: `Academic study recorded through Semester ${semester}`, kind: "past", semester,
	}));
	const present: Snapshot = { id: "now", label: current ? `Sem ${current} · Now` : "Current", name: "Your current evidence", kind: "present", semester: current };
	options.push(present);
	const plannedTopics = new Set(plan?.goal.variant.skills.flatMap((skill) => skill.topics
		.filter((topic) => topic.modules.some((module) => module.status !== "done"))
		.map((topic) => topic.topic_id)));
	const targets = catalogue.skills.filter((skill) => progressFor(progress, skill.id).status !== "demonstrated" && topicIdsFor(track, skill.id).some((id) => plannedTopics.has(id)));
	if (targets.length) options.push({ id: "planned", label: "Roadmap targets", name: "Upcoming skills from My Journey", kind: "target" });
	const selected = options.find((option) => option.id === requested) ?? present;
	if (selected.kind === "past") {
		return { options, present, selected, progress: buildProgress(catalogue, track, mode, undefined, starting?.bySkill, selected.semester) };
	}
	if (selected.kind === "target") {
		const view = new Map(progress);
		for (const skill of targets) view.set(skill.id, { status: "target" });
		return { options, present, selected, progress: view };
	}
	return { options, present, selected, progress };
}
