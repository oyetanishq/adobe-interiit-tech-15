import assert from "node:assert/strict";
import { test } from "node:test";
import type { DayState } from "../src/lib/dashboard.ts";
import {
	applyStreakShield, availableShields, EMPTY_REWARDS, equipReward, EXP_PER_LEARNING_DAY,
	protectedStreak, readRewards, recordStreakRewards, redeemReward, REWARD_SHOP, rewardBalance, shieldTarget, STREAK_AWARDS,
} from "../src/lib/streak-rewards.ts";

const today = "2026-11-28";
const missed = "2026-11-27";
const snapshot = {
	today,
	celebrated: [STREAK_AWARDS[0].day, STREAK_AWARDS[1].day],
	streak: {
		learning: 1, reflection: 0, learned_today: true,
		grace: { period: "2026-11-23", used: null, eligible: missed },
		repair: { period: "2026-11", used: null, eligible: missed },
		days: (["learned", "learned", "learned", "learned", "empty", "learned", "future"] as DayState[])
			.map((state, index) => ({ key: `2026-11-${23 + index}`, state, reflected: false })),
	},
};

test("credits each confirmed learning day once and keeps past milestones", () => {
	const wallet = recordStreakRewards(EMPTY_REWARDS, snapshot);
	assert.equal(wallet.best, STREAK_AWARDS[1].day);
	assert.equal(rewardBalance(wallet), 5 * EXP_PER_LEARNING_DAY + STREAK_AWARDS[0].exp + STREAK_AWARDS[1].exp);
	assert.equal(recordStreakRewards(wallet, snapshot), wallet);
	const reset = recordStreakRewards(wallet, { ...snapshot, celebrated: [], streak: { ...snapshot.streak, learning: 0, learned_today: false, days: [] } });
	assert.equal(reset.best, STREAK_AWARDS[1].day);
	assert.equal(rewardBalance(reset), rewardBalance(wallet));
});

test("deducts EXP once for an owned cosmetic and equips only earned rewards", () => {
	const frame = REWARD_SHOP.find(({ id }) => id === "frame")!;
	const recorded = recordStreakRewards(EMPTY_REWARDS, snapshot);
	assert.equal(redeemReward(EMPTY_REWARDS, frame), EMPTY_REWARDS);
	assert.equal(equipReward(recorded, "frame", true), recorded);
	assert.equal(equipReward(recorded, "victory", true), recorded);
	assert.equal(equipReward(recorded, "scarf", true).equipped.scarf, true);
	const bought = redeemReward(recorded, frame);
	assert.equal(rewardBalance(bought), rewardBalance(recorded) - frame.exp);
	assert.equal(redeemReward(bought, frame), bought);
	assert.equal(readRewards(JSON.stringify(equipReward(bought, "frame", true))).equipped.frame, true);
});

test("uses a purchased shield at most once for a missed day and preserves the original learning dates", () => {
	const shield = REWARD_SHOP.find(({ id }) => id === "shield")!;
	const bought = redeemReward(recordStreakRewards(EMPTY_REWARDS, snapshot), shield);
	assert.equal(shieldTarget(bought, snapshot), missed);
	assert.equal(applyStreakShield(bought, snapshot, "2026-11-20"), bought);
	const protectedWallet = applyStreakShield(bought, snapshot, missed);
	assert.equal(availableShields(protectedWallet), 0);
	assert.equal(applyStreakShield(protectedWallet, snapshot, missed), protectedWallet);
	assert.equal(protectedStreak(protectedWallet, snapshot.streak, today).learning, 5);
	assert.equal(protectedStreak(protectedWallet, snapshot.streak, today).days[4].state, "shield");
	assert.equal(rewardBalance(protectedWallet), rewardBalance(bought));
	const serverCovered = { ...snapshot, streak: { ...snapshot.streak, repair: { ...snapshot.streak.repair, used: missed, eligible: null } } };
	assert.equal(availableShields(recordStreakRewards(protectedWallet, serverCovered)), 1);
});
