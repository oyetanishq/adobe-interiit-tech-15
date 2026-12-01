/**
 * Class strings for the FORK look (docs/fork-redesign), shared by components/fork and pages.
 * "app" is the cool grey/white look of the logged-in app; "calm" is the warm onboarding look.
 */

export type Look = "app" | "calm";
export type ButtonVariant = "primary" | "secondary" | "ghost";
export type ButtonSize = "md" | "sm";

const base =
	"inline-flex cursor-pointer items-center justify-center gap-2.5 rounded-full border font-semibold whitespace-nowrap transition-[background-color,border-color,color,box-shadow,scale] duration-200 active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-offset-3";

const looks: Record<Look, Record<ButtonVariant, string>> = {
	app: {
		primary: "border-fork-ink bg-fork-ink text-white hover:bg-fork-deep focus-visible:outline-fork-deep",
		secondary: "border-[color:light-dark(#dcdce0,#2f2f31)] bg-white text-fork-ink hover:bg-fork-soft focus-visible:outline-fork-deep",
		ghost: "border-transparent bg-transparent text-fork-ink hover:bg-fork-hover focus-visible:outline-fork-deep",
	},
	calm: {
		primary: "border-calm-forest bg-calm-forest text-white shadow-[0_3px_7px_light-dark(#2b473326,#0000005e)] hover:bg-[color:light-dark(#2f4a43,#a2c0b7)] focus-visible:outline-calm-focus",
		secondary: "border-calm-line bg-calm-white text-calm-forest hover:border-calm-sage focus-visible:outline-calm-focus",
		ghost: "border-transparent bg-transparent text-calm-forest hover:bg-calm-water focus-visible:outline-calm-focus",
	},
};

const sizes: Record<Look, Record<ButtonSize, string>> = {
	app: { md: "px-[19px] py-[12px] text-[12px]", sm: "px-[13px] py-[8px] text-[11px]" },
	calm: { md: "min-h-[43px] px-4 py-2 text-[0.83rem]", sm: "min-h-9 px-3.5 py-1.5 text-[0.78rem]" },
};

export function buttonClass(variant: ButtonVariant = "primary", size: ButtonSize = "md", look: Look = "app"): string {
	return `${base} ${looks[look][variant]} ${sizes[look][size]}`;
}

export const cardClass = {
	plain: "rounded-[17px] border border-fork-line bg-fork-paper p-[23px]",
	soft: "rounded-[17px] bg-fork-soft p-[23px]",
	hero: "fork-hero rounded-[24px] p-8 sm:p-10",
	calm: "rounded-[22px] border border-calm-line bg-calm-white p-6 shadow-[0_16px_42px_light-dark(#283a3012,#00000032)]",
};

export const eyebrowClass = "text-[10px] font-bold tracking-[0.09em] text-fork-muted uppercase";

export const fieldClass = {
	app: "w-full rounded-[11px] border border-fork-line bg-white px-3.5 py-2.5 text-[13px] text-fork-ink placeholder:text-fork-muted/70 focus:border-fork-deep focus:outline-none",
	calm: "w-full rounded-[11px] border border-calm-line bg-calm-white px-3.5 py-2.5 text-[13px] text-calm-ink placeholder:text-calm-muted/70 focus:border-calm-focus focus:outline-none",
};

export const iconButtonClass =
	"inline-flex size-10 cursor-pointer items-center justify-center rounded-full border border-fork-line bg-white text-fork-ink transition-colors hover:bg-fork-soft focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-fork-deep";
