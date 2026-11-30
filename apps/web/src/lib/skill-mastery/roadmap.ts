import type { Plan } from "@/components/journey-map/plan";
import type { StudentProfile } from "@/lib/api";
import type { OnboardingState } from "@/lib/learn";
import { normalizeSubject } from "./sources";

export function localDay() {
	const now = new Date();
	return [now.getFullYear(), String(now.getMonth() + 1).padStart(2, "0"), String(now.getDate()).padStart(2, "0")].join("-");
}

export function upcomingCareer(plan: Plan | undefined, today = localDay()) {
	return (plan?.goal.variant.skills ?? []).flatMap((skill) => {
		const pending = skill.topics.flatMap((topic) => topic.modules.map((module) => ({ topic, module })))
			.filter(({ module }) => module.status !== "done")
			.sort((a, b) => a.module.order - b.module.order);
		const next = pending.find(({ module }) => module.last_day >= today) ?? pending[0];
		return next ? [{
			id: skill.skill_id, name: skill.name, module: next.module.module_id, topic: next.topic.name,
			date: /^\d{4}-\d{2}-\d{2}$/.test(next.module.first_day) && next.module.first_day >= today ? next.module.first_day : undefined,
			order: next.module.order,
		}] : [];
	}).sort((a, b) => a.order - b.order);
}

export function upcomingAcademic(profile: StudentProfile | undefined, setup: OnboardingState | undefined, today = localDay()) {
	const current = profile?.profile?.current_semester ?? setup?.programme?.current_semester;
	const term = setup?.term;
	const sameTerm = current === undefined || setup?.programme?.current_semester === current;
	if (term && sameTerm && term.teaching_start <= today && term.endsem_end >= today && term.courses.length) {
		return { semester: current, current: true, courses: term.courses.map(({ course_id, name }) => ({ id: course_id, name })) };
	}
	if (current === undefined) return;
	const next = profile?.record?.semesters
		.filter((record) => record.semester > current && record.courses.some((course) => course.course_id && course.status !== "not chosen"))
		.sort((a, b) => a.semester - b.semester)[0];
	const courses = next?.courses.flatMap((course) => course.course_id && course.status !== "not chosen" ? [{ id: course.course_id, name: course.name }] : []) ?? [];
	return courses.length ? { semester: next?.semester, current: false, courses } : undefined;
}

export function sharedTopic(plan: Plan | undefined, courses: { id: string; name: string }[]) {
	const career = new Map((plan?.goal.variant.skills ?? []).flatMap((skill) => skill.topics.map((topic) => [topic.topic_id, topic.name] as const)));
	for (const island of plan?.islands ?? []) {
		for (const study of island.goal.variant.skills) {
			const course = courses.find(({ name }) => normalizeSubject(name) === normalizeSubject(study.name));
			if (!course) continue;
			for (const topic of study.topics) {
				const id = [topic.topic_id, ...topic.modules.map((module) => module.topic_ref)].find((ref) => ref && career.has(ref));
				if (id) return { course: course.name, topic: career.get(id)! };
			}
		}
	}
}
