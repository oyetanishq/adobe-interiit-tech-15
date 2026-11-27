/**
 * Class strings for the logged-in pages, in the same poster style as the plan map and the login
 * pages: paper panels on the sea, ink outlines, hard shadows, Space Mono text. The colours and
 * fonts are the --color-map-* and --font-map-* tokens in global.css.
 */

/** A text input or a select in a form. */
export const inputClass =
	"w-full border-2 border-map-ink bg-white/60 px-3 py-2 text-sm font-normal normal-case tracking-normal text-map-ink outline-none focus:border-map-route focus:shadow-[3px_3px_0_var(--color-map-route)] disabled:opacity-60";

/** A small select inside a table row. */
export const cellSelectClass =
	"max-w-full cursor-pointer border-2 border-map-ink bg-white/60 px-1.5 py-1 text-xs text-map-ink outline-none focus:border-map-route disabled:cursor-default disabled:opacity-60";

/** The label wrapped around a form input. */
export const labelClass = "flex flex-col gap-1.5 text-[11px] font-bold uppercase tracking-wider";

export const linkClass = "font-bold text-map-ink underline decoration-2 underline-offset-2 hover:text-map-route";

/** The one main action of a form. */
export const primaryButtonClass =
	"cursor-pointer border-2 border-map-ink bg-map-route px-4 py-2 text-sm font-bold uppercase tracking-wider text-map-paper shadow-[3px_3px_0_var(--color-map-ink)] outline-offset-2 outline-map-ink transition-[translate,box-shadow] duration-75 hover:-translate-0.5 hover:shadow-[5px_5px_0_var(--color-map-ink)] focus-visible:outline-2 active:translate-[3px] active:shadow-none disabled:pointer-events-none disabled:opacity-60";

/** Any other action, such as the header's links. */
export const buttonClass =
	"flex cursor-pointer items-center gap-1.5 border-2 border-map-ink px-3 py-1.5 text-xs font-bold uppercase tracking-wider shadow-[2px_2px_0_var(--color-map-ink)] outline-offset-2 outline-map-ink focus-visible:outline-2 active:translate-[2px] active:shadow-none disabled:pointer-events-none disabled:opacity-50";

/** A square button that is only an icon, like the zoom buttons on the map. */
export const iconButtonClass =
	"flex size-9 shrink-0 cursor-pointer items-center justify-center border-2 border-map-ink bg-map-paper text-map-ink shadow-[2px_2px_0_var(--color-map-ink)] outline-offset-2 outline-map-ink hover:bg-map-could focus-visible:outline-2 active:translate-[2px] active:shadow-none";

/** A small action that takes something away. */
export const dangerButtonClass =
	"cursor-pointer border-2 border-map-route px-2.5 py-1 text-[11px] font-bold uppercase tracking-wider text-map-route outline-offset-2 outline-map-ink hover:bg-map-route hover:text-map-paper focus-visible:outline-2 disabled:pointer-events-none disabled:opacity-50";

/** A table's column heading. */
export const thClass = "px-4 py-2 text-[10px] font-bold uppercase tracking-wider text-map-muted";

/** A numbered stop, as in the map's key: a semester number. Add one of the STOP colours. */
export const stopClass = "flex size-6 shrink-0 items-center justify-center rounded-full border-2 text-[10px] font-bold";

export const STOP = {
	done: "border-map-done bg-map-done text-map-paper",
	here: "border-map-here bg-map-here text-map-ink",
	upcoming: "border-map-route bg-map-paper text-map-route",
	plain: "border-map-ink bg-map-paper text-map-ink",
};
