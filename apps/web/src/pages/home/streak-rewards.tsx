import { useEffect, useRef, useState } from "react";
import { ArrowRight, Check, LockKeyhole } from "lucide-react";
import RewardedBuddy from "@/components/fork/rewarded-buddy";
import { COMPANIONS } from "@/lib/buddy";
import { formatDate, type DashboardView } from "@/lib/dashboard";
import {
	applyStreakShield, availableShields, equipReward, EXP_PER_LEARNING_DAY, protectedStreak, recordStreakRewards, redeemReward, REWARD_ART,
	REWARD_SHOP, rewardBalance, shieldTarget, STREAK_AWARDS, type RewardState, type Wearable,
} from "@/lib/streak-rewards";
import { useMyBuddy } from "@/lib/use-my-buddy";
import { useStreakRewards } from "@/lib/use-streak-rewards";
import { Bar, DashButton, Icon } from "./parts";

const TABS = ["Milestones", "Collection", "EXP Shop"] as const;
type Section = typeof TABS[number];
type Award = typeof STREAK_AWARDS[number];

function Art({ name, tone, className = "" }: { name: string; tone: string; className?: string }) {
	return <span className={`rw-art ${className}`} data-tone={tone}><img src={`${REWARD_ART}/${name}.webp`} alt="" decoding="async" width={520} height={520} /></span>;
}

function Milestones({ current, best, next }: { current: number; best: number; next: Award | undefined }) {
	const featured = next ?? STREAK_AWARDS.at(-1)!;
	const remaining = featured.day - current;
	return (
		<section aria-label="Streak milestones">
			<div className="rw-hero" data-tone={featured.tone}>
				<div className="rw-hero-copy">
					<p className="rw-kicker"><Icon name="flame" size={14} /> {next ? "Next milestone" : "All milestones earned"}</p>
					<h3>{featured.name}</h3>
					<p>{next ? `${remaining} more learning ${remaining === 1 ? "day" : "days"} in a row to earn it.` : "Your complete milestone collection is yours to keep."}</p>
					{next && <div className="rw-hero-progress">
						<Bar value={current} max={next.day} label={`Progress toward ${next.name}`} />
						<p><span>Current streak</span><b>{current} / {next.day} days</b></p>
					</div>}
				</div>
				<Art name={featured.id} tone={featured.tone} className="rw-hero-art" />
			</div>
			<div className="rw-section-title"><h3>Milestone trail</h3><span>Best streak · {best} {best === 1 ? "day" : "days"}</span></div>
			<ol className="rw-trail">
				{STREAK_AWARDS.map((award) => {
					const earned = best >= award.day;
					const upcoming = next?.id === award.id;
					return (
						<li key={award.id} className={earned ? "is-earned" : upcoming ? "is-next" : undefined}>
							<span className="rw-trail-dot" aria-hidden="true">{earned && <Check size={12} />}</span>
							<div className="rw-trail-card" aria-current={upcoming ? "step" : undefined}>
								<div className="rw-trail-copy">
									<div className="rw-trail-status">
										<span>Day {award.day}</span>
										<span>{earned ? "Earned" : upcoming ? "Up next" : <><LockKeyhole size={11} aria-hidden="true" /> Locked</>}</span>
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

export default function StreakRewards({ view, userId, onClose }: { view: DashboardView; userId: number; onClose: () => void }) {
	const dialog = useRef<HTMLDialogElement>(null);
	const title = useRef<HTMLHeadingElement>(null);
	const [section, setSection] = useState<Section>("Milestones");
	const [busy, setBusy] = useState(false);
	const [feedback, setFeedback] = useState("");
	const [preview, setPreview] = useState(0);
	const buddy = useMyBuddy();
	const { state, write } = useStreakRewards(userId);
	const wallet = recordStreakRewards(state, view);
	const current = protectedStreak(wallet, view.streak, view.today).learning;
	const balance = rewardBalance(wallet);
	const earned = STREAK_AWARDS.filter(({ day }) => day <= wallet.best);
	const next = STREAK_AWARDS.find(({ day }) => day > wallet.best);
	const shields = availableShields(wallet);
	const target = shields > 0 ? shieldTarget(wallet, view) : undefined;
	const owned = REWARD_SHOP.filter((item) => item.id !== "shield" && wallet.redeemed[item.id] > 0);

	useEffect(() => {
		if (!dialog.current?.open) dialog.current?.showModal();
		title.current?.focus({ preventScroll: true });
	}, []);

	function navigate(next: Section) {
		setFeedback("");
		setSection(next);
	}

	async function change(edit: (current: RewardState) => RewardState, receipt: string) {
		setBusy(true);
		const saved = await write((previous) => {
			const current = recordStreakRewards(previous, view);
			const next = edit(current);
			return next === current ? previous : next;
		});
		setFeedback(saved === "saved" ? receipt : saved === "failed" ? "Your reward couldn’t be saved on this device." : "Your rewards have changed. Check your current balance or collection.");
		setBusy(false);
	}

	function equip(item: Wearable, name: string) {
		const enable = !wallet.equipped[item];
		void change((previous) => equipReward(previous, item, enable), enable ? `${name} equipped.` : `${name} removed.`);
	}

	return (
		<dialog ref={dialog} className="rw-dialog" aria-labelledby="rw-title"
			onClose={onClose} onClick={(event) => { if (event.target === event.currentTarget) dialog.current?.close(); }}>
			<div className="rw-shell">
				<header className="rw-header">
					<div><h2 id="rw-title" ref={title} tabIndex={-1}>Streak Rewards</h2>
						<p>Earn collectibles and buddy perks as your streak grows.</p></div>
					<div className="rw-header-actions">
						<span className="rw-balance" aria-label={`${balance} EXP available`}><Icon name="spark" size={14} /> {balance.toLocaleString()} EXP</span>
						<button type="button" className="rw-close" onClick={() => dialog.current?.close()} aria-label="Close Streak Rewards"><Icon name="close" size={18} /></button>
					</div>
				</header>
				<nav className="rw-nav" aria-label="Streak Rewards sections">
					{TABS.map((tab) => <button key={tab} type="button" aria-pressed={section === tab} onClick={() => navigate(tab)}>{tab}</button>)}
				</nav>
				<div className="rw-content">
					<p role="status" className={feedback ? "rw-feedback" : "sr-only"}>{feedback}</p>
					{section === "Milestones" && <Milestones current={current} best={wallet.best} next={next} />}
					{section === "Collection" && <section aria-label="Your reward collection">
						<div className="rw-section-title"><h3>Your collection</h3><span>{earned.length} of {STREAK_AWARDS.length} milestones earned</span></div>
						{earned.some((award) => "equip" in award) || wallet.equipped.scout ? (
							<div className="rw-buddy-preview">
								<RewardedBuddy key={preview} animal={buddy} pose="idle" className="rw-preview-portrait" />
								<div><h4>{COMPANIONS[buddy].name}’s look</h4>
									<p>Equip a buddy reward to see it here.</p>
									{wallet.equipped.victory && <DashButton kind="secondary" onClick={() => setPreview((value) => value + 1)}>Play greeting</DashButton>}
								</div>
							</div>
						) : null}
						{earned.length || owned.length ? <ul className="rw-shelf">
							{earned.map((award) => <li className="rw-item" key={award.id}>
								<Art name={award.id} tone={award.tone} />
								<div className="rw-item-copy"><span className="rw-kicker">Day {award.day} · Earned</span><h4>{award.name}</h4><p>{award.detail}</p></div>
								{"equip" in award && <DashButton kind="secondary" disabled={busy} aria-pressed={!!wallet.equipped[award.equip]}
									onClick={() => equip(award.equip, award.name)}>{wallet.equipped[award.equip] ? "Remove" : "Equip"}</DashButton>}
							</li>)}
							{owned.map((item) => <li className="rw-item" key={item.id}>
								<Art name={item.art} tone={item.tone} />
								<div className="rw-item-copy"><span className="rw-kicker">Unlocked</span><h4>{item.name}</h4><p>{item.detail}</p></div>
								{"equip" in item && <DashButton kind="secondary" disabled={busy} aria-pressed={!!wallet.equipped[item.equip]}
									onClick={() => equip(item.equip, item.name)}>{wallet.equipped[item.equip] ? "Remove" : "Equip"}</DashButton>}
							</li>)}
						</ul> : <div className="rw-empty">
							<Art name="golden-lotus" tone="gold" />
							<h4>Your first collectible is the {STREAK_AWARDS[0].name}.</h4>
							<p>Reach a {STREAK_AWARDS[0].day}-day learning streak to add it to your collection.</p>
							<button type="button" className="rw-inline-link" onClick={() => navigate("Milestones")}>See milestones <ArrowRight size={14} aria-hidden="true" /></button>
						</div>}
					</section>}
					{section === "EXP Shop" && <section aria-label="EXP Shop">
						<div className="rw-section-title"><h3>Spend your EXP</h3></div>
						<p className="rw-section-note">Earn {EXP_PER_LEARNING_DAY.toLocaleString()} EXP per recorded learning day, plus milestone bonuses.</p>
						<ul className="rw-shelf">
							{REWARD_SHOP.map((item) => {
								const purchased = item.id !== "shield" && wallet.redeemed[item.id] > 0;
								const short = Math.max(0, item.exp - balance);
								return <li key={item.id} className="rw-item">
									<Art name={item.art} tone={item.tone} />
									<div className="rw-item-copy"><h4>{item.name}</h4><p>{item.detail}</p>
										<span className="rw-price"><Icon name="spark" size={13} /> {item.exp.toLocaleString()} EXP</span>
									</div>
									{purchased
										? <DashButton kind="secondary" onClick={() => navigate("Collection")}>View in collection</DashButton>
										: <DashButton kind="primary" aria-label={short ? undefined : `Redeem ${item.name} for ${item.exp.toLocaleString()} EXP`} disabled={busy || short > 0}
											onClick={() => void change((previous) => redeemReward(previous, item), `${item.name} redeemed for ${item.exp.toLocaleString()} EXP.`)}>
											{short ? `${short.toLocaleString()} EXP to go` : "Redeem"}
										</DashButton>}
								</li>;
							})}
						</ul>
						{shields > 0 && <div className="rw-shield-stock">
							<Icon name="shield" size={19} />
							<div><strong>{shields} {shields === 1 ? "shield" : "shields"} available</strong>
								<p>{target ? `Cover ${formatDate(target, { weekday: "long", day: "numeric", month: "short" })} on this device.` : "Shields can cover an eligible missed learning day."}</p></div>
							{target && <DashButton kind="secondary" disabled={busy}
								onClick={() => void change((previous) => applyStreakShield(previous, view, target), "Streak Shield applied.")}>Use shield</DashButton>}
						</div>}
					</section>}
				</div>
				<p className="rw-footer">Rewards and EXP are saved on this device.</p>
			</div>
		</dialog>
	);
}
