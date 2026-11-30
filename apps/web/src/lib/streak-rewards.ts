import type { DashboardView, Streak } from "./dashboard";

export const EXP_PER_LEARNING_DAY = 100;
export const REWARD_ART = "/fork/streak-rewards";

export const STREAK_AWARDS = [
	{ id: "golden-lotus", day: 10, exp: 1000, name: "Golden Lotus", detail: "A gold-paper collectible for reaching a 10-day learning streak.", tone: "gold" },
	{ id: "sky-scarf", day: 21, exp: 1500, name: "Sky Scarf", detail: "A folded blue scarf your buddy can wear.", tone: "sky", equip: "scarf" },
	{ id: "crystal-fox", day: 45, exp: 2500, name: "Foxie the Crystal Fox", detail: "An ice-blue origami fox companion for reaching 45 learning days.", tone: "lilac" },
	{ id: "victory-spark", day: 90, exp: 4000, name: "Victory Spark", detail: "A cheerful expression and animated greeting for your buddy.", tone: "lilac", equip: "victory" },
	{ id: "paper-phoenix", day: 150, exp: 6000, name: "Fenix the Paper Phoenix", detail: "A folded paper phoenix rising for your 150-day streak.", tone: "peach" },
] as const;

export const REWARD_SHOP = [
	{ id: "shield", art: "streak-shield", exp: 1200, name: "Streak Shield", detail: "Cover one eligible missed day on this device.", tone: "sky" },
	{ id: "frame", art: "prism-id-frame", exp: 2500, name: "Prism ID Frame", detail: "Equip a pearlescent frame on your learner ID.", tone: "lilac", equip: "frame" },
	{ id: "scout", art: "scout-otter", exp: 5000, name: "Otto the Otter", detail: "Unlock Otto the Otter to join you on your learning journey.", tone: "peach", equip: "scout" },
] as const;

export type ShopItem = (typeof REWARD_SHOP)[number];
type ShopId = ShopItem["id"];
export type Wearable = "scarf" | "victory" | "frame" | "scout";
export type RewardState = {
	learned: string[];
	protected: string[];
	best: number;
	redeemed: Record<ShopId, number>;
	shielded: string[];
	equipped: Partial<Record<Wearable, boolean>>;
};

export const EMPTY_REWARDS: RewardState = {
	learned: [], protected: [], best: 0, redeemed: { shield: 0, frame: 0, scout: 0 }, shielded: [], equipped: {},
};

type StreakSnapshot = Pick<DashboardView, "today" | "streak" | "celebrated">;
const asCount = (value: unknown) => typeof value === "number" && Number.isSafeInteger(value) && value >= 0 ? value : 0;
const isDay = (value: unknown): value is string =>
	typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value) && Number.isFinite(Date.parse(value));
const dates = (value: unknown) => Array.isArray(value) ? [...new Set(value.filter(isDay))] : [];

export function readRewards(raw: string): RewardState {
	try {
		const value = JSON.parse(raw) as Partial<RewardState> | null;
		const redeemed = {
			shield: asCount(value?.redeemed?.shield),
			frame: Number(asCount(value?.redeemed?.frame) > 0),
			scout: Number(asCount(value?.redeemed?.scout) > 0),
		};
		return {
			learned: dates(value?.learned),
			protected: dates(value?.protected),
			best: asCount(value?.best),
			redeemed,
			shielded: dates(value?.shielded).slice(0, redeemed.shield),
			equipped: {
				scarf: value?.equipped?.scarf === true && asCount(value.best) >= STREAK_AWARDS[1].day,
				victory: value?.equipped?.victory === true && asCount(value.best) >= STREAK_AWARDS[3].day,
				frame: value?.equipped?.frame === true && redeemed.frame > 0,
				scout: value?.equipped?.scout === true && redeemed.scout > 0,
			},
		};
	} catch {
		return EMPTY_REWARDS;
	}
}

export function rewardBalance(state: RewardState) {
	const earned = state.learned.length * EXP_PER_LEARNING_DAY +
		STREAK_AWARDS.reduce((sum, award) => sum + (state.best >= award.day ? award.exp : 0), 0);
	const spent = REWARD_SHOP.reduce((sum, item) => sum + item.exp * state.redeemed[item.id], 0);
	return Math.max(0, earned - spent);
}

export function redeemReward(state: RewardState, item: ShopItem): RewardState {
	if (rewardBalance(state) < item.exp || (item.id !== "shield" && state.redeemed[item.id])) return state;
	return { ...state, redeemed: { ...state.redeemed, [item.id]: state.redeemed[item.id] + 1 } };
}

export function equipReward(state: RewardState, item: Wearable, equipped: boolean): RewardState {
	const award = STREAK_AWARDS.find((candidate) => "equip" in candidate && candidate.equip === item);
	const owned = item === "frame" || item === "scout" ? state.redeemed[item] > 0 : !!award && state.best >= award.day;
	if ((equipped && !owned) || Boolean(state.equipped[item]) === equipped) return state;
	return { ...state, equipped: { ...state.equipped, [item]: equipped } };
}

const before = (date: string, n = 1) => new Date(Date.parse(date) - n * 86_400_000).toISOString().slice(0, 10);
export const availableShields = (state: RewardState) => Math.max(0, state.redeemed.shield - state.shielded.length);

function learningRun(state: RewardState, streak: Streak, today: string) {
	if (!state.shielded.length || !isDay(today)) return streak.learning;
	const learned = new Set(state.learned);
	const protectedDays = new Set([...state.protected, ...state.shielded]);
	let start = streak.learned_today ? today : before(today);
	let count = 0;
	while (learned.has(start) || protectedDays.has(start)) {
		if (learned.has(start)) count++;
		start = before(start);
	}
	return Math.max(count, streak.learning);
}

export function recordStreakRewards(state: RewardState, { today, streak, celebrated }: StreakSnapshot): RewardState {
	const observed = streak.days.filter(({ key }) => isDay(key) && key <= today);
	const learned = [...new Set([...state.learned, ...observed.filter(({ state }) => state === "learned").map(({ key }) => key),
		...(streak.learned_today && isDay(today) ? [today] : [])])];
	const protectedDays = [...new Set([...state.protected, ...observed.filter(({ state }) => state === "grace" || state === "repair").map(({ key }) => key),
		...[streak.grace.used, streak.repair.used].filter(isDay)])];
	const covered = new Set([...learned, ...protectedDays]);
	const shielded = state.shielded.filter((day) => !covered.has(day));
	const updated = { ...state, learned, protected: protectedDays, shielded };
	const acknowledged = celebrated.filter((day) => Number.isSafeInteger(day) && day > 0);
	const best = Math.max(state.best, learningRun(updated, streak, today), ...acknowledged);
	if (best === state.best && learned.length === state.learned.length && protectedDays.length === state.protected.length && shielded.length === state.shielded.length) return state;
	return { ...updated, best };
}

export function shieldTarget(state: RewardState, { today, streak }: StreakSnapshot) {
	if (!isDay(today)) return undefined;
	const learned = new Set(state.learned);
	const active = new Set([...learned, ...state.protected, ...state.shielded]);
	const eligible = new Set([streak.repair.eligible, streak.grace.eligible]);
	let learnedSince = streak.learned_today;
	for (let i = 1; i <= 7; i++) {
		const day = before(today, i);
		if (!active.has(day) && (eligible.has(day) || (active.has(before(day)) && (i === 1 || learnedSince)))) return day;
		learnedSince ||= learned.has(day);
	}
}

export function applyStreakShield(state: RewardState, view: StreakSnapshot, day: string): RewardState {
	const current = recordStreakRewards(state, view);
	if (!availableShields(current) || shieldTarget(current, view) !== day) return state;
	return recordStreakRewards({ ...current, shielded: [...current.shielded, day] }, view);
}

export function protectedStreak(state: RewardState, streak: Streak, today: string): Streak {
	if (!state.shielded.length) return streak;
	return {
		...streak,
		learning: learningRun(state, streak, today),
		days: streak.days.map((day) => day.key < today && day.state === "empty" && state.shielded.includes(day.key)
			? { ...day, state: "shield" } : day),
	};
}
