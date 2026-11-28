/**
 * Calm waters illustrations, ported verbatim from the FORK template's `calmVisuals` (template/index.html):
 * small hand-drawn SVG objects (compass, notebook, boat, ...) used on choice cards and notes, the
 * watercolour scenes, and the buddy "situations". Markup is static and trusted, so pages inject it as HTML.
 */
import { buddySrc, type Pose } from "@/lib/buddy";

const mark = 'fill="var(--cw-object-paper, #f8f1df)"';
const wash = 'fill="#c9d8cc"';
const gold = 'fill="#d9b991"';
const dark = 'fill="#426258" stroke="#426258"';
const page = `<path ${mark} d="M13 8h23l10 10v37H13z"/><path d="M36 8v11h10"/>`;
const lines = '<path d="M20 28h19m-19 7h19m-19 7h13" opacity=".72"/>';
const stand = '<path d="M10 54h44" opacity=".38"/>';
const leaves = `<path ${wash} d="M31 34C17 35 13 26 12 18c12 1 19 7 19 16Zm3-9c0-8 5-15 17-16 0 8-7 16-17 16Z"/>`;
const terminal = `<rect x="8" y="13" width="48" height="37" rx="5" ${wash}/><path d="M8 23h48m-39 8 5 4-5 4m13 1h11"/><path d="M14 18h1m4 0h1m4 0h1"/>`;
const calendar = `<rect x="9" y="14" width="46" height="39" rx="5" ${mark}/><path ${wash} d="M9 20a6 6 0 0 1 6-6h34a6 6 0 0 1 6 6v7H9Z"/><path d="M20 10v9m24-9v9M17 34h6m5 0h6m5 0h6m-28 7h6m5 0h6m5 0h6"/>`;
const notebook = `<path ${wash} d="M13 10h36a4 4 0 0 1 4 4v39H15a5 5 0 0 1-5-5V14a4 4 0 0 1 3-4Z"/><path ${mark} d="M15 48h38v6H15a3 3 0 1 1 0-6Z"/><path d="M21 11v36m6-23h17m-17 6h12M9 19h7M9 29h7M9 39h7"/>`;
const book = `<path ${mark} d="M32 18c-7-5-16-7-25-4v33c9-3 18-2 25 3 7-5 16-6 25-3V14c-9-3-18-1-25 4Z"/><path d="M32 18v32M14 23c4-1 8 0 12 2m-12 4c4-1 8 0 12 2m12-6c4-2 8-3 12-2m-12 8c4-2 8-3 12-2"/>`;
const chart = `<path d="M12 9v42h42"/><path ${wash} d="M18 35h8v16h-8zM31 27h8v24h-8z"/><path ${gold} d="M44 18h8v33h-8z"/><path d="m17 26 13-9 8 2 13-10"/>`;
const chat = `<path ${wash} d="M12 12h40a5 5 0 0 1 5 5v22a5 5 0 0 1-5 5H32L19 53v-9h-7a5 5 0 0 1-5-5V17a5 5 0 0 1 5-5Z"/><path d="M20 26h24m-24 7h18"/>`;
const nodes = `<path d="M16 29 39 15l8 26-31-12 14 23 17-11"/><circle ${gold} cx="16" cy="29" r="5"/><circle ${wash} cx="39" cy="15" r="5"/><circle ${mark} cx="47" cy="41" r="5"/><circle ${wash} cx="30" cy="52" r="4"/>`;
const objects: Record<string, string> = {
  compass: `<circle ${mark} cx="32" cy="34" r="21"/><circle ${wash} cx="32" cy="34" r="16"/><path d="M32 13V7m-5 0h10M32 20v4m0 20v4m-14-14h4m20 0h4"/><g class="cw-object-part"><path ${gold} d="m39 26-3 12-12 5 4-12Z"/><path ${dark} d="m39 26-3 12-8-7Z"/></g>`,
  map: `<path ${mark} d="m8 18 15-6 17 6 15-6v34l-15 7-17-6-15 6Z"/><path d="M23 12v35m17-29v35m-25-14c7-12 12-9 20-5s10-7 15-11" stroke-dasharray="3 3"/><circle ${gold} cx="48" cy="25" r="3"/>`,
  signpost: `<path ${gold} d="M29 9h6v46h-6z"/><path ${wash} d="M16 15h28l8 7-8 7H16z"/><path ${mark} d="M46 33H19l-8 7 8 7h27z"/><path d="M21 22h16m-9 18h13"/>${stand}`,
  lighthouse: `<path ${wash} d="M9 53c9-5 14 1 22 0s13-4 23 0"/><path ${mark} d="m23 49 4-27h11l4 27Z"/><path ${gold} d="M26 12h13v10H26z"/><path d="m22 13 10-7 11 7m-12 0v9m-5 11h13m-12 7h11M12 17l9 1m22 0 8-2"/>`,
  notebook, book, paper: page + lines,
  video: `<rect x="6" y="13" width="52" height="37" rx="5" ${wash}/><path ${mark} d="M26 23v17l14-8.5z" class="cw-object-part"/><path d="M14 45h36" opacity=".55"/>`,
  phone: `<rect x="18" y="6" width="29" height="51" rx="5" ${wash}/><rect x="22" y="13" width="21" height="34" rx="2" ${mark}/><path ${gold} d="m29 23 9 6-9 6z"/><path d="M30 52h5"/>`,
  web: `<rect x="7" y="11" width="50" height="42" rx="5" ${mark}/><path ${wash} d="M7 16a5 5 0 0 1 5-5h40a5 5 0 0 1 5 5v8H7z"/><path d="M13 18h1m4 0h1m4 0h1m-10 13h14m-14 7h28m-28 7h21"/><path ${gold} d="M43 29h8v9h-8z"/>`,
  terminal, code: terminal,
  branch: `<path d="M20 48V16c0 29 26 17 26 0"/><circle ${wash} cx="20" cy="15" r="5"/><circle ${mark} cx="20" cy="49" r="5"/><circle ${gold} cx="46" cy="15" r="5"/>`,
  server: `<rect x="10" y="10" width="44" height="14" rx="4" ${wash}/><rect x="10" y="25" width="44" height="14" rx="4" ${mark}/><rect x="10" y="40" width="44" height="14" rx="4" ${wash}/><path d="M17 17h2m-2 15h2m-2 15h2m19-30h9m-9 15h9m-9 15h9"/>`,
  document: page + '<path d="m24 29-5 6 5 6m11-12 5 6-5 6m-4-12-4 12"/>',
  nodes, calendar,
  timetable: calendar + `<path ${gold} d="M27 31h8v13h-8z"/>`,
  identity: `<path d="M23 4l9 12 9-12m-9 12v5"/><rect x="11" y="20" width="42" height="33" rx="4" ${mark}/><circle ${wash} cx="23" cy="33" r="5"/><path ${wash} d="M16 46c1-8 13-8 14 0Z"/><path d="M34 31h12m-12 6h12m-12 6h9"/>`,
  cap: `<path ${wash} d="m6 25 26-12 26 12-26 12Z"/><path ${mark} d="M17 31v12c8 8 22 8 30 0V31l-15 7Z"/><path d="M54 27v18m-2 3h4"/>`,
  clipboard: `<rect x="13" y="12" width="38" height="43" rx="4" ${mark}/><path ${wash} d="M23 10h7a3 3 0 0 1 6 0h6v8H23z"/><path d="m21 30 3 3 5-6m-8 16 3 3 5-6m6-8h9m-9 13h9"/>`,
  flask: `<path ${mark} d="M24 9h16m-12 0v17L15 48a5 5 0 0 0 4 8h26a5 5 0 0 0 4-8L36 26V9"/><path ${wash} d="m23 36-8 13a5 5 0 0 0 4 7h26a5 5 0 0 0 4-7l-7-13c-7 4-12-4-19 0Z"/><circle class="cw-object-part" ${gold} cx="34" cy="45" r="3"/>`,
  microscope: `<path ${gold} d="m24 9 8-4 10 17-8 4Z"/><path ${mark} d="m32 23 8-4 4 8-8 4Z"/><path d="M40 29c15 14 6 23-10 23m-9-11h16m-10 0v10m-11 4h38"/>`,
  telescope: `<path ${wash} d="m9 23 33-13 8 11-35 15Z"/><path ${gold} d="m40 11 7-4 9 15-7 4z"/><path d="M32 29v8L19 55m13-18 13 18m-13-18v20"/>`,
  papers: `<path ${wash} d="m16 9 35 4-4 40-35-4z"/>` + page + lines,
  briefcase: `<path d="M23 20v-6h18v6"/><rect x="8" y="20" width="48" height="30" rx="5" ${gold}/><path d="M8 33h48"/><path ${mark} d="M28 29h8v8h-8z"/>`,
  board: `<path d="M32 42v15m0-10-15 10m15-10 15 10"/><rect x="8" y="10" width="48" height="34" rx="3" ${mark}/><path d="M18 35h27m-24-3 5-8 6 4 10-9"/>`,
  chart, boat: `<path ${mark} d="m8 36 17 3 8-20 8 20 15-3-12 14H20Z"/><path ${wash} d="m8 36 24 6 24-6-12 14H20Z"/><path d="m25 39 8-20 8 20m-28 15c8 3 13-3 21 0s13 0 17-1"/>`,
  stones: `<ellipse ${wash} cx="21" cy="43" rx="12" ry="7"/><ellipse ${gold} cx="40" cy="33" rx="10" ry="6"/><ellipse ${mark} cx="34" cy="20" rx="7" ry="5"/>`,
  bridge: `<path ${wash} d="M6 48c14-32 38-32 52 0h-9c-10-21-24-21-34 0Z"/><path d="M17 38v-9m9 3v-9m12 9v-9m9 15v-9M6 52h10m33 0h9"/>`,
  sprout: leaves + `<path d="M32 24v24m-13 4c6-5 20-5 26 0"/>`,
  lantern: `<path d="M26 14V8c0-5 12-5 12 0v6"/><path ${gold} d="M19 21h26l-4 31H23z"/><path ${mark} d="M27 24h10v25H27z"/><path d="M17 19h30m-29 35h28m-14-12v-5"/>`,
  clock: `<circle ${mark} cx="32" cy="32" r="21"/><path d="M32 16v2m0 28v2m-16-16h2m28 0h2m-16-8v9l8 4"/>`,
  lamp: `<path d="m35 23-7 17 10 13m-20 0h28"/><path ${gold} d="M24 10c-8 0-14 9-16 17l28 6c3-9-3-23-12-23Z"/><path d="m13 36-4 5m17-2-1 6"/>`,
  cup: `<path ${wash} d="M12 21h34v18a10 10 0 0 1-10 10H22a10 10 0 0 1-10-10Z"/><path d="M46 26h5c10 0 7 12-5 13M23 15c-4-5 4-6 1-12m10 13c-4-5 4-6 1-12m-24 50h41"/>`,
  window: `<rect x="11" y="8" width="42" height="46" rx="3" ${mark}/><circle ${gold} cx="38" cy="21" r="5"/><path ${wash} d="m12 38 12-11 10 10 7-6 11 9v13H12Z"/><path d="M32 9v44M12 31h40"/>`,
  shared: notebook + `<path ${gold} d="m39 42 12-20 4 3-13 20-5 3Z"/>`,
  desks: `<path ${wash} d="m7 20 20-7 24 7-20 7Z"/><path ${mark} d="m15 39 20-8 23 8-20 7Z"/><path d="M8 22v19m43-19v12m-35 7v15m41-15v15m-19-9v10"/>`,
  chat, puzzle: `<path ${wash} d="M12 18h13c-6-9 8-12 9-3 0 1 0 2-1 3h13v11c9-5 12 8 3 9l-3-1v12H33c5-8-7-13-10-4l1 4H12V36c8 5 12-8 3-9l-3 1Z"/>`,
  magnifier: `<circle ${wash} cx="27" cy="27" r="15"/><circle ${mark} cx="27" cy="27" r="10"/><path ${gold} d="m38 39 4-4 13 13-4 5z"/><path d="m20 27 4 4 7-9"/>`,
  bug: `<circle ${wash} cx="24" cy="25" r="15"/><path ${gold} d="m35 36 4-4 16 16-4 5z"/><ellipse ${mark} cx="24" cy="27" rx="5" ry="7"/><path d="M24 20v14m-5-12-4-2m4 6h-5m5 4-4 3m14-11 4-2m-4 6h5m-5 4 4 3"/>`,
  blocks: `<path ${wash} d="m8 36 14-8 15 8-15 8Z"/><path ${mark} d="m8 36 14 8 15-8v13l-15 8-14-8Z"/><path ${gold} d="m30 19 12-7 14 7v14l-14 7-12-7Z"/><path d="m30 19 12 8 14-8m-14 8v13M22 44v13"/>`,
  review: page + '<path d="m20 32 4 4 8-9m-12 17h17"/>',
  hourglass: `<path d="M17 10h30m-30 44h30m-26-44v6c0 12 22 16 22 28v10m0-44v6c0 12-22 16-22 28v10"/><path ${gold} d="M24 19h16l-8 10Zm0 30 8-9 8 9Z"/>`,
  folder: `<path ${mark} d="M7 18h20l5 6h25v26H7Z"/><path ${gold} d="M7 27h50l-5 23H7Z"/>`,
  table: `<rect x="8" y="13" width="48" height="40" rx="4" ${mark}/><path ${wash} d="M8 17a4 4 0 0 1 4-4h40a4 4 0 0 1 4 4v9H8Z"/><path d="M24 26v27m16-27v27M8 35h48M8 44h48"/>`,
  pencil: `<path ${gold} d="m14 43 27-30 10 9-27 30-13 3Z"/><path d="m14 43 10 9m12-34 10 9m-5-14 4-4 10 9-4 4M11 55l7-2-5-4Z"/>`,
  sigma: page + '<path d="M37 24H24l8 10-8 10h13"/>',
  shield: `<path ${wash} d="M32 8c7 5 13 6 20 8v13c0 13-8 22-20 27C20 51 12 42 12 29V16c7-2 13-3 20-8Z"/><path d="m23 31 6 6 12-13"/>`,
  shelf: `<path ${mark} d="M9 14h46v37H9z"/><path d="M9 42h46m-41 9v5m36-5v5"/><path ${wash} d="M26 19h13v20l-7-5-6 5Z"/>`,
  emptyDesk: `<path ${mark} d="m9 33 22-9 24 9-23 10z"/><path d="M9 34v17m46-17v17m-23-7v15M13 53h7m30 0h7"/><path ${gold} d="m27 32 9-4 8 4-9 4z"/>`,
  brokenBridge: `<path ${wash} d="M7 47c5-12 10-18 20-22l-2 9c-5 3-8 7-11 13Zm50 0c-5-12-10-18-20-22l2 9c5 3 8 7 11 13Z"/><path d="M8 53h14m20 0h13m-25-33 2-8m2 25 7-1"/>`,
};

const aliases: Record<string, string> = { flag:'signpost', sim:'nodes', ruler:'pencil', wrench:'blocks', check:'clipboard',
  experiment:'flask', play:'video', detection:'magnifier', timer:'hourglass', writing:'pencil' };

const SCENES = ["shore", "bench", "reflection", "paths", "study", "workshop", "calendar", "departure", "evening", "exams", "internships", "semester"];

/** An object as an SVG string, exactly as the template draws it. */
export function objectSvg(name: string, className = ""): string {
	const key = Object.hasOwn(objects, name) ? name : aliases[name] || "notebook";
	return `<svg aria-hidden="true" focusable="false" class="cw-object ${className}" viewBox="0 0 64 64" fill="none" stroke="#496258" stroke-width="1.65" stroke-linejoin="round" stroke-linecap="round">${objects[key]}</svg>`;
}

export function sceneSrc(name: string): string {
	return `/fork/calm-waters/${SCENES.includes(name) ? name : "shore"}.webp`;
}

const EXPRESSIONS: Record<string, Pose> = {
	welcoming: "welcoming", attentive: "calm-attentive", curious: "curious", thoughtful: "thinking", explaining: "explaining",
	reading: "reading", focused: "focused", planning: "calm-planning", encouraging: "calm-encouraging", pleased: "calm-pleased",
	exploring: "calm-exploring", reflective: "calm-reflective", resting: "calm-resting", determined: "calm-determined", waving: "calm-waving",
};
const SITUATIONS: Record<string, [string, string]> = {
	listening: ["attentive", "chat"], notebook: ["reading", "notebook"], compass: ["curious", "compass"],
	map: ["exploring", "map"], calendar: ["planning", "calendar"], boat: ["determined", "boat"],
	study: ["focused", "book"], project: ["explaining", "blocks"], lantern: ["reflective", "lantern"],
	waving: ["waving", ""], welcome: ["welcoming", ""], reflection: ["thoughtful", ""], guidance: ["explaining", "compass"],
};

/** The buddy in a scene situation: its pose and the object it holds (template `character`). */
export function situation(name: string): { pose: Pose; prop: string } {
	const [expression, prop] = SITUATIONS[name] || ["resting", ""];
	return { pose: EXPRESSIONS[expression], prop };
}

/** The buddy's pose on the confidence slider, by rating 1..5 (0 = not rated yet). */
export function sliderPose(value: number | null | undefined): Pose {
	return (["calm-attentive", "calm-exploring", "reading", "focused", "calm-determined", "calm-pleased"] as Pose[])[value || 0];
}

export { buddySrc };
