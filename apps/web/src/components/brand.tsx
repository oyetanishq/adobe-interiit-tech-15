/**
 * The Kibo logo, from the brand files in public/brand. The symbol's colours read on both backgrounds; the
 * wordmark has an ink copy for light pages and a white one for dark pages, and global.css shows the one that
 * fits the theme (`on` forces one, for surfaces that keep a single look whatever the theme).
 */

type On = "theme" | "light" | "dark";

/** The three-shape symbol alone, tightly cropped (152 × 123) */
export function KiboSymbol({ className = "" }: { className?: string }) {
	return <img className={`kibo-symbol ${className}`} src="/brand/symbol-tight.svg" alt="" draggable={false} />;
}

function Pair({ name, className, on }: { name: string; className: string; on: On }) {
	if (on !== "theme") return <img className={className} src={`/brand/${name}-${on}.svg`} alt="" draggable={false} />;
	return (
		<span className={`kibo-pair ${className}`}>
			<img className="kibo-on-light" src={`/brand/${name}-light.svg`} alt="" draggable={false} />
			<img className="kibo-on-dark" src={`/brand/${name}-dark.svg`} alt="" draggable={false} />
		</span>
	);
}

/** The "kibō" lettering alone, tightly cropped (152 × 61) */
export function KiboWordmark({ className = "", on = "theme" }: { className?: string; on?: On }) {
	return <Pair name="wordmark-tight" className={`kibo-wordmark ${className}`} on={on} />;
}

/** Symbol and lettering side by side, tightly cropped (321 × 123) */
export function KiboLockup({ className = "", on = "theme" }: { className?: string; on?: On }) {
	return <Pair name="horizontal-tight" className={`kibo-lockup ${className}`} on={on} />;
}
