/** The FORK template's own line icons (its journey.js), drawn in a 20px box. Styled by .j-icon in styles/journey.css. */
const PATHS = {
	check: "M4 10l4 4 8-8",
	arrow: "M3.5 10h13m-5-5 5 5-5 5",
	back: "M16.5 10h-13m5-5-5 5 5 5",
	plus: "M10 4v12M4 10h12",
	minus: "M4 10h12",
	fit: "M7 3H3v4m10-4h4v4M3 13v4h4m10-4v4h-4",
	target: "M10 2.5v3m0 9v3M2.5 10h3m9 0h3m-2.7 0a4.8 4.8 0 1 1-9.6 0 4.8 4.8 0 0 1 9.6 0Z M10 10h.01",
	close: "m5 5 10 10M15 5 5 15",
	flag: "M5 17V3m0 1c4-3 6 3 11 0v8c-5 3-7-3-11 0",
	trail: "M2 14c4-6 5 2 8-4s5-1 8-5 M14 5h4v4",
};

export type IconName = keyof typeof PATHS;

export function Icon({ name }: { name: IconName }) {
	return (
		<svg className="j-icon" viewBox="0 0 20 20" width={20} height={20} aria-hidden>
			<path d={PATHS[name]} />
		</svg>
	);
}
