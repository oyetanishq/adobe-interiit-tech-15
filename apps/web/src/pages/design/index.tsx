import { useState } from "react";
import { Link } from "react-router";
import { Check } from "lucide-react";
import { Buddy, BuddyFace } from "@/components/fork/buddy";
import Illustration from "@/components/fork/illustration";
import { Button, Card, Chip, Dialog, Eyebrow, Field, Input, PageHeader, ProgressBar, Select, TextArea } from "@/components/fork/ui";
import { ANIMALS, APP_POSES, CALM_POSES, COMPANIONS, type Animal } from "@/lib/buddy";
import { FORK_ILLUSTRATIONS, type ForkIllustration } from "@/lib/fork-illustrations";
import { toast } from "@/lib/toast";
import { useMyBuddy } from "@/lib/use-my-buddy";
import { useAuthStore } from "@/store/auth";

/**
 * The FORK design system on one page (docs/fork-redesign, Phase 0): every building block in both looks,
 * and every buddy in every pose. Not linked from the menu; open /design.
 */
export default function DesignPage() {
	const mine = useMyBuddy();
	const setBuddy = useAuthStore((s) => s.setBuddy);
	const [animal, setAnimal] = useState<Animal>(mine);
	const [dialog, setDialog] = useState(false);

	const choose = async (a: Animal) => {
		setAnimal(a);
		try {
			await setBuddy(a);
			toast(`${COMPANIONS[a].name} is your buddy now.`);
		} catch {
			toast("Couldn't save your buddy. Try again.");
		}
	};

	return (
		<div className="flex flex-col gap-10 font-fork text-fork-ink">
			<PageHeader
				eyebrow="Design system"
				title="FORK building blocks"
				sub="Everything new pages are made of, in the app look and the calm onboarding look. The buddy you pick here is saved to your account."
			/>

			<Card tone="hero" className="flex flex-wrap items-center justify-between gap-6">
				<div className="max-w-xl">
					<Eyebrow>Your next best step</Eyebrow>
					<h2 className="fork-display mt-3 text-[40px] sm:text-[48px]">Talk to real people</h2>
					<p className="mt-2 text-[13.5px] leading-relaxed text-fork-deep">A hero card with the soft blue wash, as on the Dashboard and Opportunities.</p>
					<div className="mt-5 flex flex-wrap gap-2">
						<Button arrow onClick={() => toast("This is a toast.")}>
							Show a toast
						</Button>
						<Button variant="ghost" onClick={() => setDialog(true)}>
							Open a dialog
						</Button>
					</div>
				</div>
				<Buddy pose="reading" size={170} />
			</Card>

			<section className="grid gap-5 lg:grid-cols-2">
				<Card>
					<h3 className="text-[15px] font-semibold">Buttons · app</h3>
					<div className="mt-4 flex flex-wrap items-center gap-2">
						<Button arrow>Primary</Button>
						<Button variant="secondary">Secondary</Button>
						<Button variant="ghost">Ghost</Button>
						<Button size="sm">Small</Button>
						<Button disabled>Disabled</Button>
					</div>
					<h3 className="mt-6 text-[15px] font-semibold">Chips</h3>
					<div className="mt-3 flex flex-wrap gap-1.5">
						<Chip>Research fundamentals</Chip>
						<Chip tone="dark">25 minutes · 3 small steps</Chip>
						<Chip tone="calm">Calm</Chip>
						<Chip tone="done">Done</Chip>
						<Chip tone="alert">Clash · MTE 302</Chip>
					</div>
				</Card>
				<div className="rounded-[17px] bg-calm-paper p-[23px]">
					<h3 className="text-[15px] font-semibold text-calm-ink">Buttons · calm</h3>
					<div className="mt-4 flex flex-wrap items-center gap-2">
						<Button look="calm" arrow>
							Let’s go, {COMPANIONS[animal].name}
						</Button>
						<Button look="calm" variant="secondary">
							Do this later
						</Button>
						<Button look="calm" variant="ghost">
							Tell your buddy
						</Button>
					</div>
					<div className="mt-6 flex flex-wrap gap-8">
						<ProgressBar label="Meet your buddy" percent={14} />
						<ProgressBar label="Shape your path" percent={52} />
					</div>
				</div>
			</section>

			<section className="grid gap-5 lg:grid-cols-2">
				<Card tone="soft">
					<h3 className="text-[15px] font-semibold">Fields · app</h3>
					<div className="mt-4 grid gap-3">
						<Field label="Search" hint="Hints sit under the field.">
							<Input placeholder="Search by course name or code" />
						</Field>
						<Field label="Semester">
							<Select defaultValue="6">
								<option value="5">Semester 5</option>
								<option value="6">Semester 6</option>
							</Select>
						</Field>
					</div>
				</Card>
				<div className="rounded-[17px] bg-calm-paper p-[23px]">
					<h3 className="text-[15px] font-semibold text-calm-ink">Fields · calm</h3>
					<div className="mt-4 grid gap-3">
						<Field look="calm" label="Your college">
							<Input look="calm" placeholder="IIT (BHU)" />
						</Field>
						<Field look="calm" label="Tell your buddy">
							<TextArea look="calm" rows={2} placeholder="Anything that would help me plan with you" />
						</Field>
					</div>
				</div>
			</section>

			<section className="flex flex-col gap-4" aria-labelledby="fork-illustrations">
				<h2 id="fork-illustrations" className="fork-display text-[30px]">Illustrated icons</h2>
				<ul className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-8">
					{(Object.keys(FORK_ILLUSTRATIONS) as ForkIllustration[]).map((name) => (
						<li key={name} className="grid justify-items-center gap-2 rounded-xl bg-fork-soft px-2 py-3 text-center">
							<Illustration name={name} size={60} loading="lazy" />
							<span className="text-[11px] font-medium">{FORK_ILLUSTRATIONS[name]}</span>
						</li>
					))}
				</ul>
			</section>

			<section className="flex flex-col gap-4">
				<div className="flex flex-wrap items-end justify-between gap-3">
					<div>
						<h2 className="fork-display text-[30px]">Choose your companion</h2>
						<p className="mt-1 text-[13px] text-fork-muted">Your buddy is {COMPANIONS[mine].name}. Picking another saves it.</p>
					</div>
				</div>
				<div role="radiogroup" aria-label="Companion" className="grid grid-cols-3 gap-3 sm:grid-cols-6">
					{ANIMALS.map((a) => (
						<button
							key={a}
							type="button"
							role="radio"
							aria-checked={a === mine}
							onClick={() => void choose(a)}
							className={`relative flex cursor-pointer flex-col items-center gap-2 rounded-[17px] border p-4 transition-colors ${a === mine ? "border-calm-focus bg-[#eef3ee]" : "border-fork-line bg-white hover:bg-fork-soft"}`}
						>
							{a === mine && (
								<span className="absolute top-2 right-2 grid size-5 place-items-center rounded-full bg-calm-focus text-white">
									<Check size={12} />
								</span>
							)}
							<BuddyFace animal={a} size={72} />
							<span className="text-[14px] font-semibold">{COMPANIONS[a].name}</span>
						</button>
					))}
				</div>
				<p className="text-[12px] text-fork-muted">
					<b className="text-fork-ink">Meet {COMPANIONS[animal].name}.</b> {COMPANIONS[animal].line}
				</p>
			</section>

			<section className="flex flex-col gap-4">
				<h2 className="fork-display text-[30px]">Every pose</h2>
				<label className="flex items-center gap-2 text-[12px]">
					Show
					<Select value={animal} onChange={(e) => setAnimal(e.target.value as Animal)} className="w-auto py-1.5">
						{ANIMALS.map((a) => (
							<option key={a} value={a}>
								{COMPANIONS[a].name} ({COMPANIONS[a].species})
							</option>
						))}
					</Select>
				</label>
				<Card>
					<p className="text-[12px] font-semibold text-fork-muted">App poses</p>
					<ul className="mt-3 grid grid-cols-3 gap-4 sm:grid-cols-6 lg:grid-cols-11">
						{APP_POSES.map((p) => (
							<li key={p} className="flex flex-col items-center gap-1">
								<Buddy pose={p} animal={animal} size={88} />
								<span className="text-[10px] text-fork-muted">{p}</span>
							</li>
						))}
					</ul>
				</Card>
				<div className="rounded-[17px] bg-calm-paper p-[23px]">
					<p className="text-[12px] font-semibold text-calm-muted">Calm-waters poses (onboarding)</p>
					<ul className="mt-3 grid grid-cols-3 gap-4 sm:grid-cols-5 lg:grid-cols-9">
						{CALM_POSES.map((p) => (
							<li key={p} className="flex flex-col items-center gap-1">
								<Buddy pose={`calm-${p}`} animal={animal} size={96} look="calm" />
								<span className="text-[10px] text-calm-muted">{p}</span>
							</li>
						))}
					</ul>
				</div>
			</section>

			<p className="text-[11px] text-fork-muted">
				Buddy portraits and poses from <code>template/index.html</code>, copied by <code>template/extract_assets.py</code>. Back to <Link to="/" className="underline">the dashboard</Link>.
			</p>

			<Dialog open={dialog} onClose={() => setDialog(false)} title="A dialog">
				<p className="text-fork-muted">Escape, the close button or a click outside closes it.</p>
				<div className="mt-5 flex justify-end">
					<Button size="sm" onClick={() => setDialog(false)}>
						Got it
					</Button>
				</div>
			</Dialog>
		</div>
	);
}
