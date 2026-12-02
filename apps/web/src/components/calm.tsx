import { useEffect, useLayoutEffect, useRef, useState, type ButtonHTMLAttributes, type ReactNode } from "react";
import { buddySrc, type Animal, type Pose } from "@/lib/buddy";
import { objectSvg } from "@/lib/calm";
import { useMyBuddy } from "@/lib/use-my-buddy";

/*
 * The calm-waters building blocks (docs/fork-redesign), rendering the same markup and class names as the
 * FORK template's onboarding views, so styles/calm-waters.css (copied from the template) applies as is.
 */

/** A hand-drawn object (compass, notebook, boat, …): the template's inline SVG. */
export function CalmObject({ name, className = "" }: { name: string; className?: string }) {
	return <span style={{ display: "contents" }} dangerouslySetInnerHTML={{ __html: objectSvg(name, className) }} />;
}

/** The buddy picture (template `mascot.render`). Defaults to the student's own buddy. */
export function Mascot({ pose = "idle", animal, className = "" }: { pose?: Pose; animal?: Animal; className?: string }) {
	const mine = useMyBuddy();
	return <img src={buddySrc(pose, animal ?? mine)} className={`fork-mascot ${className}`} alt="" width={144} height={144} decoding="async" />;
}

// Lines already typed out once stay put when shown again (template buddyDialogue keeps a "seen" set)
const seen = new Set<string>();
const reduced = () => typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;

/**
 * Text the buddy "says": typed out over a moment, the first time a line appears (template buddyDialogue).
 * The full text is always in the DOM for screen readers; a click on it shows it all at once.
 */
export function DialogueLine({ text, id }: { text: string; id: string }) {
	const key = `${id}\n${text}`;
	const [visible, setVisible] = useState<string | null>(null);
	const frame = useRef(0);

	useLayoutEffect(() => {
		if (seen.has(key) || reduced() || text.trim().length <= 4) return;
		seen.add(key);
		if (seen.size > 240) seen.delete(seen.values().next().value!);
		const segmenter = typeof Intl.Segmenter === "function" ? new Intl.Segmenter(undefined, { granularity: "grapheme" }) : null;
		const graphemes = segmenter ? Array.from(segmenter.segment(text), (p) => p.segment) : Array.from(text);
		const chunks = graphemes.length > 105 ? (text.match(/\S+\s*|\s+/gu) ?? [text]) : graphemes;
		let weight = 0;
		const units = chunks.map((v) => {
			weight += /[.!?…]\s*$/u.test(v) ? 2 : /[,;:]\s*$/u.test(v) ? 1.5 : /^\s+$/u.test(v) ? 0.65 : 1;
			return weight;
		});
		const duration = Math.min(1450, Math.max(260, weight * (chunks === graphemes ? 22 : 53)));
		const started = performance.now();
		let count = 0;
		let finished = false;
		const advance = (now: number) => {
			if (count === 0) {
				count = 1;
				setVisible(chunks[0]);
			} else if (now - started >= duration) {
				finished = true;
				setVisible(null);
				return;
			}
			const position = ((now - started) / duration) * weight;
			let next = count;
			while (next < chunks.length && units[next - 1] < position) next += 1;
			if (next !== count) {
				count = next;
				setVisible(chunks.slice(0, count).join(""));
			}
			frame.current = requestAnimationFrame(advance);
		};
		frame.current = requestAnimationFrame(advance);
		return () => {
			cancelAnimationFrame(frame.current);
			if (!finished) seen.delete(key); // interrupted (or StrictMode's rehearsal): type it again next time
		};
	}, [key, text]);

	const revealing = visible !== null;
	return (
		<span className={`buddy-dialogue${revealing ? " is-revealing" : ""}`}>
			<span data-dialogue-copy className={revealing ? "buddy-dialogue-copy" : undefined}>
				{text}
			</span>
			{revealing && (
				<>
					<span className="buddy-dialogue-visible" aria-hidden="true">
						{visible}
					</span>
					<button
						type="button"
						className="buddy-dialogue-reveal"
						aria-label="Reveal full message"
						title="Show full message"
						onClick={() => {
							cancelAnimationFrame(frame.current);
							setVisible(null);
						}}
					/>
				</>
			)}
		</span>
	);
}

type CalmButtonProps = { kind?: "primary" | "secondary" | "text"; arrow?: boolean } & ButtonHTMLAttributes<HTMLButtonElement>;

/** The template's button: primary (forest, with an arrow), secondary (outlined) or text. */
export function CalmButton({ kind = "primary", arrow = kind === "primary", className = "", children, type = "button", ...rest }: CalmButtonProps) {
	return (
		<button type={type} className={`cw-button cw-${kind} ${className}`} {...rest}>
			{children}
			{arrow && <span aria-hidden="true">→</span>}
		</button>
	);
}

/** The step's heading card: an overline, the title the buddy "says", and a line under it. */
/** `size`: a long title (a quiz question) is set smaller so it stays readable */
export function Heading({ kicker, title, intro, id, animate = true, size }: { kicker?: ReactNode; title: string; intro?: ReactNode; id: string; animate?: boolean; size?: "long" | "longer" }) {
	return (
		<div className="cw-heading" data-size={size}>
			{kicker && <p className="cw-overline">{kicker}</p>}
			<h1 id="cw-title" tabIndex={-1}>
				{animate ? <DialogueLine text={title} id={`setup-question:${id}`} /> : title}
			</h1>
			{intro && <p className="cw-intro">{intro}</p>}
		</div>
	);
}

/** Replays the template's ripple and tick animation on an element when it becomes chosen. */
function useRipple<T extends HTMLElement>(pressed: boolean) {
	const ref = useRef<T>(null);
	const was = useRef(pressed);
	useEffect(() => {
		const el = ref.current;
		if (el && pressed && !was.current) {
			el.classList.remove("cw-ripple");
			requestAnimationFrame(() => el.classList.add("cw-ripple"));
		}
		was.current = pressed;
	}, [pressed]);
	return ref;
}

/** A choice card (template `choice`): an object, a label and description, and a tick when pressed. */
export function Choice({ label, description, icon, pressed, onClick, compact = false }: { label: ReactNode; description?: ReactNode; icon: string; pressed: boolean; onClick: () => void; compact?: boolean }) {
	const ref = useRipple<HTMLButtonElement>(pressed);
	return (
		<button ref={ref} type="button" className={`cw-choice ${compact ? "cw-choice-compact" : ""}`} aria-pressed={pressed} onClick={onClick}>
			<CalmObject name={icon} />
			<span className="cw-choice-label">
				<strong>{label}</strong>
				{description && <small>{description}</small>}
			</span>
			<span className="cw-tick" aria-hidden="true">
				<svg viewBox="0 0 16 16">
					<path d="m3 8 3 3 7-7" />
				</svg>
			</span>
		</button>
	);
}

/** A note with an object beside it (template `note`). */
export function Note({ icon = "notebook", children }: { icon?: string; children: ReactNode }) {
	return (
		<div className="cw-note">
			<CalmObject name={icon} />
			<p>{children}</p>
		</div>
	);
}

/** A folding "why" section (template `why`). */
export function Why({ title, children }: { title: string; children: ReactNode }) {
	return (
		<details className="cw-why">
			<summary>{title}</summary>
			<div className="cw-fold">{children}</div>
		</details>
	);
}

/** The step's actions row (template `actions`); the shell moves it into the footer. */
export function Actions({ children }: { children: ReactNode }) {
	return <div className="cw-actions">{children}</div>;
}

/** The template's modal (`.cw-dialog`): a title, a Close button, and the content. */
export function CalmDialog({ open, onClose, title, children }: { open: boolean; onClose: () => void; title: string; children: ReactNode }) {
	const ref = useRef<HTMLDialogElement>(null);
	useEffect(() => {
		const d = ref.current;
		if (!d) return;
		if (open && !d.open) d.showModal();
		if (!open && d.open) d.close();
	}, [open]);
	return (
		<dialog ref={ref} className="cw-dialog" aria-labelledby="cw-dialog-title" onClose={onClose}>
			{open && (
				<>
					<div className="cw-dialog-head">
						<h2 id="cw-dialog-title">{title}</h2>
						<CalmButton kind="text" onClick={onClose}>
							Close
						</CalmButton>
					</div>
					{children}
				</>
			)}
		</dialog>
	);
}
