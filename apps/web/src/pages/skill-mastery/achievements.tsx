import { useEffect, useState } from "react";
import { Link } from "react-router";
import { ArrowRight, Check, LockKeyhole } from "lucide-react";
import Illustration from "@/components/fork/illustration";
import type { AchievementProgress } from "@/lib/skill-mastery/progress";

type Collected = { ids: string[]; seen: Record<string, number> };

function readCollection(key?: string): Collected | undefined {
	if (!key) return;
	try {
		const saved = JSON.parse(localStorage.getItem(key) ?? "null") as Collected | null;
		if (saved && Array.isArray(saved.ids) && saved.seen) return saved;
	} catch { /* The shelf displays current achievements without a saved collection. */ }
}

export default function Achievements({ achievements, mapHref, recordKey }: {
	achievements: AchievementProgress[]; mapHref: string; recordKey?: string;
}) {
	const [previous] = useState(() => readCollection(recordKey));
	const earned = achievements.filter((item) => item.earned);
	const ids = earned.map((item) => item.id).sort().join(",");
	const newlyEarned = (item: AchievementProgress) => !!previous && !previous.ids.includes(item.id);
	const recency = (item: AchievementProgress) => newlyEarned(item) ? Number.MAX_SAFE_INTEGER : previous?.seen[item.id] ?? item.semester ?? 0;
	earned.sort((a, b) => recency(b) - recency(a));
	const remaining = achievements.filter((item) => !item.earned).sort((a, b) => b.current / b.target - a.current / a.target || a.target - b.target);
	const next = remaining[0];

	useEffect(() => {
		if (!recordKey) return;
		const earnedIds = ids ? ids.split(",") : [];
		const stored = readCollection(recordKey);
		if (stored?.ids.join(",") === ids) return;
		const seen = { ...stored?.seen };
		const revision = Math.max(0, ...Object.values(seen)) + 1;
		if (stored) for (const id of earnedIds) if (!stored.ids.includes(id)) seen[id] = revision;
		try { localStorage.setItem(recordKey, JSON.stringify({ ids: earnedIds, seen })); } catch { /* Display remains available on this visit. */ }
	}, [ids, recordKey]);

	return (
		<div className="ms-achievements">
			<section className="ms-overview-card ms-cabinet" aria-labelledby="ms-achievements-title">
				<header className="ms-overview-heading">
					<div><h2 id="ms-achievements-title">Your collection</h2><p>Milestones from your learning and planning.</p></div>
					<span className="ms-cabinet-count"><strong>{earned.length}</strong> / {achievements.length}</span>
				</header>
				{earned.length
					? <ul className="ms-trophy-shelf" aria-label="Featured achievements">
						{earned.slice(0, 3).map((item) => <li key={item.id}><TrophyCard item={item} reveal={newlyEarned(item)} /></li>)}
					</ul>
					: <div className="ms-cabinet-empty"><Illustration name="first" size={114} /><div><h3>Your first milestone is within reach.</h3><p>Demonstrate a skill to add First steps to your collection.</p><Link className="ms-overview-link" to={mapHref}>Explore your skill map <ArrowRight size={15} aria-hidden /></Link></div></div>}
				{next && <div className={`ms-next-milestone${next.current === 0 ? " is-locked" : ""}`}>
					<Illustration name={next.art} size={46} />
					<div><small>Next milestone</small><h3>{next.title}</h3><p>{next.criterion}</p>
						<progress aria-label={`${next.title} progress`} value={next.current} max={next.target} />
					</div>
					<strong>{next.current}/{next.target}</strong>
				</div>}
			</section>
			<MilestoneList title="In reach" items={remaining} />
			<MilestoneList title="More from your collection" items={earned.slice(3)} />
		</div>
	);
}

function TrophyCard({ item, reveal }: { item: AchievementProgress; reveal: boolean }) {
	const [play, setPlay] = useState(0);
	return (
		<button className="ms-trophy" type="button" onClick={() => setPlay((count) => count + 1)} aria-label={`${item.title}. Replay origami reveal.`}>
			<span key={play} className={`ms-trophy-stage${reveal || play > 0 ? " is-unfolding" : ""}`} aria-hidden="true">
				<span className="ms-paper-fold" />
				<Illustration name={item.art} size={148} />
			</span>
			<strong>{item.title}</strong>
			<small>{reveal ? "New in your collection" : item.semester ? `Earned in Semester ${item.semester}` : "Earned"}</small>
		</button>
	);
}

function MilestoneList({ title, items }: { title: string; items: AchievementProgress[] }) {
	if (!items.length) return null;
	return (
		<section className="ms-milestone-list" aria-label={title}>
			<h2>{title}</h2>
			<div className="ms-achievement-grid">
				{items.map(({ id, title, archetype, art, criterion, current, target, earned }) => (
					<article key={id} className={`ms-achievement${earned ? " is-earned" : current > 0 ? " is-progress" : " is-locked"}`} data-archetype={archetype}>
						<div className="ms-achievement-top">
							<Illustration name={art} size={52} />
							<span className="ms-achievement-state">{earned ? <Check size={14} aria-hidden /> : <LockKeyhole size={13} aria-hidden />}{earned ? "Earned" : current ? "In progress" : "Locked"}</span>
						</div>
						<h3>{title}</h3>
						<p>{criterion}</p>
						{!earned && <div className="ms-achievement-meter"><span>{current} of {target} met</span><progress aria-label={`${title} progress`} value={current} max={target} /></div>}
					</article>
				))}
			</div>
		</section>
	);
}
