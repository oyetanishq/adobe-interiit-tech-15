# Plan: the island roadmap (`/recommended-plan-2`)

> **Live (2026-11-29):** My Journey (`/journey`, `pages/journey`) renders `<JourneyMap>` with the student's roadmap, buddy and module actions; see the README's Phase 3. The shared plan types are now `components/journey-map/plan.ts`.
>
> **Status (2026-11-29): built.** `/recommended-plan-2` shows the sample roadmap as islands, drawn by `<JourneyMap>` in `apps/web/src/components/journey-map/`. This is the plan's fifth version: a stop on an island is a topic, and its modules are listed in the details panel, not drawn on the map.
>
> **Checked:**
> - **16 tests** (`pnpm test` in `apps/web`):
>   - every picture holds any number of stops from 1 to 28, and trails go around buildings;
>   - stops stand evenly along a marked walk, and a picture falls back to the worked-out places when its walk is too short;
>   - the sample, a one-skill roadmap and a 100-skill one all get islands;
>   - a changed roadmap rebuilds only the islands that changed;
>   - names never overlap.
> - **In a browser**, at 1440×900 and at phone width: islands open and close with the zoom; clicks, the three kinds of details (skill, topic, module), Previous / Next, the outline, the keyboard and reduced motion.
> - **A changing roadmap.** With the page open, a stop was finished, a module added and an unpaired skill added. The view and the open panel stayed where they were; the pins, totals and next-stop card updated; the new skill got an island and a picture.
>
> **Marked walks (added 2026-11-29).** A person can draw the walk an island's stops follow, on a marking page at `/tools/island-walks`. No picture is marked yet, so the map looks as before. See "Walks marked by hand". Checked in a browser: marking, moving, adding and removing points, undo, the saved work after a reload, the downloaded file, and the map drawing one island from a marked walk.
>
> **Not seen on screen:** the `actions` slot (the sample page passes none), and a roadmap long enough to split a skill or repeat a picture. Tests cover the second. Reduced motion was checked on the earlier version, where stops were modules; its rules were not changed since.
>
> **Where the build differs from the plan below:**
> - **The grid's first cell is left empty**, so the header card has somewhere to sit when the whole map is in view.
> - **Tests are in `apps/web/tests/`** and run with Node's own test runner. No new dependency.
> - **The sample page is a folder**, `pages/journey-sample/`: a small lazy wrapper and the page.
> - **Three parts of the template's placement code are not ported**, because nothing uses them: stops pinned to a chosen place, the gaps it cuts where a trail crosses itself, and its rule for hiding stops that crowd. An island here only opens once all its stops fit.
> - **`names.ts` is new:** the rule for which stop names show.
> - **Zoomed out, the buddy stands on the current island**, not beside a stop.

The template's My Journey has the right look: origami islands joined by dashed sea routes. The old map at `/recommended-plan` has the right behaviour: one map that shows more as you zoom in, and a details panel at the top right. This plan puts the old behaviour on the new look.

- **Each island is a skill.** The sea route joins the islands in study order.
- **Zoom into an island and it opens:** its trail appears with one stop per topic.
- **Modules are not on the map.** A click on a topic opens the details panel at the top right, which lists the topic's modules; a click on a module there shows that module.
- **The component is the dynamic part.** `<JourneyMap plan={…} />` draws whatever roadmap it is handed: any goal, any skills, any size, with nothing drawn by hand. It is built so the student's own roadmap page can use it later.
- **The route is not dynamic.** `/recommended-plan-2` is a sample page that hands the component one static file. The old map (`/recommended-plan`) and the student's live map (`/roadmap/map`) are not touched.

## What changed

| | First version | Now |
| --- | --- | --- |
| Pictures | 16 | **30.** The template added 14 large islands, several made for our skills (SQL, version control, thermodynamics, heat transfer, reaction kinetics) |
| Trails | Drawn by hand, 5 to 9 points per picture | **Worked out.** Every picture comes with its ground outline, and the template's own code spreads the stops over it and routes the trail around buildings |
| Which roadmaps | The sample plan | **Any plan the component is given.** Rules cover a skill nobody paired, more skills than pictures, and a skill with more stops than an island holds |
| Where that lives | In the page | **In a reusable component.** The page only fetches a file and passes it in |
| Island size | Bigger for bigger skills | **All the same**, as in the template. A fuller island opens later instead |
| Cards and controls | To be ported | **Already built** for the restyle (`styles/journey.css`) |

The second version also let the route load other files (`?plan=`, dropping a file) and planned sample plans for the other goals. Both are dropped: the route shows one file.

## Decisions

| Question | Decision |
| --- | --- |
| Levels | **Two on the map: Islands → Topics.** An island opens into one stop per topic. Modules are a third level that lives in the details panel, not on the map (chosen 2026-11-29). Earlier versions drew a stop per module; that needed deep zoom on a full island and hid most names. The old Goal and Variant levels go too: the goal is in the header. |
| One map or two screens | **One map.** The template jumps between an "all islands" screen and a separate screen per island. We draw every island in one world and zoom continuously, as the old map does. |
| Clicks | An island **flies in until it opens, and shows the skill's details**. A topic's stop is centred and shows the topic's details, with its modules. A module in any list shows that module's details, with the view on its topic. |
| Upcoming work | **Open, not locked.** The template locks islands you haven't reached, but our roadmap has no locks. Upcoming islands and stops look lighter and open like any other. (Chosen 2026-11-28.) |
| What is dynamic | **The component, not the route.** The roadmap comes in as a prop. The component does no fetching and reads nothing from the address bar. (Chosen 2026-11-28.) |
| When a roadmap changes | **The map is worked out again.** A skill keeps its island and picture; stops after an added or removed module can shift along the trail. Nothing is stored. (Chosen 2026-11-28.) |
| Placement | **The template's code, ported as it is** (`journey-placement.js`): where islands sit, where stops go on an island, and how the trail walks between them. One change: rows get longer as a roadmap gets bigger. We do not write our own. |
| Pictures | **The template's 30 islands**, chosen automatically for any skill. The knowledge base is heading for about 300 skills, so the automatic choice is the normal case and the pairing table only holds hand-picked matches (33 today). The 14 new pictures are copied into the web app (approved 2026-11-28). |
| Look | **FORK only.** The header, controls, "next stop" card and dialog styles are the template's. Nothing from the map-poster theme. |
| Zoom engine | **d3-zoom, as in the old map**, moving the template's HTML world. Its flights (zoom out, travel, zoom in) are the "old way" being asked for. From the template's camera we port the keyboard control, the zoom % readout and its rule for which names show when they crowd. |
| Data | **The same shape as `recommended-plan.json`**, which is also what `/api/me/plan/map` returns. A skill may name its picture (`"art": "software-query-delta"`); nothing else is added. |

## The component

```tsx
<JourneyMap
  plan={plan}                // the roadmap: goal → skills → topics → modules
  title="Recommended plan"   // the header's title
  back="/"                   // where the header's back link goes
  buddy="penguin"            // who stands by the current stop
  actions={(stop) => …}      // buttons for a stop in the details panel
/>
```

- **It fills its parent.** A full window on the sample page, the space beside the sidebar on the student's page.
- **The roadmap is the only thing it needs.** The other props have defaults.
- **It follows the prop.** Hand it a new roadmap and the map is worked out again. Islands whose skill did not change are not rebuilt, and the view and the open panel stay where they were if that stop still exists.
- **It is ready for a student's roadmap without being wired to it.** Tests and practice stops (`kind` in the plan) get their own pin, and `actions` is where the student's page puts "Check & complete" and "Practise".
- **It draws the goal's roadmap only.** Semester islands in the live data are ignored, as the redesign README decided.

The two pages that use it:

| Page | When | What it does |
| --- | --- | --- |
| `/recommended-plan-2` | This plan | Fetches `public/recommended-plan-2.json` (a copy of today's sample), checks it with `parsePlan`, and passes it in |
| The student's roadmap | Later | Passes the roadmap from `/api/me/plan/map`, the student's buddy and the stop actions, and passes a fresh roadmap whenever the plan changes |

## From a plan to a map

```text
 plan prop: goal → skills → topics → modules, of any size
      │
      ├─ 1. put the skills in study order
      ├─ 2. split a skill that has more topics than one island holds
      ├─ 3. give each island a picture ............ 30 pictures, each with its ground outline
      ├─ 4. place the islands in rows ............. the template's atlasLayout, with longer rows
      ├─ 5. place a stop for each topic ........... the template's layoutIsland
      └─ 6. walk a trail between the stops ........ the template's groundTrail
      ▼
 the map: islands, sea routes, trails, stops, and the zoom at which each island opens
```

This is one plain function, `buildWorld(plan)`, with no React in it, so it can be tested on its own. Nothing is authored per plan. The only hand-made data is per picture (its ground outline and the buildings to walk around), and the template ships that for all 30. The same plan always gives the same map.

1. **Order.** Skills are sorted by their first module, as in the old map.
2. **Splitting.** An island holds 28 stops, and a stop is a topic. A skill with more topics continues on a second island ("part 2"), in even shares: 30 topics become 15 and 15. A topic is never cut, however many modules it has. Today's largest skill has 8 topics, so nothing splits.
3. **Pictures.** In this order:
   - the picture the plan names, if any;
   - the pairing table, for the skills someone has matched by hand;
   - otherwise an automatic choice, fixed by the skill's id so it never changes between visits. It looks first among the pictures of the goal's family (the template has four: product, software, research, engineering), so a chemical skill lands on an engineering island and not on the SQL one. Larger skills get the large pictures first. A picture repeats only after all 30 are used, and then as far along the route as possible.
   - If two skills in one roadmap are paired with the same picture, the one earlier on the route keeps it and the other is chosen automatically. This happens in real roadmaps: see "Checked against a real roadmap".
4. **Island positions.** Rows that run left to right, then right to left, so an island's neighbour is the next skill. The template always uses four to a row; here the row grows with the roadmap (five for 12 to 14 islands, nine for 40), so the whole map keeps the shape of a window instead of becoming a long strip. The first cell, top left, stays empty for the header card. Sea routes join the islands in order and darken once the island they leave is done.
5. **Stops.** The template finds up to 28 places spread across a picture's ground. A skill's topics take them in study order, along a short walk. Each stop carries its topic's number on the roadmap, its modules and how many are done.
6. **Trails.** Between two stops the trail goes straight if the ground allows, and otherwise around the building, cliff or water in the way.

A picture with a walk marked by hand skips the working-out in steps 5 and 6: its stops stand along the walk. See "Walks marked by hand".

Three more rules turn that into a map that opens up:

- **Each island opens at its own zoom,** worked out from where its stops really landed: once they are 51px apart on screen (the template's figure), and never while the whole map is in view. With topics as stops this is early: on the sample every island is open by about 130% zoom.
- **A closed island has no stops.** Its stops and trail are worked out and drawn only when it opens, and dropped when it closes. The page stays light however long the roadmap is: placing every stop of a 300-island roadmap at once took 0.85 seconds in a test, against a few thousandths for one island.
- **Names appear only where they fit.** A topic's name shows if it covers no other stop and no name already showing. The topic being studied comes first, then the topics after it in study order. The rest show on hover, and more appear as you zoom in.

## What each level shows

| Level | Where | What you see | A click |
| --- | --- | --- | --- |
| **Islands** | On the map | Picture, a label (skill name, "15 of 25 done", a tick or "You are here"), sea routes, the buddy on the current island | Flies in until the island opens, and shows the skill's details |
| **Topics** | On the map | The stitched trail with one stop per topic: a tick when every module in it is done, its number otherwise. The topic being studied is larger, with a ring and the buddy beside it. A name card gives "1 of 3 modules · 5 h 30 min" and the topic's name | Centres the stop and shows the topic's details |
| **Modules** | In the panel | A topic's modules as a list: number in study order, title, time, done or not | Shows the module's details |

Stops unfold from the island's middle when it opens. With reduced motion they only fade.

## The details panel

Top right, 340px wide, not modal: the map stays usable, and flights leave room for it. On a phone it is a sheet over the lower half. Esc or a click on open sky closes it.

| For a | It shows |
| --- | --- |
| **Skill** | Must / Should / Could, topics and modules done, hours, first and last day, the level needed, then every topic with its modules. Previous / Next island |
| **Topic** | Its skill, modules done, time, scheduled days, level, then its modules. Previous / Next topic |
| **Module** | Skill › topic (both lead back), time, scheduled days, level, "skill is a", topic progress, "also counts toward", the page's `actions`. Previous / Next module in study order |

## Around the map

These are part of the component. The card, chip, control and dialog styles are already built for the restyle. Here they hold:

- **Header card (top left).** Zoomed out: the title, goal, modules done, the finish date and deadline. Zoomed into an island: "← All islands", the skill's name and its progress.
- **Next-up card (bottom left).** The module being studied, with its time and topic, and "Go to it". "Whole roadmap" opens an outline of skills, topics and modules where every entry flies to its place.
- **Controls (bottom right).** Centre on where you are, fit everything, zoom out, the zoom %, zoom in. Keys: arrows, `+`, `-`, `0`, Home.
- **The buddy** stands by the topic being studied, or on its island while that is closed.

## Island pictures

All 30 hold 28 stops. Sixteen are large (1536px); the other 14 are the template's first islands (768px) and go soft when zoomed far in. The sample plan's pairing:

| Skill | Picture | Size |
| --- | --- | --- |
| Programming fundamentals | `software-foundations` (Code Foundations) | small |
| Data structures and algorithms | `algorithms` (Algorithms Island) | large |
| Discrete mathematics | `engineering-principles` (Principles Quarry) | small |
| Object-oriented design | `product-prototype-studio` (Prototype Studio) | large |
| Databases and SQL | `software-query-delta` (Query Delta) | large |
| Operating systems | `software-systems` (Systems Terraces) | small |
| Networks | `product-signals-bay` (Signals Bay) | large |
| Version control and tooling | `software-version-grove` (Version Grove) | large |
| Web and backend | `software-launch` (Build & Ship) | small |
| System design | `engineering-summit` (Design Summit) | small |
| Aptitude | `product-foundations` (lecture hall and books) | small |
| Interview communication | `discovery` (the interview pavilion) | large |

The same table pairs Backend SDE's five other skills and the chemical goal's 16, so a student on any of our three goals gets fitting islands. Four chemical skills have a picture made for them: thermodynamics (Equilibrium Crater), heat transfer (Thermal Springs), reaction engineering (Kinetics Basin) and separations (Extraction Highlands). The rest take the nearest fit. The table is one file, so a pairing is a one-line change.

Skills added later need no entry: they get a picture from their goal's family. A new goal needs one line saying which family it belongs to.

## Walks marked by hand

The worked-out places are safe but blind: they know where the ground is, not where the painted path, the steps or the bridge are. So a picture can carry a walk, drawn by a person.

- **What is marked is a line, not pin positions.** An island can have 1 to 28 topics. The stops are spread evenly along the line, from its first point to its last, whatever their number; one stop stands in the middle. The trail follows the line.
- **The marking page** is `http://localhost:5173/tools/island-walks`, served only while `pnpm dev` runs and left out of the built app. It lists the 30 pictures. Click to add a point, drag to move one, drag a small dot on the line to add one between two, right-click to remove. A slider previews any number of stops, drawn by the map's own code. Work is kept in the browser.
- **The file.** "Download walks.json" gives the file that replaces `src/components/journey-map/walks.json`. It holds one line per marked picture, as points in percentages of the picture.
- **Unmarked pictures keep the worked-out places**, so the map works from the first picture marked. The file starts empty.
- **A walk has a limit.** Two stops closer than 2.7% of the picture's width could not be told apart at the map's deepest zoom, and the island would never open. The page shows how many stops each walk holds. Past that number, the map uses the worked-out places for that island. The two test walks drawn across a whole island held 20 and 26 stops; a walk that passes close to itself holds fewer.

## How far it scales

The knowledge base is expected to grow to about 300 skills, with any number of topics and modules each. What matters to the map is the size of one roadmap, not of the knowledge base.

| What grows | What happens |
| --- | --- |
| Skills in the knowledge base | **No limit.** The map only sees the skills in the roadmap it is given |
| Topics in one skill | **Tested from 1 to 28 on all 30 pictures: every stop found a place.** Above 28 the skill continues on a second island |
| Modules in one topic | **Any number.** Modules are a list in the panel, so they take no room on the map |
| Skills in one roadmap | **Comfortable up to about 40.** Up to 30 no picture repeats. Around 100 it still works, but islands are small when zoomed out and each picture appears three or four times |
| Hundreds of skills in one roadmap | **Not as designed.** It needs a level above islands, with groups of islands by domain. See "Later" |

## Code

The component lives in `apps/web/src/components/journey-map/`, beside the other shared components, because two pages will use it. The old `pages/recommended-plan/` folder is left alone; its `types.ts`, `format.ts` and `facts.ts` are imported.

| File | What it holds | From |
| --- | --- | --- |
| `index.tsx` | `<JourneyMap>`: its props, state, and the pieces around the map | New |
| `world.ts` | `buildWorld(plan)`: runs the six steps; `detailOf(island)` works out an island's stops when it opens | New |
| `terrain.ts` | The 30 pictures: file, size, visible area, ground outline, buildings | The template's three `journey-art-*.js` files, copied value for value |
| `placement.ts` | Stop places, ground trails, the grid of islands | The template's `journey-placement.js` |
| `walks.ts`, `walks.json` | Stops along a marked walk, how many a walk holds, and the choice between a walk and the worked-out places; the marked walks themselves | New. The JSON is written by the marking page, not by hand |
| `islands.ts` | The pairing table, the automatic choice, and splitting an over-full skill | New |
| `camera.ts` | d3-zoom on the world, the flights, and which islands are open | New, with the template's camera rules |
| `names.ts` | Which stop names show at a given zoom | The template's rule |
| `scene.tsx`, `panel.tsx`, `outline.tsx`, `icons.tsx` | The drawing, the details panel, the "All stops" outline, the template's line icons | New |

Outside the component:

- `apps/web/tests/journey-map.test.ts`: the template's placement tests, plus ours for odd roadmaps. The odd roadmaps are made in the test, not saved as files. Run with `pnpm test`.
- `apps/web/tools/island-walks.html` and `tools/island-walks/`: the marking page. Vite serves it in development; the build has one entry, `index.html`, so it is not shipped.
- `pages/journey-sample/`: the sample page. It loads lazily, fetches the file and renders the component.
- `main.tsx`: the route `/recommended-plan-2`.
- `styles/journey.css`: gains the island, stop and trail rules.
- `public/recommended-plan-2.json`: a copy of today's sample.
- `public/fork/journey/`: the 14 new pictures, copied from `template/fork-react/assets/journey/` (3.6 MB).
- `pages/recommended-plan/types.ts`: a skill may carry `art`.

## Build order

Each step ends with something to check.

1. **`buildWorld`, with no screen.** `terrain`, `placement`, `islands`, `world` and their tests.
   - *Done when:* the tests pass for the sample, a one-skill plan, and an oversized one (100 skills nobody paired, from 1 to 60 modules each).
2. **Islands and camera.** The component with pictures, sea routes, pan and zoom, header and controls; the sample page and its route.
   - *Done when:* the sample's 12 islands look like the template's "all islands" screen side by side at 1440×900.
3. **Trails and stops.** A stop per topic, trails, each island's opening zoom, names that fit, the unfold motion, the buddy.
   - *Done when:* zooming into any island opens its topics, and zooming out closes them.
4. **Panel and outline.** Click flights, the three kinds of details, Previous / Next, the next-up card, the outline, the `actions` slot.
5. **A changing roadmap, and checks.** Hand the mounted component a different roadmap (a stop marked done, a module added, another goal) and check the map follows without losing its place. Then phone width, reduced motion, keyboard, and smooth zoom at the deepest level.

## Checked against a real roadmap

On 2026-11-28 a seeded student's live roadmap (Diya, version 8, read from `/api/me/plan/map`'s code without changing anything) was laid out with the template's real placement code and pictures, and drawn as static test views.

| Her roadmap | |
| --- | --- |
| Islands | 14: the goal's 12 skills, and 2 chemical skills from outside the goal |
| Topics and stops | 52 topics, 71 stops (69 modules and 2 tests) |
| Stops per island | From 2 to 14; typically 5 |
| Zoomed out | All 14 islands fit a 1440×900 window in 3 rows of 5, each about 230px wide, with its name and "0 of 7 done" readable |
| An island opened | Stops sit at least 51px apart at an island width of 300 to 525px. Nothing overlaps |

What it showed:

- **It is not crowded.** Pins never overlap, and a name is hidden whenever it would cover a pin or another name.
- **The price is that names wait.** When an island first opens you mostly see numbered pins. To show 12 of DSA's 14 names at once the island has to be about 1,700px wide; a six-stop island needs 800 to 1,400px. Until then names come from hovering, the details panel and the "All stops" outline.
- **Her topics and modules are nearly one to one.** Her 52 topics hold 71 modules, so a map with both a topic level and a module level would show nearly the same pins twice. The map therefore has one level of stops. The first build made them modules; on 2026-11-29 the owner chose topics, with the modules in the panel. For her roadmap that is 52 pins, not 71.
- **Two skills wanted the same picture** (System design and the out-of-goal Flowsheet design), which is why the rule above exists.
- **One island held only tests**, and several skills are visited in more than one go. Both drew correctly.

## Known limits

- **Small pictures go soft.** Fourteen pictures are 768px wide. The fix is to redraw them at the new size.
- **A very full island still needs deep zoom.** Measured on the template's code: an island with 12 stops needs up to about 930px on screen to show them all, and one with 20 to 28 stops up to about 1,900px, where pictures soften. With topics as stops this is rare: the sample's fullest island has 8.
- **Every picture loads at once**, as in the template: about 3 MB for the sample's 12 islands. Smaller copies for the zoomed-out view are a later step if it feels slow.
- **Study order isn't island by island.** Networks is visited twice (modules 66 and 77). Topics are numbered by when they are first studied, and Previous / Next in a module's panel follow the true order, so they can jump islands.
- **A marked walk belongs to its picture.** If a picture is redrawn, its walk must be marked again.
- **A changed roadmap can move stops**, as chosen above. A new topic shifts the stops after it; a new module inside a topic moves nothing.
- **More than 30 skills in one roadmap** means some pictures appear twice.

## Later, not in this plan

- **The student's roadmap page.** It replaces the map at `/roadmap/map` by rendering this component with the student's roadmap, buddy and stop actions, inside the app layout under the folded sidebar rail.
- **Stops that stay put across replans**, by remembering each module's place. The component would take the saved places as one more prop.
- **Opening a stop as a lesson** (Watch · Read · Practice), which is Phase 3 of the redesign.
- **Groups of islands**, if one roadmap ever holds hundreds of skills: a level above islands, one group per domain, that opens into its islands the way an island opens into its stops.
- **More pictures.** Thirty pictures shared by 300 skills is fine while a roadmap has up to 30 skills. More art, in the template's style, pushes that number up.
