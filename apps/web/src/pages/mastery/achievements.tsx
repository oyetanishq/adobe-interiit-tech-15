/**
 * Mastery → Achievements (docs/achievements/README.md): the skill trophies, read off the Mastery view on the server
 * (GET /api/me/rewards/trophies), and the streak collectibles from Streak Rewards. A trophy earned since the page
 * last asked unfolds once; tapping a trophy plays it again. Ported from the `Madhavan` branch's trophy shelf.
 * Styled by styles/mastery.css (Achievements).
 */
import { useEffect, useState } from "react";
import { Link } from "react-router";
import { Check, LockKeyhole } from "lucide-react";
import Illustration from "@/components/fork/illustration";
import { formatDate } from "@/lib/dashboard";
import type { ForkIllustration } from "@/lib/fork-illustrations";
import { REWARD_ART, rewardsApi, useRewardsStore, type Trophy } from "@/lib/rewards";

const art = (name: string) => name as ForkIllustration;
const share = (t: Trophy) => t.current / t.target;

export default function Achievements() {
	const [trophies, setTrophies] = useState<Trophy[] | null>(null);
	const [fresh, setFresh] = useState<string[]>([]);
	const [error, setError] = useState<string | null>(null);
	const wallet = useRewardsStore((s) => s.wallet);

	useEffect(() => {
		let live = true;
		rewardsApi.trophies().then(
			(r) => {
				if (!live) return;
				setTrophies(r.trophies);
				setFresh(r.new_ids);
			},
			(e: Error) => live && setError(e.message),
		);
		void useRewardsStore.getState().load();
		return () => {
			live = false;
		};
	}, []);

	if (error)
		return (
			<p className="mst-note" role="alert">
				{error}
			</p>
		);
	if (!trophies) return <p className="mst-note">Loading your achievements…</p>;

	// newest first: just earned, then by the day it was won
	const earned = trophies.filter((t) => t.earned).sort((a, b) => Number(fresh.includes(b.id)) - Number(fresh.includes(a.id)) || (b.earned_on ?? "").localeCompare(a.earned_on ?? ""));
	const remaining = trophies.filter((t) => !t.earned).sort((a, b) => share(b) - share(a) || a.target - b.target);
	const next = remaining[0];
	const collectibles = wallet?.awards.filter((a) => a.earned) ?? [];

	return (
		<div className="mst-achievements">
			<section className="mst-card mst-cabinet" aria-labelledby="mst-cabinet-title">
				<header className="mst-card-heading">
					<div>
						<h2 id="mst-cabinet-title">Your collection</h2>
						<p>Trophies for what you’ve mastered. They follow your evidence; the day you first won each is kept.</p>
					</div>
					<span className="mst-cabinet-count">
						<strong>{earned.length}</strong> / {trophies.length}
					</span>
				</header>
				{earned.length ? (
					<ul className="mst-trophy-shelf" aria-label="Featured trophies">
						{earned.slice(0, 3).map((t) => (
							<li key={t.id}>
								<TrophyCard trophy={t} reveal={fresh.includes(t.id)} />
							</li>
						))}
					</ul>
				) : (
					<div className="mst-cabinet-empty">
						<Illustration name="first" size={104} />
						<div>
							<h3>Your first trophy is within reach.</h3>
							<p>Master a topic to add First steps to your collection.</p>
						</div>
					</div>
				)}
				{next && (
					<div className={`mst-next-trophy${next.current === 0 ? " is-locked" : ""}`}>
						<Illustration name={art(next.art)} size={46} />
						<div>
							<small>Next trophy</small>
							<h3>{next.title}</h3>
							<p>{next.criterion}</p>
							<progress aria-label={`${next.title} progress`} value={next.current} max={next.target} />
						</div>
						<strong>
							{next.current}
							{next.unit}/{next.target}
							{next.unit}
						</strong>
					</div>
				)}
			</section>

			{wallet && (
				<section className="mst-card mst-streak-shelf" aria-labelledby="mst-streak-title">
					<div>
						<h2 id="mst-streak-title">Streak collectibles</h2>
						<p>
							{collectibles.length} of {wallet.awards.length} earned · best streak {wallet.best} {wallet.best === 1 ? "day" : "days"} · {wallet.balance.toLocaleString()} EXP to spend
						</p>
					</div>
					<ul aria-label="Streak collectibles">
						{wallet.awards.map((a) => (
							<li key={a.id} className={a.earned ? undefined : "is-locked"} title={a.earned ? a.name : `${a.name}: a ${a.day}-day streak`}>
								<img src={`${REWARD_ART}/${a.id}.webp`} alt={a.earned ? a.name : `${a.name}, locked`} width={56} height={56} loading="lazy" />
							</li>
						))}
					</ul>
					<Link to="/?rewards=1">Open Streak Rewards</Link>
				</section>
			)}

			<TrophyList title="In reach" items={remaining} />
			<TrophyList title="More from your collection" items={earned.slice(3)} />
		</div>
	);
}

function TrophyCard({ trophy, reveal }: { trophy: Trophy; reveal: boolean }) {
	const [play, setPlay] = useState(0);
	return (
		<button className="mst-trophy" type="button" onClick={() => setPlay((n) => n + 1)} aria-label={`${trophy.title}. Play its reveal again.`}>
			<span key={play} className={`mst-trophy-stage${reveal || play > 0 ? " is-unfolding" : ""}`} aria-hidden="true">
				<span className="mst-paper-fold" />
				<Illustration name={art(trophy.art)} size={140} />
			</span>
			<strong>{trophy.title}</strong>
			<small>{reveal ? "New in your collection" : trophy.earned_on ? `Earned ${formatDate(trophy.earned_on, { day: "numeric", month: "short" })}` : "Earned"}</small>
		</button>
	);
}

function TrophyList({ title, items }: { title: string; items: Trophy[] }) {
	if (!items.length) return null;
	return (
		<section className="mst-trophy-list" aria-label={title}>
			<h2>{title}</h2>
			<div className="mst-trophy-grid">
				{items.map((t) => {
					const state = t.earned ? "is-earned" : t.current > 0 ? "is-progress" : "is-locked";
					return (
						<article key={t.id} className={`mst-trophy-item ${state}`}>
							<div className="mst-trophy-top">
								<Illustration name={art(t.art)} size={52} />
								<span className="mst-trophy-state">
									{t.earned ? <Check size={13} aria-hidden /> : <LockKeyhole size={12} aria-hidden />}
									{t.earned ? "Earned" : t.current ? "In progress" : "Locked"}
								</span>
							</div>
							<h3>{t.title}</h3>
							<p>{t.criterion}</p>
							{!t.earned && (
								<div className="mst-trophy-meter">
									<span>
										{t.current}
										{t.unit} of {t.target}
										{t.unit}
										{t.earned_on ? ` · first won ${formatDate(t.earned_on, { day: "numeric", month: "short" })}` : ""}
									</span>
									<progress aria-label={`${t.title} progress`} value={t.current} max={t.target} />
								</div>
							)}
						</article>
					);
				})}
			</div>
		</section>
	);
}
