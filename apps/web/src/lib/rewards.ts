/**
 * Streak Rewards and skill trophies (docs/achievements/README.md). The rules live on the server (api/rewards.py):
 * the wallet is worked out there from every learning day on record, and each buy, wear or shield is checked there.
 * This file is the client and the shared wallet: Home, My Buddy, Profile and the buddy picture all read one copy.
 */
import { create } from "zustand";
import { request } from "./api";

export const REWARD_ART = "/fork/streak-rewards";

export type Tone = "gold" | "sky" | "lilac" | "peach";
export type Wearable = "scarf" | "victory" | "frame" | "scout";
export type ShopId = "shield" | "frame" | "scout";

export interface Award {
	id: string;
	day: number;
	exp: number;
	name: string;
	detail: string;
	tone: Tone;
	equip?: Wearable;
	earned: boolean;
}

export interface ShopItem {
	id: ShopId;
	art: string;
	exp: number;
	name: string;
	detail: string;
	tone: Tone;
	equip?: Wearable;
	/** How many were bought (frame and Otto: 0 or 1) */
	count: number;
}

export interface Wallet {
	/** The longest learning run on record (grace, repaired and shielded days count) */
	best: number;
	/** Today's run */
	current: number;
	learning_days: number;
	exp_per_day: number;
	earned: number;
	spent: number;
	balance: number;
	next: { id: string; day: number; remaining: number } | null;
	awards: Award[];
	shop: ShopItem[];
	equipped: Record<Wearable, boolean>;
	/**
	 * `target`: the missed day a shield can cover now. `missed`: the missed days in a row up to yesterday (null: the last
	 * learning day is more than a week back); `covers`: how many of them shields, the grace day and a repair can cover.
	 */
	shields: { available: number; used: string[]; target: string | null; missed: number | null; covers: number };
}

export interface Trophy {
	id: string;
	title: string;
	/** A FORK illustration (lib/fork-illustrations.ts) */
	art: string;
	criterion: string;
	current: number;
	target: number;
	unit: string;
	earned: boolean;
	/** The day it was first earned; kept if the evidence later drops below the target */
	earned_on: string | null;
}

const base = "/api/me/rewards";
const post = (path: string, body: unknown) => request<Wallet>(`${base}${path}`, { method: "POST", body });

export const rewardsApi = {
	get: () => request<Wallet>(base),
	redeem: (item: ShopId) => post("/redeem", { item }),
	equip: (item: Wearable, on: boolean) => post("/equip", { item, on }),
	shield: (day: string) => post("/shield", { day }),
	trophies: () => request<{ goal: string | null; trophies: Trophy[]; new_ids: string[] }>(`${base}/trophies`),
};

interface RewardsState {
	wallet: Wallet | null;
	/** Fetch the wallet again (after learning, or on first use) */
	load: () => Promise<Wallet | null>;
	/** Run a buy / wear / shield and keep the wallet the server sends back. Errors go to the caller. */
	change: (action: () => Promise<Wallet>) => Promise<Wallet>;
	clear: () => void;
}

let loading: Promise<Wallet | null> | null = null;

export const useRewardsStore = create<RewardsState>((set) => ({
	wallet: null,
	load: () =>
		(loading ??= rewardsApi
			.get()
			.then(
				(wallet) => (set({ wallet }), wallet),
				() => null, // no wallet (an admin, or the API is down): nothing is worn, nothing breaks
			)
			.finally(() => (loading = null))),
	change: async (action) => {
		const wallet = await action();
		set({ wallet });
		return wallet;
	},
	clear: () => set({ wallet: null }),
}));

/** What the buddy and the profile photo wear right now (nothing until the wallet has loaded) */
export function useEquipped(): Partial<Record<Wearable, boolean>> {
	return useRewardsStore((s) => s.wallet?.equipped) ?? {};
}
