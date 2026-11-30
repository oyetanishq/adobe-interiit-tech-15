import type { CSSProperties } from "react";
import type { Catalogue } from "./catalogue";
import { exampleFor } from "./example";
import { domainCounts, illustrationForDomain } from "./presentation";
import type { ProgressBySkill } from "./progress";
import { isStudy, type StartingPoint } from "./sources";

const TONES = ["#4773ae", "#735da9", "#956231", "#417b75", "#a05d79", "#6575a6", "#4d7d96"];

export function domainTone(catalogue: Catalogue, domain: string): CSSProperties {
	const index = Math.max(0, catalogue.domains.indexOf(domain));
	return { "--ms-domain": TONES[index % TONES.length] } as CSSProperties;
}

export function capabilityDomains(catalogue: Catalogue, progress: ProgressBySkill, hints?: StartingPoint["byDomain"], exampleTrack?: string, semester?: number) {
	const example = exampleTrack ? exampleFor(exampleTrack) : undefined;
	const stage = example?.stages.find((item) => item.semester === (semester ?? example.current));
	return catalogue.domains.map((name) => {
		const members = catalogue.byDomain.get(name) ?? [];
		const counts = domainCounts(members, progress);
		const sources = hints?.get(name) ?? [];
		const axis = example?.domains.findIndex(({ domain }) => domain === name) ?? -1;
		const score = stage?.coverage[axis];
		const planned = score !== undefined && stage?.target !== undefined;
		const value = score ?? (counts.total > 0 ? counts.assessed / counts.total * 100 : 0);
		const detail = counts.targets > 0 ? `${counts.targets} planned ${counts.targets === 1 ? "skill" : "skills"}`
			: counts.assessed > 0
				? `${counts.demonstrated} of ${counts.total} demonstrated · ${counts.assessed} assessed`
				: counts.studied > 0 || sources.some(isStudy) ? "Previous study"
					: sources.length || counts.observed ? "Self-reported" : "Awaiting evidence";
		return { name, counts, score, planned, value, detail, sources, art: illustrationForDomain(name), style: domainTone(catalogue, name) };
	});
}

export type CapabilityDomain = ReturnType<typeof capabilityDomains>[number];
