/**
 * The case room's pictures, ported from the template (template/the-last-semester, "Illustration"): the view from
 * the investigator's window (a campus by a lake, in seven lighting stages from dusk to dawn), the office of the
 * opening screen, and sepia portraits. All are SVG markup built from fixed seeds: nothing here comes from a user,
 * so it is safe to render as HTML. docs/assessment/sql-game/sql-case-room.md, section 5.
 */

let seed = 7;
const rnd = () => {
	seed = (seed * 16807) % 2147483647;
	return (seed - 1) / 2147483646;
};

export const STAGES = ["Dusk", "Deep dusk", "Blue hour", "Night", "Midnight", "Pre-dawn", "Dawn"];
const SKY = [
	["#2b2a48", "#7b4c60", "#e1905e"],
	["#1d2040", "#4a3a5e", "#a5615b"],
	["#0f1c3a", "#203b66", "#4b6b8f"],
	["#070c1c", "#0e1a33", "#1d2b46"],
	["#04060f", "#080d1d", "#121a2c"],
	["#0d1428", "#2b3152", "#6c5b73"],
	["#38496f", "#b98479", "#f1c487"],
];
const WATER = [
	["#5a3a48", "#1a1622"],
	["#3a2c45", "#121423"],
	["#1f3354", "#0b1426"],
	["#0c1830", "#060a14"],
	["#08101f", "#04060c"],
	["#262a45", "#0b0f1c"],
	["#a97d72", "#2c3349"],
];
const STARS = [0, 0.25, 0.6, 1, 1, 0.55, 0];
const WINDOWS = [0.55, 0.85, 1, 0.9, 0.55, 0.4, 0.12];
const LAMP = [0.5, 0.7, 0.85, 1, 1, 0.8, 0.22];
const MOON = [
	[120, 360, 0],
	[150, 230, 0.8],
	[250, 140, 1],
	[420, 78, 1],
	[600, 66, 1],
	[790, 140, 0.85],
	[900, 220, 0.25],
];
const SUN = [
	[820, 262, 1],
	[860, 330, 0],
	[700, 360, 0],
	[500, 380, 0],
	[300, 380, 0],
	[170, 340, 0],
	[170, 258, 1],
];
const PAR = [3, 7, 13]; // parallax units per stage: far, mid, near

/** The sky stage for a share of the case solved: 0 of 9 is dusk, all of them dawn. */
export function stageFor(solved: number, total: number): number {
	if (!total) return 0;
	return Math.min(STAGES.length - 1, Math.round((solved / total) * (STAGES.length - 1)));
}

/** One building's lit windows, on a regular grid (hostels and departments keep their lights in rows). */
function windows(x: number, top: number, w: number, bottom: number, gapX: number, gapY: number, odds: number): string {
	let out = "";
	for (let wy = top + 5; wy < bottom - 5; wy += gapY)
		for (let wx = x + 3; wx < x + w - 4; wx += gapX)
			if (rnd() < odds) out += `<rect x="${wx}" y="${wy}" width="2.6" height="3.6" fill="${rnd() < 0.15 ? "#cfe3df" : "#f2c27a"}"/>`;
	return out;
}

/** The view: a campus across a lake, with a clock tower on the near bank. viewBox 0 0 1000 400; `p` keeps ids unique. */
export function campus(p: string): string {
	seed = 11;
	let defs = "",
		sky = "",
		water = "";
	SKY.forEach((c, i) => {
		defs += `<linearGradient id="${p}s${i}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${c[0]}"/><stop offset=".62" stop-color="${c[1]}"/><stop offset="1" stop-color="${c[2]}"/></linearGradient>`;
		sky += `<rect class="sky" data-i="${i}" x="-120" y="-20" width="1240" height="320" fill="url(#${p}s${i})"/>`;
	});
	WATER.forEach((c, i) => {
		defs += `<linearGradient id="${p}w${i}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${c[0]}"/><stop offset="1" stop-color="${c[1]}"/></linearGradient>`;
		water += `<rect class="water" data-i="${i}" x="-120" y="289" width="1240" height="130" fill="url(#${p}w${i})"/>`;
	});
	defs += `<radialGradient id="${p}sun"><stop offset="0" stop-color="#ffe2a8"/><stop offset=".35" stop-color="#f6b469" stop-opacity=".9"/><stop offset="1" stop-color="#f6b469" stop-opacity="0"/></radialGradient>
  <radialGradient id="${p}moon"><stop offset="0" stop-color="#f4efe0"/><stop offset=".25" stop-color="#e9e1c9" stop-opacity=".9"/><stop offset=".3" stop-color="#cfd6e6" stop-opacity=".18"/><stop offset="1" stop-color="#cfd6e6" stop-opacity="0"/></radialGradient>
  <radialGradient id="${p}halo"><stop offset="0" stop-color="#fff0c8"/><stop offset=".3" stop-color="#ffc870" stop-opacity=".6"/><stop offset="1" stop-color="#ffc870" stop-opacity="0"/></radialGradient>`;

	let stars = "";
	for (let i = 0; i < 80; i++) {
		const x = rnd() * 1000,
			y = rnd() * 200,
			r = rnd() < 0.12 ? 1.4 : 0.7 + rnd() * 0.5;
		stars += `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${r.toFixed(2)}" fill="#f3ecd8"${rnd() < 0.25 ? ' class="tw"' : ""}/>`;
	}
	const far = `<path d="M-120 292 L-120 238 C-40 214 40 232 120 220 C210 206 260 236 340 228 C430 218 470 196 560 204 C650 212 700 232 790 222 C880 212 950 200 1040 214 L1120 220 L1120 292 Z" fill="#1b2034"/>
  <path d="M-120 292 L-120 258 C0 246 90 262 200 252 C320 242 420 262 520 256 C640 248 760 262 880 252 C980 246 1060 256 1120 252 L1120 292Z" fill="#141829"/>`;

	// across the lake: hostel blocks, departments, the library's dome, a water tank, trees between them
	const ink = "#0e121e";
	let blocks = "",
		wins = "",
		trees = "";
	let x = 30;
	let kind = 0;
	while (x < 650) {
		const k = kind++ % 6;
		if (k === 2 && x > 200 && x < 480) {
			// the library: a low hall under a dome
			const w = 92;
			blocks += `<rect x="${x}" y="244" width="${w}" height="48" fill="${ink}"/><rect x="${x + 30}" y="226" width="32" height="20" fill="${ink}"/>
      <path d="M${x + 24} 228 C${x + 26} 196 ${x + 66} 196 ${x + 68} 228Z" fill="${ink}"/><rect x="${x + 45}" y="186" width="2" height="16" fill="${ink}"/>`;
			for (let c = 0; c < 6; c++) blocks += `<rect x="${x + 8 + c * 14}" y="252" width="5" height="40" fill="#151a28"/>`;
			wins += windows(x, 252, w, 292, 14, 12, 0.35);
			x += w + 8;
		} else if (k === 4) {
			// the water tank on its legs
			blocks += `<path d="M${x + 4} 292 L${x + 12} 222 L${x + 22} 222 L${x + 30} 292" stroke="${ink}" stroke-width="3" fill="none"/>
      <path d="M${x + 8} 262 L${x + 26} 262 M${x + 10} 244 L${x + 24} 244" stroke="${ink}" stroke-width="2"/>
      <rect x="${x + 2}" y="200" width="30" height="24" rx="3" fill="${ink}"/><path d="M${x} 202 L${x + 17} 190 L${x + 34} 202Z" fill="${ink}"/>`;
			x += 40;
		} else {
			// a hostel block (long, regular windows) or a department (taller, fewer)
			const hostel = k % 2 === 0;
			const w = hostel ? 60 + Math.floor(rnd() * 40) : 26 + Math.floor(rnd() * 22);
			const h = hostel ? 34 + Math.floor(rnd() * 22) : 50 + Math.floor(rnd() * (x > 200 && x < 470 ? 60 : 34));
			blocks += `<rect x="${x}" y="${292 - h}" width="${w}" height="${h}" fill="${ink}"/>`;
			if (!hostel && rnd() < 0.4) blocks += `<rect x="${x + w / 2 - 1}" y="${292 - h - 12}" width="2" height="12" fill="${ink}"/>`;
			wins += windows(x, 292 - h, w, 290, hostel ? 6 : 6, hostel ? 7 : 8, hostel ? 0.38 : 0.24);
			x += w + 3 + Math.floor(rnd() * 6);
		}
		if (rnd() < 0.55) {
			// a tree or two in front
			const tx = x - 6 + rnd() * 10,
				r = 7 + rnd() * 7;
			trees += `<ellipse cx="${tx.toFixed(0)}" cy="${(290 - r).toFixed(0)}" rx="${r.toFixed(1)}" ry="${(r * 1.1).toFixed(1)}" fill="#0a0d17"/>`;
		}
	}
	let refl = "";
	for (let i = 0; i < 46; i++) {
		const rx = 50 + rnd() * 600,
			ry = 296 + rnd() * 40;
		refl += `<rect x="${rx.toFixed(0)}" y="${ry.toFixed(0)}" width="${(4 + rnd() * 10).toFixed(0)}" height="1.2" fill="#f2c27a" opacity="${(0.2 + rnd() * 0.5).toFixed(2)}"/>`;
	}
	let ripples = "";
	for (let i = 0; i < 26; i++) {
		const rx = -60 + rnd() * 1100,
			ry = 300 + rnd() * 90;
		ripples += `<rect x="${rx.toFixed(0)}" y="${ry.toFixed(0)}" width="${(20 + rnd() * 60).toFixed(0)}" height="1" fill="#cfd6e6" opacity="${(0.05 + rnd() * 0.12).toFixed(2)}"/>`;
	}

	// the near bank: the main building, its clock tower (the clock face is lit at night), and a jetty with a boat
	const near = `
   <path d="M660 300 C700 272 740 266 790 262 C850 258 880 248 930 252 C990 256 1040 268 1120 266 L1120 420 L660 420Z" fill="#090b12"/>
   <g fill="#0b0e17">
     <rect x="712" y="208" width="160" height="58"/><rect x="708" y="202" width="168" height="8"/>
     ${[0, 1, 2, 3, 4].map((i) => `<rect x="${722 + i * 30}" y="214" width="4" height="48" fill="#10141f"/>`).join("")}
     <rect x="742" y="226" width="16" height="20" fill="#2a2016"/><rect x="742" y="226" width="16" height="20" class="win gal" fill="#f0b766"/>
     <rect x="770" y="226" width="16" height="20" class="win" fill="#f2c27a"/><rect x="826" y="226" width="16" height="20" fill="#151925"/>
     <rect x="886" y="118" width="30" height="148"/><rect x="882" y="112" width="38" height="8"/>
     <path d="M884 112 L901 82 L918 112Z"/><rect x="900" y="66" width="2" height="18"/>
   </g>
   <circle cx="901" cy="134" r="9" fill="#ffd796" class="lamp"/>
   <path d="M901 134 L901 128 M901 134 L905 136" stroke="#3a2a18" stroke-width="1.4"/>
   <circle cx="901" cy="134" r="34" fill="url(#${p}halo)" class="halo"/>
   <g fill="#06080d"><path d="M-120 330 L250 330 L250 338 L-120 338Z"/>
     ${[0, 40, 80, 120, 160, 200, 240].map((px) => `<rect x="${px - 6}" y="330" width="5" height="40"/>`).join("")}
     <path d="M70 322 L190 322 L176 334 L84 334Z"/><rect x="96" y="314" width="70" height="3"/>
   </g>`;
	const lightRefl = `<g class="lrefl">${[0, 1, 2, 3, 4, 5, 6, 7].map((i) => `<rect x="${893 - i * 2}" y="${300 + i * 12}" width="${18 + i * 4}" height="2" fill="#ffd28a" opacity="${(0.5 - i * 0.05).toFixed(2)}"/>`).join("")}</g>`;

	return `<defs>${defs}</defs>
  <rect x="-120" y="-20" width="1240" height="440" fill="#120f1a"/>
  <g class="skies">${sky}</g>
  <g class="stars">${stars}</g>
  <circle class="moon" r="40" cx="0" cy="0" fill="url(#${p}moon)"/>
  <circle class="sun" r="70" cx="0" cy="0" fill="url(#${p}sun)"/>
  <g class="lay far">${far}</g>
  <g class="lay mid"><g>${blocks}${trees}</g><g class="wins">${wins}</g></g>
  <g class="waters">${water}</g>
  <g class="lay mid refl">${refl}</g>
  <g class="ripples">${ripples}</g>
  <g class="lay near">${lightRefl}${near}</g>`;
}

/** Light one view (an `svg.hb`) for a stage: sky and water fade in, lights dim at dawn, the moon and sun move. */
export function setStage(svg: SVGSVGElement | null, stage: number, instant: boolean): void {
	if (!svg) return;
	svg.classList.toggle("instant", instant);
	svg.querySelectorAll<SVGElement>(".sky,.water").forEach((r) => {
		r.style.opacity = Number(r.dataset.i) <= stage ? "1" : "0";
	});
	const set = (sel: string, f: (el: SVGElement) => void) => svg.querySelectorAll<SVGElement>(sel).forEach(f);
	set(".stars", (el) => (el.style.opacity = String(STARS[stage])));
	set(".wins", (el) => (el.style.opacity = String(WINDOWS[stage])));
	set(".refl", (el) => (el.style.opacity = String(WINDOWS[stage] * 0.9)));
	set(".halo,.lrefl,.lamp", (el) => (el.style.opacity = String(LAMP[stage])));
	const [mx, my, mo] = MOON[stage],
		[sx, sy, so] = SUN[stage];
	set(".moon", (el) => {
		el.style.transform = `translate(${mx}px,${my}px)`;
		el.style.opacity = String(mo);
	});
	set(".sun", (el) => {
		el.style.transform = `translate(${sx}px,${sy}px)`;
		el.style.opacity = String(so);
	});
	set(".lay.far", (el) => (el.style.transform = `translateX(${-stage * PAR[0]}px)`));
	set(".lay.mid", (el) => (el.style.transform = `translateX(${-stage * PAR[1]}px)`));
	set(".lay.near", (el) => (el.style.transform = `translateX(${-stage * PAR[2]}px)`));
}

/** The investigator's office for the opening screen: a desk under a lamp, a window onto the campus. viewBox 0 0 1600 900 */
export function office(): string {
	let rain = "";
	seed = 5;
	for (let i = 0; i < 60; i++) {
		const x = 790 + rnd() * 540,
			y = 120 + rnd() * 400,
			l = 10 + rnd() * 26;
		rain += `<line x1="${x.toFixed(0)}" y1="${y.toFixed(0)}" x2="${(x - 2).toFixed(0)}" y2="${(y + l).toFixed(0)}"/>`;
	}
	let slats = "";
	for (let i = 0; i < 7; i++)
		slats += `<rect x="772" y="${112 + i * 13}" width="556" height="9" fill="#2a2119" opacity=".95"/><rect x="772" y="${112 + i * 13}" width="556" height="2" fill="#5a4630" opacity=".7"/>`;
	let grain = "";
	for (let i = 0; i < 18; i++) {
		const y = 690 + i * 12 + rnd() * 6;
		grain += `<path d="M0 ${y.toFixed(0)} C400 ${(y - 6).toFixed(0)} 800 ${(y + 8).toFixed(0)} 1600 ${(y - 4).toFixed(0)}" stroke="#1a110b" stroke-width="${(1 + rnd() * 2).toFixed(1)}" fill="none" opacity=".5"/>`;
	}
	const view = campus("o");
	return `<defs>
    <linearGradient id="cr-wall" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#17120e"/><stop offset=".45" stop-color="#241b14"/><stop offset="1" stop-color="#120e0b"/></linearGradient>
    <linearGradient id="cr-desk" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#4a3122"/><stop offset=".08" stop-color="#36241a"/><stop offset="1" stop-color="#160e09"/></linearGradient>
    <radialGradient id="cr-lampglow" cx="890" cy="610" r="520" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="#ffcf7a" stop-opacity=".55"/><stop offset=".4" stop-color="#e59a45" stop-opacity=".16"/><stop offset="1" stop-color="#e59a45" stop-opacity="0"/></radialGradient>
    <linearGradient id="cr-shade" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#3f7a55"/><stop offset="1" stop-color="#173a26"/></linearGradient>
    <linearGradient id="cr-cone" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffe2a0" stop-opacity=".45"/><stop offset="1" stop-color="#ffe2a0" stop-opacity="0"/></linearGradient>
    <filter id="cr-rough"><feTurbulence type="fractalNoise" baseFrequency=".035" numOctaves="2" seed="3"/><feDisplacementMap in="SourceGraphic" scale="3.2"/></filter>
    <filter id="cr-grain" x="0" y="0" width="100%" height="100%"><feTurbulence type="fractalNoise" baseFrequency=".9" numOctaves="2" stitchTiles="stitch"/><feColorMatrix values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 .22 0"/></filter>
    <radialGradient id="cr-vig" cx="50%" cy="45%" r="75%"><stop offset=".55" stop-color="#000" stop-opacity="0"/><stop offset="1" stop-color="#000" stop-opacity=".75"/></radialGradient>
  </defs>
  <rect width="1600" height="900" fill="url(#cr-wall)"/>
  ${Array.from({ length: 22 }, (_, i) => `<rect x="${i * 76}" y="0" width="2" height="690" fill="#000" opacity=".18"/>`).join("")}
  <rect x="0" y="600" width="1600" height="14" fill="#1a130e"/>
  <g filter="url(#cr-rough)">
    <rect x="742" y="84" width="616" height="494" fill="#2d2016"/>
    <rect x="752" y="94" width="596" height="474" fill="#1a130d"/>
  </g>
  <svg class="hb" x="772" y="112" width="556" height="440" viewBox="0 0 1000 400" preserveAspectRatio="xMaxYMid slice">${view}</svg>
  <g class="rain" stroke="#c9d6e6" stroke-width="1" opacity=".22">${rain}</g>
  ${slats}
  <rect x="772" y="112" width="556" height="440" fill="#0b0d14" opacity=".12"/>
  <g filter="url(#cr-rough)" fill="#2a1e15">
    <rect x="1043" y="112" width="14" height="440"/><rect x="772" y="324" width="556" height="12"/>
    <rect x="730" y="560" width="640" height="26" fill="#3a2a1d"/><rect x="730" y="560" width="640" height="4" fill="#6a4f35"/>
  </g>
  <g filter="url(#cr-rough)"><path d="M1440 150 C1470 150 1482 170 1488 220 L1510 470 C1470 480 1420 480 1392 470 L1410 220 C1414 172 1420 150 1440 150Z" fill="#2a241c"/>
  <path d="M1408 132 C1420 112 1462 112 1474 132 L1488 140 L1394 140Z" fill="#1c1813"/><circle cx="1441" cy="148" r="5" fill="#6a5434"/></g>
  <g filter="url(#cr-rough)" transform="translate(-372 0)">
    <path d="M1132 900 L1146 560 C1150 470 1176 440 1214 428 L1236 420 C1268 410 1296 416 1312 440 C1336 476 1338 560 1340 640 L1352 900Z" fill="#0b0a0a"/>
    <path d="M1230 420 C1226 396 1228 372 1244 360 C1262 348 1286 356 1290 380 C1292 398 1288 414 1276 422Z" fill="#0d0b0b"/>
    <path d="M1236 344 C1238 326 1252 318 1266 318 C1282 318 1292 330 1292 346 C1294 362 1290 372 1280 376 C1262 382 1240 374 1236 360Z" fill="#0b0909"/>
    <path d="M1148 560 C1152 470 1176 440 1214 428" stroke="#e0a25a" stroke-width="3" fill="none" opacity=".45"/>
    <path d="M1228 400 C1226 380 1232 368 1244 360" stroke="#e0a25a" stroke-width="2" fill="none" opacity=".4"/>
  </g>
  <rect x="0" y="672" width="1600" height="228" fill="url(#cr-desk)"/>${grain}
  <rect x="0" y="668" width="1600" height="8" fill="#5c3e29"/>
  <rect width="1600" height="900" fill="url(#cr-lampglow)"/>
  <path d="M812 548 L968 548 L1060 760 L720 760Z" fill="url(#cr-cone)"/>
  <g filter="url(#cr-rough)" transform="translate(360 0)">
    <path d="M560 740 L840 716 L866 842 L578 870Z" fill="#a8844f"/>
    <path d="M590 732 L820 714 L838 832 L604 852Z" fill="#e6dcc3"/>
    ${[0, 1, 2, 3, 4, 5, 6].map((i) => `<path d="M612 ${756 + i * 13} L${790 - (i % 3) * 30} ${740 + i * 13}" stroke="#7a6a52" stroke-width="2"/>`).join("")}
    <rect x="612" y="736" width="70" height="10" fill="#8b2c25" opacity=".85" transform="rotate(-5 612 736)"/>
    <g transform="rotate(8 930 770)"><rect x="880" y="712" width="118" height="134" fill="#efe6d2"/><rect x="890" y="722" width="98" height="92" fill="#2c2620"/>
      <path d="M915 814 C915 780 925 760 939 760 C953 760 963 780 963 814Z" fill="#4a4036"/><circle cx="939" cy="752" r="14" fill="#4a4036"/></g>
    <g transform="rotate(-12 1040 800)"><rect x="996" y="742" width="104" height="120" fill="#e7dcc4"/><rect x="1005" y="751" width="86" height="80" fill="#29231d"/>
      <path d="M1014 831 L1030 800 L1050 812 L1074 786 L1082 831Z" fill="#3a332b"/></g>
  </g>
  <g filter="url(#cr-rough)" transform="translate(-720 0)">
    <path d="M1180 820 L1200 700 L1490 700 L1510 820Z" fill="#141313"/>
    <rect x="1216" y="672" width="258" height="34" rx="6" fill="#1d1b1a"/><rect x="1236" y="680" width="218" height="16" rx="3" fill="#0c0b0a"/>
    ${[0, 1, 2, 3].map((r) => Array.from({ length: 12 }, (_, k) => `<rect x="${1214 + k * 22 + r * 5}" y="${722 + r * 22}" width="17" height="15" rx="2" fill="#2b2927" stroke="#56514b"/>`).join("")).join("")}
  </g>
  <g filter="url(#cr-rough)"><path d="M120 800 C120 760 150 740 210 740 C270 740 300 760 300 800 L300 830 L120 830Z" fill="#12100f"/>
    <circle cx="210" cy="792" r="28" fill="#1d1a18" stroke="#3a3530"/><path d="M118 744 C140 716 280 716 302 744 L290 756 C270 740 150 740 130 756Z" fill="#191614"/></g>
  <g filter="url(#cr-rough)" transform="translate(400 0)"><ellipse cx="1120" cy="872" rx="56" ry="12" fill="#0d0907" opacity=".6"/>
    <path d="M1078 800 L1162 800 L1154 866 L1086 866Z" fill="#d8cfbb"/><ellipse cx="1120" cy="800" rx="42" ry="9" fill="#3a2414"/>
    <path d="M1160 814 C1186 814 1186 846 1156 846" stroke="#d8cfbb" stroke-width="7" fill="none"/></g>
  <g filter="url(#cr-rough)" transform="translate(420 0)">
    <ellipse cx="470" cy="752" rx="86" ry="18" fill="#6e5228"/><ellipse cx="470" cy="746" rx="86" ry="16" fill="#a0783a"/>
    <rect x="462" y="586" width="16" height="160" fill="#b38945"/><rect x="466" y="586" width="4" height="160" fill="#e6c27a" opacity=".6"/>
    <path d="M372 560 C376 520 420 506 470 506 C520 506 564 520 568 560Z" fill="url(#cr-shade)"/>
    <path d="M372 560 L568 560 L560 572 L380 572Z" fill="#c99a4e"/>
    <path d="M396 534 C420 520 450 516 470 516" stroke="#86c29a" stroke-width="3" fill="none" opacity=".5"/>
    <ellipse cx="470" cy="572" rx="88" ry="6" fill="#ffe6a8" opacity=".85"/>
  </g>
  <rect width="1600" height="900" filter="url(#cr-grain)" opacity=".7"/>
  <rect width="1600" height="900" fill="url(#cr-vig)"/>`;
}

// ── portraits ────────────────────────────────────────────────────────────────

export interface Look {
	skin?: string;
	hair?: string;
	bob?: boolean;
	long?: boolean;
	slick?: boolean;
	bald?: boolean;
	hat?: boolean;
	glasses?: boolean;
	beard?: boolean;
	mous?: boolean;
	tie?: boolean;
	bow?: boolean;
	ear?: boolean;
	shadow?: boolean;
}

const SKINS = ["#c8b08c", "#b89a76", "#c2a682", "#b4946e", "#a8875f", "#c6ab88"];
const HAIRS = ["#1c1612", "#241a14", "#2a231d", "#3a2a20", "#14110e"];

function hash(s: string): number {
	let h = 2166136261;
	for (const c of s) h = Math.imul(h ^ c.charCodeAt(0), 16777619);
	return h >>> 0;
}

/** A look for someone the case didn't describe: fixed by their key, so it never changes between visits. */
export function lookFor(key: string, look?: Look | null): Look {
	if (look && Object.keys(look).length) return { skin: SKINS[hash(key) % SKINS.length], hair: HAIRS[hash(key + "h") % HAIRS.length], ...look };
	const h = hash(key);
	const style = (["bob", "long", "slick", "short"] as const)[h % 4];
	return {
		skin: SKINS[(h >> 3) % SKINS.length],
		hair: HAIRS[(h >> 6) % HAIRS.length],
		bob: style === "bob",
		long: style === "long",
		slick: style === "slick",
		glasses: (h >> 9) % 3 === 0,
		ear: style === "bob" || style === "long" ? (h >> 11) % 2 === 0 : false,
	};
}

let portraitId = 0;

/** A sepia portrait (viewBox 0 0 100 110), from the template's drawing. */
export function portrait(L: Look): string {
	const id = `cr-pf${++portraitId}`;
	const skin = L.skin ?? "#c2a682",
		hair = L.hair ?? "#2a231d";
	const short = !L.bob && !L.long && !L.slick && !L.bald && !L.hat;
	return `<svg viewBox="0 0 100 110" class="portrait" aria-hidden="true"><defs>
   <radialGradient id="${id}" cx="50%" cy="35%" r="70%"><stop offset="0" stop-color="#8f7a5c"/><stop offset="1" stop-color="#3b3024"/></radialGradient></defs>
   <rect width="100" height="110" fill="url(#${id})"/>
   ${L.long ? `<path d="M24 92 C20 60 26 30 50 28 C74 30 80 60 76 92Z" fill="${hair}"/>` : ""}
   <path d="M10 110 C12 88 28 80 50 80 C72 80 88 88 90 110Z" fill="#2b241d"/>
   ${L.tie ? '<path d="M44 82 L50 110 L56 82 L50 80Z" fill="#6b2a24"/><path d="M40 80 L50 92 L60 80Z" fill="#d8ccb2"/>' : ""}
   ${L.bow ? '<path d="M40 82 L50 86 L60 82 L60 90 L50 86 L40 90Z" fill="#6b2a24"/>' : ""}
   ${L.beard || L.bob || L.long ? '<path d="M42 80 L50 90 L58 80Z" fill="#cbbd9f" opacity=".5"/>' : ""}
   <rect x="43" y="64" width="14" height="18" fill="${skin}" opacity=".9"/>
   <ellipse cx="50" cy="50" rx="${L.bald ? 19 : 17}" ry="21" fill="${skin}"/>
   ${L.bob ? `<path d="M30 56 C26 30 40 22 50 22 C62 22 76 30 70 58 L66 58 C66 40 60 34 50 34 C40 34 34 40 34 58Z" fill="${hair}"/>` : ""}
   ${L.long ? `<path d="M33 46 C34 30 44 26 52 26 C62 26 68 34 67 46 C60 38 44 36 33 46Z" fill="${hair}"/>` : ""}
   ${L.slick ? `<path d="M33 44 C33 28 46 24 54 25 C64 26 69 34 67 44 C60 34 42 34 33 44Z" fill="${hair}"/>` : ""}
   ${short ? `<path d="M33 46 C32 32 42 27 50 27 C60 27 68 32 67 46 C64 38 58 35 50 35 C42 35 36 38 33 46Z" fill="${hair}"/>` : ""}
   ${L.hat ? `<path d="M22 36 C30 33 70 33 78 36 C74 40 26 40 22 36Z" fill="#17130f"/><path d="M33 36 C33 20 42 14 50 14 C58 14 67 20 67 36Z" fill="#1d1813"/><rect x="33" y="30" width="34" height="4" fill="#3a2f24"/>` : ""}
   ${L.bald ? '<path d="M31 50 C30 40 33 36 36 36 L36 50Z M69 50 C70 40 67 36 64 36 L64 50Z" fill="#8a8070"/>' : ""}
   ${
		L.shadow
			? ""
			: `<ellipse cx="43" cy="50" rx="2.2" ry="1.6" fill="#2a221b"/><ellipse cx="57" cy="50" rx="2.2" ry="1.6" fill="#2a221b"/>
   <path d="M40 45 L46 44 M54 44 L60 45" stroke="#3a2f25" stroke-width="1.2"/>
   <path d="M50 52 L48 59 L51 59" stroke="#7a654d" stroke-width="1" fill="none"/>
   <path d="M45 64 C48 65.5 52 65.5 55 64" stroke="#5a4636" stroke-width="1.2" fill="none"/>`
	}
   ${L.glasses ? '<circle cx="43" cy="50" r="5" fill="none" stroke="#1d1813" stroke-width="1.3"/><circle cx="57" cy="50" r="5" fill="none" stroke="#1d1813" stroke-width="1.3"/><path d="M48 50 L52 50" stroke="#1d1813" stroke-width="1.3"/>' : ""}
   ${L.beard ? `<path d="M34 54 C36 70 44 74 50 74 C56 74 64 70 66 54 C62 62 56 66 50 66 C44 66 38 62 34 54Z" fill="${hair}" opacity=".9"/>` : ""}
   ${L.mous ? '<path d="M42 60 C46 57 54 57 58 60 C54 61 46 61 42 60Z" fill="#7a7062"/>' : ""}
   ${L.ear ? '<circle cx="33" cy="58" r="1.6" fill="#d9c08a"/><circle cx="67" cy="58" r="1.6" fill="#d9c08a"/>' : ""}
   <rect width="100" height="110" fill="#5a4630" opacity=".12"/>
  </svg>`;
}

/** The unnamed figure the dossier shows before anyone is on file. */
export const UNKNOWN: Look = { skin: "#6a5d4d", hair: "#2a231d", hat: true, shadow: true };
