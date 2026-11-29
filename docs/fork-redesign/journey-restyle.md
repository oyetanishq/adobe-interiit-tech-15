> **Superseded (2026-11-29).** My Journey became the origami islands ([journey-islands.md](journey-islands.md)), and this restyle and its page `/recommended-plan-3` were deleted with the old map in Phase 3. Kept as a record.

# Plan: the old map in the FORK look (`/recommended-plan-3`)

> **Status (2026-11-28): built.** `/recommended-plan-3` shows the sample plan in the FORK look. `/recommended-plan` and `/roadmap/map` still have the old look.
>
> **Checked in a browser:**
> - all five levels, the details panel, the key, the crumbs and the zoom buttons;
> - a two-module plan, a plan with semester islands, a phone-width window, keyboard use and reduced motion;
> - the old look: screenshots of `/recommended-plan` before and after differ only in the pulsing "you are here" mark.
>
> **Not seen on screen:** a live stop's action buttons in the FORK look. They are styled, but no live route uses the look yet.
>
> **Where the build differs from the plan below:**
> - **Three more files were touched.**
>   - `plan-map.tsx` passes the look and the buddy's picture through to the drawing.
>   - `types.ts` has the `MapLook` type.
>   - `format.ts` has the letter widths used to fit the large names.
> - **`facts.ts` is new.** It works out what the key and the details panel say. The poster's `map-key.tsx` and `detail-panel.tsx` read from it too, so the two looks can't drift apart.
> - **The poster's header, island chips and zoom buttons** moved into named pieces inside `page.tsx`. What they draw is the same.
> - **The cards blur the map behind them.** The template's cards are slightly see-through over a picture; over a map full of lettering that showed as ghost text.
> - **"You are here" moves.** Zoomed out it sits beside the dot, clear of the buddy. On the first or last stop it sits above the start or finish flag.
> - **Done pins stayed pale with a tick.** The limit noted below was checked: they read clearly against the land.
> - **The "add to my plan" preview card** on a live practice stop is a shared component and keeps its old style.

This is the smaller of two ways to give the roadmap map the FORK look. It keeps the old map at `/recommended-plan` exactly as it works today and changes only how it looks: the template's sky, colours, pins, cards and font. The other way, new origami islands, is in [journey-islands.md](journey-islands.md).

- **Same map.** The same land, the same five zoom levels, the same clicks, the same details panel.
- **New look.** A blue paper land on the template's pale sky, the template's pins and stitched trail, and its header card, chips, controls and dialog style around the map.
- **It ships as a public sample page**, `/recommended-plan-3`, drawn from the existing `public/recommended-plan.json`. The old look stays at `/recommended-plan`, and the student's live map (`/roadmap/map`) is not touched.

## Decisions

| Question | Decision |
| --- | --- |
| Behaviour | **A pure restyle.** Five levels (Goal → Variant → Skills → Topics → Modules), a click goes one level in, and only a module opens the details panel. (Chosen 2026-11-28.) |
| Land colours | **One blue in three strengths:** Must is the strongest, Should the middle, Could the palest. Stronger colour reads as more important, and it matches the app. (Chosen 2026-11-28.) |
| Decorations | **Calmer.** The waves, boats and compass go, because the sea becomes a sky. The trees and the start and finish marks stay, recoloured. The land gets a paper edge so it floats, and the buddy stands by the current stop. (Chosen 2026-11-28.) |
| One codebase or a copy | **One.** The existing page gets a `look` setting, `poster` (today's) or `fork`. Both routes run the same map code, so a fix to one fixes both. |
| Data | **The existing `recommended-plan.json`.** Nothing about the data changes, so there's no second file to keep in step. |
| Page | Public, fills the window, outside the app layout. Logged-in students are not redirected, because their live map still has the old look. |

## What changes and what doesn't

```text
                unchanged                            changed when look = "fork"
 plan file ──► layout.ts ──► plan-map.tsx ──► map-layers.tsx + map.css ──► the page around the map
               (the land)    (zoom, levels,   (colours, pins, marks,       (header, level chips, key,
                              flights)         lettering)                   controls, details panel)
```

The land's shape, the zoom thresholds and the flights are not touched. The same plan still gives the same map.

Most of the drawing changes without touching its code. The map's colours and fonts are already named tokens (`--color-map-*`, `--font-map-*`), so the FORK look gives them new values inside one wrapper class. The rest is a small set of extra rules and a few branches in the drawing.

## The map

Colours are the template's final journey values (`journey-workspace.css`, then `fork-app-blue.css`, which wins). The three land blues are starting values, tuned in the browser.

| Part | Today | In the FORK look |
| --- | --- | --- |
| Sea | Flat pale green, coast lines, waves, boats, compass | The template's sky: a soft gradient from `#e2eafa` to `#b3c5e5`. No coast lines, waves, boats or compass |
| Land edge | A cream beach | A white rim, with two darker copies of the land a little lower. They read as the thickness of cut paper, like the template's islands |
| Land, zoomed out | One sage mass | One mid-blue mass |
| Skill areas | Three greens | Must `#8ea3d6`, Should `#b4c3e6`, Could `#d6dff2`, with the same slight variation between neighbouring topics |
| Streets | Cream lines | White lines |
| Route | Red: solid where walked, dashed ahead | The template's stitched trail: slate (`#505973`) where walked, white stitches ahead |
| Stops | Flat dots: teal done, orange here, outlined upcoming | The template's pins: white with a soft shadow. Done is pale blue with a tick, the current one is accent blue (`#465d96`), larger, with a ring, and an upcoming one keeps its number |
| You are here | Orange pulse and capitals | The ring and a "You are here" tag, a soft blue pulse, and the buddy beside the stop |
| Start and finish | Red arrows and capitals | The same marks in slate, in sentence case |
| Trees | Dark green | Faint blue-grey |
| Lettering | Londrina Solid capitals and Space Mono | The FORK font (the system font). Land and area names in sentence case at weight 650 with tight spacing; labels in ink `#293858` with a white halo |

Two details need code, not only colours:

- **The land's paper edge** is drawn as offset copies of the coastline, not as a blurred shadow. A blur would be redrawn on every zoom step and make the map stutter.
- **The lettering is refitted.** The system font is wider than Londrina, so the sizes of the land and area names are worked out again for it.

## Around the map

Each piece keeps its content and gets the template's shape. The styles are ported from the template's journey stylesheets into `apps/web/src/styles/journey.css`, which the island map would share.

| Piece | Today | In the FORK look |
| --- | --- | --- |
| Title | A poster heading, with figures in mono | The template's header card: page title, goal and variant, stops and hours done, finish date and deadline |
| Breadcrumb | A hard-bordered box | The same card, with the crumbs as the template's links |
| Level switch | Five hard-bordered pills | The template's chip group, with the same five levels |
| Key | A hard-bordered box | A FORK card with the same legend and list. The legend's swatches take the new colours |
| Zoom buttons | A stack of squares | The template's control pill: where you are, fit, zoom out, zoom in |
| Details panel | Hard border, offset shadow, Londrina title | The template's dialog style: white, rounded, soft shadow, round close button. The same rows, and Previous / Next |
| Loading and errors | Flat sea | The sky, in the FORK font |
| Live extras | Poster chips and buttons | FORK chips for the islands and pill buttons for a stop's actions, built now so the live map can switch later |

## Code

Everything stays in `apps/web/src/pages/recommended-plan/`.

| File | Change |
| --- | --- |
| `page.tsx`, `index.tsx` | A `look` prop, passed to the map and used to pick the pieces around it |
| `map.css` | One `.fork` block: new token values, and the rules for the sky, trail, pins and lettering |
| `map-layers.tsx`, `marks.tsx` | Branches for the look: no waves, boats, compass or coast lines; the paper edge; the pins; the buddy; sentence-case lettering |
| `chrome-fork.tsx` (new) | The FORK header card, level chips, key, controls and panel shell |
| `styles/journey.css` (new) | The template's rules for those pieces |
| `main.tsx` | The route `/recommended-plan-3` |

Not changed: `layout.ts`, `coast.ts`, `plan-map.tsx`, `types.ts`, the plan file.

## Build order

Each step ends with something to look at.

1. **Look switch and land.** The `look` prop, the route, the token values, the sky, the paper edge, areas, streets and lettering.
   - *Done when:* the zoomed-out map sits next to the template's journey at 1440×900 and reads as the same app.
2. **Route, stops and marks.** The stitched trail, pins at the three stop levels, you-are-here with the buddy, start and finish, trees.
   - *Done when:* all five levels look right on the full sample.
3. **Around the map.** Header card, level chips, key, controls, details panel, loading, and the live extras.
   - *Done when:* no poster border, shadow or font is left on the page.
4. **Checks.** A tiny plan (one skill, two modules), phone width, reduced motion, keyboard, and a before-and-after screenshot showing `/recommended-plan` hasn't changed.

## Known limits

- **It is still a flat map.** There are no origami pictures; that is the island plan.
- **Names may be smaller.** The wider font leaves less room for the large names across the land.
- **Done and upcoming pins are both light.** They differ by the tick and the pale-blue fill, as in the template. If that is too subtle on the pale land, done pins go darker; this is checked in step 2.

## How it compares with the island plan

| | This restyle | Islands ([journey-islands.md](journey-islands.md)) |
| --- | --- | --- |
| Look | A paper map in FORK colours | The template's origami islands |
| New code | Styles and five pieces around the map. No new geometry | A new page: island placement, hand-drawn trails, levels, camera, panel |
| Size | Roughly a quarter to a third of the island plan (an estimate) | The larger job |
| Main risk | Low: the map's behaviour isn't touched | Trails drawn by eye on small pictures, and soft pictures at full zoom |

They don't exclude each other. The redesign's README already has this restyle as Phase 3 ("Journey, for now") and the islands as Phase 6. The header card, chips, controls and panel style built here are the ones the island map needs.

## Later, not in this plan

- **The live map.** `/roadmap/map` switches with the one prop. The README also wants it to show roadmap work only, without the semester islands.
- **The old look.** `/recommended-plan` switches the same way, and the poster styles are deleted in Phase 7.
