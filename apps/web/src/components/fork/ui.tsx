import { useEffect, useRef, type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes, type TextareaHTMLAttributes } from "react";
import { Link, type LinkProps } from "react-router";
import { ArrowRight, X } from "lucide-react";
import { buttonClass, cardClass, eyebrowClass, fieldClass, type ButtonSize, type ButtonVariant, type Look } from "@/lib/fork-styles";

/*
 * The FORK building blocks (docs/fork-redesign): buttons, cards, chips, headers, fields, a progress
 * bar and a dialog. Every one takes `look`: "app" (default) or "calm" for onboarding.
 */

type ButtonStyle = { variant?: ButtonVariant; size?: ButtonSize; look?: Look; arrow?: boolean };

export function Button({ variant, size, look, arrow, className = "", children, type = "button", ...rest }: ButtonStyle & ButtonHTMLAttributes<HTMLButtonElement>) {
	return (
		<button type={type} className={`${buttonClass(variant, size, look)} ${className}`} {...rest}>
			{children}
			{arrow && <ArrowRight size={14} aria-hidden />}
		</button>
	);
}

export function ButtonLink({ variant, size, look, arrow, className = "", children, ...rest }: ButtonStyle & LinkProps) {
	return (
		<Link className={`${buttonClass(variant, size, look)} ${className}`} {...rest}>
			{children}
			{arrow && <ArrowRight size={14} aria-hidden />}
		</Link>
	);
}

export function Card({ tone = "plain", className = "", children, as: Tag = "section" }: { tone?: keyof typeof cardClass; className?: string; children: ReactNode; as?: "section" | "div" | "article" | "li" }) {
	return <Tag className={`${cardClass[tone]} ${className}`}>{children}</Tag>;
}

const CHIP = {
	plain: "border-[color:light-dark(#e0e1e5,#2a2b2e)] bg-[color:light-dark(#f7f7f9,#1b1b1c)] text-[color:light-dark(#676a72,#94979f)]",
	dark: "border-fork-ink bg-fork-ink text-white",
	calm: "border-calm-line bg-calm-water text-calm-forest",
	done: "border-[color:light-dark(#cfe3d6,#25322a)] bg-[color:light-dark(#eaf4ee,#1b211e)] text-[color:light-dark(#2f6b4b,#76b390)]",
	alert: "border-[color:light-dark(#f0d3cc,#3e2b27)] bg-[color:light-dark(#fbeee9,#251e1b)] text-[color:light-dark(#a4442f,#e07a63)]",
};

export function Chip({ tone = "plain", className = "", children }: { tone?: keyof typeof CHIP; className?: string; children: ReactNode }) {
	return <span className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[10px] font-semibold whitespace-nowrap ${CHIP[tone]} ${className}`}>{children}</span>;
}

export function Eyebrow({ children, dot = true }: { children: ReactNode; dot?: boolean }) {
	return (
		<p className={`flex items-center gap-2 ${eyebrowClass}`}>
			{dot && <span aria-hidden className="size-1.5 rounded-full bg-fork-muted" />}
			{children}
		</p>
	);
}

/** A page's title block: eyebrow, big heading, one line under it, and actions on the right. */
export function PageHeader({ eyebrow, title, sub, actions }: { eyebrow?: ReactNode; title: ReactNode; sub?: ReactNode; actions?: ReactNode }) {
	return (
		<header className="flex flex-wrap items-start justify-between gap-x-8 gap-y-3">
			<div className="min-w-0">
				{eyebrow && <Eyebrow>{eyebrow}</Eyebrow>}
				<h1 className="fork-display mt-3 text-[36px] text-fork-ink sm:text-[46px]">{title}</h1>
				{sub && <p className="mt-2 max-w-[560px] text-[13px] leading-[1.75] text-fork-muted">{sub}</p>}
			</div>
			{actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
		</header>
	);
}

export function Field({ label, hint, children, look = "app" }: { label: ReactNode; hint?: ReactNode; children: ReactNode; look?: Look }) {
	const muted = look === "calm" ? "text-calm-muted" : "text-fork-muted";
	return (
		<label className="flex flex-col gap-1.5">
			<span className={`text-[12px] font-semibold ${look === "calm" ? "text-calm-ink" : "text-fork-ink"}`}>{label}</span>
			{children}
			{hint && <span className={`text-[11px] ${muted}`}>{hint}</span>}
		</label>
	);
}

export function Input({ look = "app", className = "", ...rest }: { look?: Look } & InputHTMLAttributes<HTMLInputElement>) {
	return <input className={`${fieldClass[look]} ${className}`} {...rest} />;
}

export function Select({ look = "app", className = "", ...rest }: { look?: Look } & SelectHTMLAttributes<HTMLSelectElement>) {
	return <select className={`${fieldClass[look]} ${className}`} {...rest} />;
}

export function TextArea({ look = "app", className = "", ...rest }: { look?: Look } & TextareaHTMLAttributes<HTMLTextAreaElement>) {
	return <textarea className={`${fieldClass[look]} ${className}`} {...rest} />;
}

/** Onboarding's progress: the phase name and percent over a thin bar. */
export function ProgressBar({ label, percent, look = "calm" }: { label: string; percent: number; look?: Look }) {
	const p = Math.max(0, Math.min(100, Math.round(percent)));
	const calm = look === "calm";
	return (
		<div className="flex w-40 flex-col items-center gap-1.5" role="progressbar" aria-valuenow={p} aria-valuemin={0} aria-valuemax={100} aria-label={`${label}, ${p}%`}>
			<p className={`text-[11px] font-semibold ${calm ? "text-calm-muted" : "text-fork-muted"}`}>
				{label} <b className={`ml-1.5 ${calm ? "text-calm-ink" : "text-fork-ink"}`}>{p}%</b>
			</p>
			<span className={`h-1 w-full overflow-hidden rounded-full ${calm ? "bg-calm-line" : "bg-fork-line"}`}>
				<span className={`block h-full rounded-full transition-[width] duration-500 ease-calm ${calm ? "bg-calm-focus" : "bg-fork-deep"}`} style={{ width: `${p}%` }} />
			</span>
		</div>
	);
}

/** A modal dialog on the native <dialog>: Escape and the close button both close it. */
export function Dialog({ open, onClose, title, children, look = "app", wide = false }: { open: boolean; onClose: () => void; title: ReactNode; children: ReactNode; look?: Look; wide?: boolean }) {
	const ref = useRef<HTMLDialogElement>(null);
	useEffect(() => {
		const d = ref.current;
		if (!d) return;
		if (open && !d.open) d.showModal();
		if (!open && d.open) d.close();
	}, [open]);
	const calm = look === "calm";
	return (
		<dialog
			ref={ref}
			onClose={onClose}
			onClick={(e) => e.target === ref.current && onClose()}
			className={`m-auto ${wide ? "w-[min(94vw,780px)]" : "w-[min(92vw,520px)]"} rounded-[22px] border p-0 backdrop:bg-[#191d29]/30 ${calm ? "border-calm-line bg-calm-white text-calm-ink" : "border-fork-line bg-white text-fork-ink"}`}
		>
			<div className="flex items-start justify-between gap-4 px-6 pt-5">
				<h2 className="fork-display text-[24px]">{title}</h2>
				<button type="button" onClick={onClose} aria-label="Close" className="cursor-pointer rounded-full p-1.5 hover:bg-black/5">
					<X size={16} />
				</button>
			</div>
			<div className="px-6 pt-3 pb-6 text-[13px] leading-relaxed">{children}</div>
		</dialog>
	);
}

/** A quiet line while something loads. */
export function Loading({ children = "Loading…" }: { children?: ReactNode }) {
	return (
		<p role="status" className="text-[13px] text-fork-muted">
			{children}
		</p>
	);
}

/** Something went wrong: a soft red note. */
export function ErrorNote({ children }: { children: ReactNode }) {
	return (
		<p role="alert" className="rounded-[14px] border border-[color:light-dark(#f0d3cc,#3e2b27)] bg-[color:light-dark(#fbeee9,#251e1b)] px-4 py-3 text-[13px] font-medium text-[color:light-dark(#a4442f,#e07a63)]">
			{children}
		</p>
	);
}
