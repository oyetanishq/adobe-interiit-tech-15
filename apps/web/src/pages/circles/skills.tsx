/**
 * Skill Exchange (docs/community/study-circles.md): for each member, what they can help you with and what you can help them
 * with; then your own two lists. The lists start from mastery (topics) and grades (courses); you can add or hide
 * items, and only your changes are saved.
 */
import { useEffect, useMemo, useState } from "react";
import { ArrowDownLeft, ArrowUpRight, Award, Diamond, EyeOff, Plus, UserRound, X } from "lucide-react";
import { Button, Loading, Select } from "@/components/fork/ui";
import { toast } from "@/lib/toast";
import { circlesApi, firstName, message, tone, type CircleDetail, type SkillItem, type Skills } from "@/lib/circles";
import { Face } from "./parts";

type Side = "offer" | "need";
const SIDE_TEXT: Record<Side, { title: string; empty: string }> = {
	offer: { title: "I can help with", empty: "Nothing yet. Topics you master and courses with an A show up here, or add your own." },
	need: { title: "I'd like help with", empty: "Nothing yet. Topics you're learning or stuck on show up here, or add your own." },
};
const SOURCE_ICON = { mastery: Diamond, grade: Award, you: UserRound } as const;
const SOURCE_TEXT = { mastery: "From Mastery", grade: "From your grades", you: "Added by you" } as const;

export default function SkillExchange({ circle, onChange }: { circle: CircleDetail; onChange: () => void }) {
	const t = tone(circle.color);
	const byId = new Map(circle.members.map((m) => [m.id, m]));
	const others = circle.members.filter((m) => m.id !== circle.me);

	return (
		<div className="flex flex-col gap-8">
			<section className="flex flex-col gap-3" aria-labelledby="pairs">
				<div>
					<h2 id="pairs" className="fork-display text-[24px]">
						Who can help whom
					</h2>
					<p className="mt-1 text-[12.5px] text-fork-muted">Matched from everyone's lists below. Ask in the feed: “@Kabir, could you explain…”</p>
				</div>
				{others.length === 0 ? (
					<p className="rounded-[17px] border border-dashed border-fork-line px-5 py-6 text-[12.5px] text-fork-muted">Once others join, you'll see here who can help you and whom you can help.</p>
				) : (
					<div className="grid grid-cols-1 gap-3 md:grid-cols-2">
						{circle.pairs.map((p) => {
							const m = byId.get(p.user_id);
							if (!m) return null;
							const close = p.they_know_close ?? [];
							const none = p.they_help.length === 0 && p.you_help.length === 0 && close.length === 0;
							return (
								<article key={p.user_id} className="rounded-[20px] border border-fork-line bg-white p-5">
									<div className="flex items-center gap-3">
										<Face person={m} size={38} ring={t.line} />
										<div>
											<p className="text-[14px] font-semibold">{m.name}</p>
											<p className="text-[11px] text-fork-muted">{m.semester ? `Semester ${m.semester}` : m.role === "owner" ? "Owner" : "Member"}</p>
										</div>
									</div>
									{none ? (
										<p className="mt-4 text-[12.5px] text-fork-muted">No overlap yet. Their lists and yours don't meet; add what you need below.</p>
									) : (
										<div className="mt-4 flex flex-col gap-3">
											{p.they_help.length > 0 && <PairLine icon="in" label={`${firstName(m.name)} can help you with`} items={p.they_help} />}
											{p.you_help.length > 0 && <PairLine icon="out" label={`You can help ${firstName(m.name)} with`} items={p.you_help} />}
											{close.length > 0 && (
												<PairLine icon="in" label={`${firstName(m.name)} knows something close to`} items={close.map((c) => ({ key: c.key, label: `${c.label} (via ${c.via_label})` }))} />
											)}
										</div>
									)}
								</article>
							);
						})}
					</div>
				)}
			</section>

			<MyLists onChange={onChange} />

			{others.length > 0 && (
				<section className="flex flex-col gap-3" aria-labelledby="everyone">
					<h2 id="everyone" className="fork-display text-[24px]">
						Everyone's strengths
					</h2>
					<div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
						{others.map((m) => (
							<article key={m.id} className="rounded-[18px] bg-fork-soft p-4">
								<div className="flex items-center gap-2.5">
									<Face person={m} size={28} />
									<p className="text-[13px] font-semibold">{m.name}</p>
								</div>
								<p className="mt-3 text-[10.5px] font-bold tracking-[0.07em] text-fork-muted uppercase">Can help with</p>
								<Chips items={m.skills.offer} max={6} empty="Nothing listed yet" />
							</article>
						))}
					</div>
				</section>
			)}
		</div>
	);
}

function PairLine({ icon, label, items }: { icon: "in" | "out"; label: string; items: { key: string; label: string }[] }) {
	const Icon = icon === "in" ? ArrowDownLeft : ArrowUpRight;
	const color = icon === "in" ? { bg: "light-dark(#eaf4ee, #1b211e)", ink: "light-dark(#2f6b4b, #76b390)" } : { bg: "light-dark(#e9f1fb, #1c2127)", ink: "light-dark(#28567f, #80b1df)" };
	return (
		<div>
			<p className="flex items-center gap-1.5 text-[11.5px] font-semibold" style={{ color: color.ink }}>
				<Icon size={13} /> {label}
			</p>
			<div className="mt-1.5 flex flex-wrap gap-1.5">
				{items.map((i) => (
					<span key={i.key} className="rounded-full px-2.5 py-1 text-[11.5px] font-medium" style={{ background: color.bg, color: color.ink }}>
						{i.label}
					</span>
				))}
			</div>
		</div>
	);
}

function Chips({ items, max, empty }: { items: SkillItem[]; max: number; empty: string }) {
	if (items.length === 0) return <p className="mt-1.5 text-[12px] text-fork-muted">{empty}</p>;
	return (
		<div className="mt-1.5 flex flex-wrap gap-1.5">
			{items.slice(0, max).map((i) => (
				<span key={i.key} className="rounded-full border border-fork-line bg-white px-2.5 py-1 text-[11.5px]">
					{i.label}
				</span>
			))}
			{items.length > max && <span className="px-1 py-1 text-[11.5px] text-fork-muted">+{items.length - max} more</span>}
		</div>
	);
}

function MyLists({ onChange }: { onChange: () => void }) {
	const [skills, setSkills] = useState<Skills | null>(null);
	const [catalogue, setCatalogue] = useState<SkillItem[]>([]);
	useEffect(() => {
		circlesApi
			.mySkills()
			.then((r) => {
				setSkills(r.skills);
				setCatalogue(r.catalogue);
			})
			.catch((e) => toast(message(e)));
	}, []);

	const change = async (key: string, side: Side, action: "add" | "hide" | "reset") => {
		try {
			const r = await circlesApi.changeSkill(key, side, action);
			setSkills(r.skills);
			onChange();
		} catch (e) {
			toast(message(e));
		}
	};

	return (
		<section className="flex flex-col gap-3 rounded-[24px] border border-fork-line p-5 sm:p-6" aria-labelledby="mine">
			<div>
				<h2 id="mine" className="fork-display text-[24px]">
					Your lists
				</h2>
				<p className="mt-1 flex flex-wrap items-center gap-x-4 gap-y-1 text-[12px] text-fork-muted">
					<span>Every circle you're in sees these.</span>
					{(Object.keys(SOURCE_ICON) as (keyof typeof SOURCE_ICON)[]).map((k) => {
						const Icon = SOURCE_ICON[k];
						return (
							<span key={k} className="inline-flex items-center gap-1">
								<Icon size={11} /> {SOURCE_TEXT[k]}
							</span>
						);
					})}
				</p>
			</div>
			{!skills ? (
				<Loading />
			) : (
				<div className="grid grid-cols-1 gap-5 md:grid-cols-2">
					{(["offer", "need"] as Side[]).map((side) => (
						<SideList key={side} side={side} items={skills[side]} catalogue={catalogue} change={change} />
					))}
				</div>
			)}
		</section>
	);
}

function SideList({ side, items, catalogue, change }: { side: Side; items: SkillItem[]; catalogue: SkillItem[]; change: (k: string, s: Side, a: "add" | "hide" | "reset") => void }) {
	const [pick, setPick] = useState("");
	const [all, setAll] = useState(false);
	const shown = items.filter((i) => !i.hidden);
	const FOLD = 10;
	const hidden = items.filter((i) => i.hidden);
	const have = useMemo(() => new Set(items.map((i) => i.key)), [items]);
	const options = catalogue.filter((c) => !have.has(c.key));
	const groups = [...new Set(options.map((c) => c.group))];
	const accent = side === "offer" ? { bg: "light-dark(#e9f1fb, #1c2127)", ink: "light-dark(#28567f, #80b1df)" } : { bg: "light-dark(#fdf3e1, #231d11)", ink: "light-dark(#8a5a14, #c49051)" };

	return (
		<div className="flex flex-col gap-3 rounded-[18px] bg-fork-soft p-4">
			<h3 className="flex items-center justify-between text-[13px] font-semibold">
				{SIDE_TEXT[side].title}
				<span className="text-[11px] font-medium text-fork-muted">{shown.length}</span>
			</h3>
			{shown.length === 0 ? (
				<p className="text-[12px] leading-relaxed text-fork-muted">{SIDE_TEXT[side].empty}</p>
			) : (
				<ul className="flex flex-wrap gap-1.5">
					{(all ? shown : shown.slice(0, FOLD)).map((i) => {
						const Icon = SOURCE_ICON[i.source ?? "you"];
						return (
							<li key={i.key} className="inline-flex items-center gap-1.5 rounded-full py-1 pr-1 pl-2.5 text-[11.5px] font-medium" style={{ background: accent.bg, color: accent.ink }} title={`${i.group} · ${i.detail ?? SOURCE_TEXT[i.source ?? "you"]}`}>
								<Icon size={10} aria-label={SOURCE_TEXT[i.source ?? "you"]} />
								{i.label}
								<button
									type="button"
									aria-label={i.source === "you" ? `Remove ${i.label}` : `Hide ${i.label}`}
									title={i.source === "you" ? "Remove" : "Hide from your list"}
									onClick={() => change(i.key, side, i.source === "you" ? "reset" : "hide")}
									className="grid size-[18px] cursor-pointer place-items-center rounded-full hover:bg-white/80"
								>
									<X size={11} />
								</button>
							</li>
						);
					})}
					{shown.length > FOLD && (
						<li>
							<button type="button" onClick={() => setAll(!all)} className="cursor-pointer rounded-full px-2.5 py-1 text-[11.5px] font-semibold text-fork-muted hover:text-fork-ink">
								{all ? "Show fewer" : `Show all ${shown.length}`}
							</button>
						</li>
					)}
				</ul>
			)}
			{hidden.length > 0 && (
				<details className="text-[11.5px] text-fork-muted">
					<summary className="inline-flex cursor-pointer items-center gap-1">
						<EyeOff size={11} /> {hidden.length} hidden
					</summary>
					<ul className="mt-2 flex flex-wrap gap-1.5">
						{hidden.map((i) => (
							<li key={i.key}>
								<button type="button" onClick={() => change(i.key, side, "reset")} className="cursor-pointer rounded-full border border-dashed border-fork-line px-2.5 py-1 hover:border-fork-muted hover:text-fork-ink">
									{i.label} · show again
								</button>
							</li>
						))}
					</ul>
				</details>
			)}
			<div className="mt-auto flex gap-2 pt-1">
				<Select value={pick} onChange={(e) => setPick(e.target.value)} className="!py-1.5 !text-[12px]" aria-label={`Add to “${SIDE_TEXT[side].title}”`}>
					<option value="">Add a topic or course…</option>
					{groups.map((g) => (
						<optgroup key={g} label={g}>
							{options
								.filter((c) => c.group === g)
								.map((c) => (
									<option key={c.key} value={c.key}>
										{c.label}
									</option>
								))}
						</optgroup>
					))}
				</Select>
				<Button
					size="sm"
					variant="secondary"
					disabled={!pick}
					onClick={() => {
						change(pick, side, "add");
						setPick("");
					}}
				>
					<Plus size={13} /> Add
				</Button>
			</div>
		</div>
	);
}
