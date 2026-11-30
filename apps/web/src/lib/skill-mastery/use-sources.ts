import { useCallback, useEffect, useMemo, useState, useSyncExternalStore } from "react";
import { parsePlan, type Plan } from "@/components/journey-map/plan";
import { profileApi, type StudentProfile } from "@/lib/api";
import { learnApi, type MasteryView, type OnboardingState } from "@/lib/learn";
import { parseTransferCredits, transferCreditsKey, type TransferCredit } from "@/lib/transfer-credits";
import { EXPERIENCE_TYPES, experienceUrl, type Experience } from "./sources";

type Context = { mastery?: MasteryView; profile?: StudentProfile; setup?: OnboardingState; plan?: Plan; pending: boolean; evidenceFailed?: boolean };

export function useMasterySources(enabled: boolean) {
	const [context, setContext] = useState<Context>({ pending: true });
	const [attempt, setAttempt] = useState(0);
	const refresh = useCallback(() => setAttempt((value) => value + 1), []);

	useEffect(() => {
		if (!enabled) return;
		let active = true;
		let latest = 0;
		const load = async () => {
			const id = ++latest;
			const [mastery, profile, setup, plan] = await Promise.allSettled([
				learnApi.mastery(), profileApi.mine(), learnApi.onboarding(), learnApi.planMap().then(parsePlan),
			]);
			if (!active || id !== latest) return;
			setContext((current) => ({
				mastery: mastery.status === "fulfilled" ? mastery.value : current.mastery,
				profile: profile.status === "fulfilled" ? profile.value : current.profile,
				setup: setup.status === "fulfilled" ? setup.value : current.setup,
				plan: plan.status === "fulfilled" ? plan.value : current.plan,
				pending: false,
				evidenceFailed: mastery.status === "rejected" && !current.mastery,
			}));
		};
		void load();
		const visible = () => { if (document.visibilityState === "visible") void load(); };
		window.addEventListener("plan-changed", load);
		document.addEventListener("visibilitychange", visible);
		return () => {
			active = false;
			window.removeEventListener("plan-changed", load);
			document.removeEventListener("visibilitychange", visible);
		};
	}, [enabled, attempt]);

	return { ...context, refresh };
}

const CHANGE_EVENT = "mastery-experience-changed";

function readLocal(key: string): string {
	try { return localStorage.getItem(key) ?? "[]"; } catch { return "[]"; }
}

function parseExperience(raw: string): Experience[] {
	try {
		const rows: unknown = JSON.parse(raw);
		if (!Array.isArray(rows)) return [];
		return rows
			.filter((row): row is Experience => row && typeof row.id === "string" && typeof row.title === "string" && typeof row.track === "string" && typeof row.skill === "string" && Object.hasOwn(EXPERIENCE_TYPES, row.kind))
			.map((row) => ({ ...row, url: typeof row.url === "string" ? experienceUrl(row.url) : undefined }));
	} catch { return []; }
}

export function useStartingRecords(userId?: number) {
	const key = userId === undefined ? undefined : `fork:mastery-experience:${userId}`;
	const creditKey = userId === undefined ? undefined : transferCreditsKey(userId);
	const subscribe = useCallback((notify: () => void) => {
		const changed = (event: StorageEvent) => { if (event.key === key || event.key === creditKey || event.key === null) notify(); };
		window.addEventListener("storage", changed);
		window.addEventListener(CHANGE_EVENT, notify);
		document.addEventListener("visibilitychange", notify);
		return () => {
			window.removeEventListener("storage", changed);
			window.removeEventListener(CHANGE_EVENT, notify);
			document.removeEventListener("visibilitychange", notify);
		};
	}, [key, creditKey]);
	const getExperience = useCallback(() => key ? readLocal(key) : "[]", [key]);
	const getCredits = useCallback(() => creditKey ? readLocal(creditKey) : "[]", [creditKey]);
	const saved = useSyncExternalStore(subscribe, getExperience);
	const savedCredits = useSyncExternalStore(subscribe, getCredits);
	const experience = useMemo(() => parseExperience(saved), [saved]);
	const credits = useMemo((): TransferCredit[] => {
		try { return parseTransferCredits(savedCredits); } catch { return []; }
	}, [savedCredits]);
	const update = (edit: (rows: Experience[]) => Experience[]) => {
		if (!key) throw new Error("Sign in to save your experience.");
		const next = edit(parseExperience(readLocal(key)));
		localStorage.setItem(key, JSON.stringify(next));
		window.dispatchEvent(new Event(CHANGE_EVENT));
	};
	return { experience, credits, update };
}
