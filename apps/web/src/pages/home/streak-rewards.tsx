/**
 * Streak Rewards (docs/achievements/README.md), opened from the streak popover on Home: the next milestone and the
 * trail of five, the collection with what can be worn, and the EXP Shop. Ported from the `Madhavan` branch, on the
 * server's wallet (lib/rewards.ts, api/rewards.py): every buy, wear and shield is checked and saved there.
 * Styled by styles/streak-rewards.css.
 */
import { useEffect, useRef, useState } from "react";
import { ArrowRight, Check, LockKeyhole } from "lucide-react";
import RewardedBuddy from "@/components/fork/rewarded-buddy";
import { COMPANIONS } from "@/lib/buddy";
import { formatDate } from "@/lib/dashboard";
import { REWARD_ART, rewardsApi, useRewardsStore, type Award, type Wallet, type Wearable } from "@/lib/rewards";
import { useMyBuddy } from "@/lib/use-my-buddy";
import { Bar, DashButton, Icon } from "./parts";

const TABS = ["Milestones", "Collection", "EXP Shop"] as const;
type Section = (typeof TABS)[number];

function Art({ name, tone, className = "" }: { name: string; tone: string; className?: string }) {
	return (
		<span className={`rw-art ${className}`} data-tone={tone}>
			<img src={`${REWARD_ART}/${name}.webp`} alt="" decoding="async" width={520} height={520} />
		</span>
	);
}

function Milestones({ wallet }: { wallet: Wallet }) {
	const next = wallet.awards.find((a) => a.id === wallet.next?.id);
	const featured: Award = next ?? wallet.awards.at(-1)!;
	const remaining = wallet.next?.remaining ?? 0;
	return (
		<section aria-label="Streak milestones">
			<div className="rw-hero" data-tone={featured.tone}>
				<div className="rw-hero-copy">
					<p className="rw-kicker">
						<Icon name="flame" size={14} /> {next ? "Next milestone" : "All milestones earned"}
					</p>
					<h3>{featured.name}</h3>
					<p>{next ? `${remaining} more learning ${remaining === 1 ? "day" : "days"} in a row to earn it.` : "Your complete milestone collection is yours to keep."}</p>
					{next && (
						<div className="rw-hero-progress">
							<Bar value={wallet.current} max={next.day} label={`Progress toward ${next.name}`} />
							<p>
								<span>Current streak</span>
								<b>
									{wallet.current} / {next.day} days
								</b>
							</p>
						</div>
					)}
				</div>
				<Art name={featured.id} tone={featured.tone} className="rw-hero-art" />
			</div>
			<div className="rw-section-title">
				<h3>Milestone trail</h3>
				<span>
					Best streak · {wallet.best} {wallet.best === 1 ? "day" : "days"}
				</span>
			</div>
			<ol className="rw-trail">
				{wallet.awards.map((award) => {
					const upcoming = next?.id === award.id;
					return (
						<li key={award.id} className={award.earned ? "is-earned" : upcoming ? "is-next" : undefined}>
							<span className="rw-trail-dot" aria-hidden="true">
								{award.earned && <Check size={12} />}
							</span>
							<div className="rw-trail-card" aria-current={upcoming ? "step" : undefined}>
								<div className="rw-trail-copy">
									<div className="rw-trail-status">
										<span>Day {award.day}</span>
										<span>
											{award.earned ? (
												"Earned"
											) : upcoming ? (
												"Up next"
											) : (
												<>
													<LockKeyhole size={11} aria-hidden="true" /> Locked
												</>
											)}
										</span>
									</div>
									<h4>{award.name}</h4>
									<p>{award.detail}</p>
									<span className="rw-award-exp">+{award.exp.toLocaleString()} EXP</span>
								</div>
								<Art name={award.id} tone={award.tone} />
							</div>
						</li>
					);
				})}
			</ol>
		</section>
	);
}

export default function StreakRewards({ onClose, onChanged }: { onClose: () => void; onChanged: () => void }) {
	const dialog = useRef<HTMLDialogElement>(null);
	const title = useRef<HTMLHeadingElement>(null);
	const [section, setSection] = useState<Section>("Milestones");
	const [busy, setBusy] = useState(false);
	const [feedback, setFeedback] = useState("");
	const [greet, setGreet] = useState(0);
	const buddy = useMyBuddy();
	const wallet = useRewardsStore((s) => s.wallet);
	const change = useRewardsStore((s) => s.change);

	useEffect(() => {
		void useRewardsStore.getState().load();
		if (!dialog.current?.open) dialog.current?.showModal();
		title.current?.focus({ preventScroll: true });
	}, []);

	function navigate(next: Section) {
		setFeedback("");
		setSection(next);
	}

	async function run(action: () => Promise<Wallet>, receipt: string, streakChanged = false) {
		setBusy(true);
		try {
			await change(action);
			setFeedback(receipt);
			if (streakChanged) onChanged();
		} catch (e) {
			setFeedback(e instanceof Error ? e.message : "Your reward couldn’t be saved.");
			void useRewardsStore.getState().load();
		} finally {
			setBusy(false);
		}
	}

	function wear(item: Wearable, name: string) {
		const on = !wallet?.equipped[item];
		void run(() => rewardsApi.equip(item, on), on ? `${name} equipped.` : `${name} removed.`);
	}

	const earned = wallet?.awards.filter((a) => a.earned) ?? [];
	const owned = wallet?.shop.filter((item) => item.id !== "shield" && item.count > 0) ?? [];
	const wearsSomething = wallet ? Object.values(wallet.equipped).some(Boolean) || earned.some((a) => a.equip) || owned.length > 0 : false;

	return (
		<dialog
			ref={dialog}
			className="rw-dialog"
			aria-labelledby="rw-title"
			onClose={onClose}
			onClick={(event) => {
				if (event.target === event.currentTarget) dialog.current?.close();
			}}
		>
			<div className="rw-shell">
				<header className="rw-header">
					<div>
						<h2 id="rw-title" ref={title} tabIndex={-1}>
							Streak Rewards
						</h2>
						<p>Earn collectibles and buddy perks as your streak grows.</p>
					</div>
					<div className="rw-header-actions">
						{wallet && (
							<span className="rw-balance" aria-label={`${wallet.balance} EXP available`}>
								<Icon name="spark" size={14} /> {wallet.balance.toLocaleString()} EXP
							</span>
						)}
						<button type="button" className="rw-close" onClick={() => dialog.current?.close()} aria-label="Close Streak Rewards">
							<Icon name="close" size={18} />
						</button>
					</div>
				</header>
				<nav className="rw-nav" aria-label="Streak Rewards sections">
					{TABS.map((tab) => (
						<button key={tab} type="button" aria-pressed={section === tab} onClick={() => navigate(tab)}>
							{tab}
						</button>
					))}
				</nav>
				<div className="rw-content">
					<p role="status" className={feedback ? "rw-feedback" : "sr-only"}>
						{feedback}
					</p>
					{!wallet ? (
						<p className="rw-section-note">Loading your rewards…</p>
					) : section === "Milestones" ? (
						<Milestones wallet={wallet} />
					) : section === "Collection" ? (
						<section aria-label="Your reward collection">
							<div className="rw-section-title">
								<h3>Your collection</h3>
								<span>
									{earned.length} of {wallet.awards.length} milestones earned
								</span>
							</div>
							{wearsSomething && (
								<div className="rw-buddy-preview">
									<RewardedBuddy key={greet} animal={buddy} pose="idle" className="rw-preview-portrait" />
									<div>
										<h4>{COMPANIONS[buddy].name}’s look</h4>
										<p>What your buddy wears shows on Home and My Buddy.</p>
										{wallet.equipped.victory && (
											<DashButton kind="secondary" onClick={() => setGreet((n) => n + 1)}>
												Play greeting
											</DashButton>
										)}
									</div>
								</div>
							)}
							{earned.length || owned.length ? (
								<ul className="rw-shelf">
									{earned.map((award) => (
										<li className="rw-item" key={award.id}>
											<Art name={award.id} tone={award.tone} />
											<div className="rw-item-copy">
												<span className="rw-kicker">Day {award.day} · Earned</span>
												<h4>{award.name}</h4>
												<p>{award.detail}</p>
											</div>
											{award.equip && (
												<DashButton kind="secondary" disabled={busy} aria-pressed={wallet.equipped[award.equip]} onClick={() => wear(award.equip!, award.name)}>
													{wallet.equipped[award.equip] ? "Remove" : "Equip"}
												</DashButton>
											)}
										</li>
									))}
									{owned.map((item) => (
										<li className="rw-item" key={item.id}>
											<Art name={item.art} tone={item.tone} />
											<div className="rw-item-copy">
												<span className="rw-kicker">Unlocked</span>
												<h4>{item.name}</h4>
												<p>{item.detail}</p>
											</div>
											{item.equip && (
												<DashButton kind="secondary" disabled={busy} aria-pressed={wallet.equipped[item.equip]} onClick={() => wear(item.equip!, item.name)}>
													{wallet.equipped[item.equip] ? "Remove" : "Equip"}
												</DashButton>
											)}
										</li>
									))}
								</ul>
							) : (
								<div className="rw-empty">
									<Art name="golden-lotus" tone="gold" />
									<h4>Your first collectible is the {wallet.awards[0].name}.</h4>
									<p>Reach a {wallet.awards[0].day}-day learning streak to add it to your collection.</p>
									<button type="button" className="rw-inline-link" onClick={() => navigate("Milestones")}>
										See milestones <ArrowRight size={14} aria-hidden="true" />
									</button>
								</div>
							)}
						</section>
					) : (
						<section aria-label="EXP Shop">
							<div className="rw-section-title">
								<h3>Spend your EXP</h3>
							</div>
							<p className="rw-section-note">
								Earn {wallet.exp_per_day.toLocaleString()} EXP for each learning day, plus milestone bonuses. {wallet.learning_days} {wallet.learning_days === 1 ? "day" : "days"} so
								far.
							</p>
							<ul className="rw-shelf">
								{wallet.shop.map((item) => {
									const purchased = item.id !== "shield" && item.count > 0;
									const short = Math.max(0, item.exp - wallet.balance);
									return (
										<li key={item.id} className="rw-item">
											<Art name={item.art} tone={item.tone} />
											<div className="rw-item-copy">
												<h4>{item.name}</h4>
												<p>{item.detail}</p>
												<span className="rw-price">
													<Icon name="spark" size={13} /> {item.exp.toLocaleString()} EXP
												</span>
											</div>
											{purchased ? (
												<DashButton kind="secondary" onClick={() => navigate("Collection")}>
													View in collection
												</DashButton>
											) : (
												<DashButton
													kind="primary"
													aria-label={short ? undefined : `Redeem ${item.name} for ${item.exp.toLocaleString()} EXP`}
													disabled={busy || short > 0}
													onClick={() => void run(() => rewardsApi.redeem(item.id), `${item.name} redeemed for ${item.exp.toLocaleString()} EXP.`)}
												>
													{short ? `${short.toLocaleString()} EXP to go` : "Redeem"}
												</DashButton>
											)}
										</li>
									);
								})}
							</ul>
							{wallet.shields.available > 0 && <ShieldStock wallet={wallet} busy={busy} onUse={(day) => void run(() => rewardsApi.shield(day), "Streak Shield applied.", true)} />}
						</section>
					)}
				</div>
				<p className="rw-footer">Rewards are saved to your account. A broken streak never takes one back.</p>
			</div>
		</dialog>
	);
}

/** Why a shield can or can't be used now, from the server's plan (api/rewards.shield_plan) */
function shieldNote({ target, missed, covers }: Wallet["shields"]): string {
	const day = (d: string) => formatDate(d, { weekday: "long", day: "numeric", month: "short" });
	if (target && missed && missed > 1) return `You missed ${missed} days in a row. Cover ${day(target)} first; the next missed day can then take another shield, your grace day or a streak repair.`;
	if (target) return `Cover ${day(target)} and keep your streak.`;
	if (missed === null) return "Your last learning day is more than a week back, so a shield can’t reach the missed days.";
	if (missed && missed > covers) return `You missed ${missed} days in a row and can cover ${covers} of them with your shields, grace day and repair. Get another shield to save your streak.`;
	return "Nothing to cover: there’s no missed day in your streak right now. Your shields keep until you need one.";
}

export function ShieldStock({ wallet, busy, onUse }: { wallet: Wallet; busy: boolean; onUse: (day: string) => void }) {
	const { available, target } = wallet.shields;
	return (
		<div className="rw-shield-stock">
			<Icon name="shield" size={19} />
			<div>
				<strong>
					{available} {available === 1 ? "shield" : "shields"} available
				</strong>
				<p>{shieldNote(wallet.shields)}</p>
			</div>
			{target && (
				<DashButton kind="secondary" disabled={busy} onClick={() => onUse(target)}>
					Use shield
				</DashButton>
			)}
		</div>
	);
}
