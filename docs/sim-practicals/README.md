# Practicals for DWSIM, FreeCAD and OpenFOAM

## The gap

The grader can mark six kinds of practical, but three of them had no questions in the seed. Counted from
`data/knowledge_base/questions/*.jsonl` on 6 Dec 2026:

| Grader (`software`) | Practicals before | Added |
| --- | --- | --- |
| `code` | 512 | |
| `notebook` | 203 | |
| `sql` | 18 | |
| `dwsim` | **0** | 6 |
| `freecad` | **0** | 6 |
| `openfoam` | **0** | 6 |

The only examples of these three were the templates in `apps/executor/templates/{dwsim,freecad,openfoam}/`, which
students never see. This adds **6 questions per grader, 18 in all**, two per level (1–3). They are built and
checked by `questions-generator/part-d/` (its README says how to run it).

## What each grader can mark

A question can only ask for what its facts module measures (`apps/grader/core/src/grader_core/facts/`). Every
question reuses an existing module; none needed a new one.

| Grader | Facts modules | What can change from question to question |
| --- | --- | --- |
| DWSIM | `dwsim.mixer`, `dwsim.heater`, `dwsim.flash` | Mixer: everything (the targets sit in the rubric). Heater and flash: the target temperature, feed conditions and key component come from the challenge's `grading:` block (`outlet_temperature_c`, `feed_temperature_c`, `feed_pressure_kpa`, `key_component`); the template's values are the defaults. |
| FreeCAD | `freecad.shaft`, `freecad.bracket`, `freecad.flange` | Every dimension, through the rubric's `expected` values. The bracket must stay L-shaped with length > height > width and two holes; the flange takes any hole count. |
| OpenFOAM | `openfoam.channel`, `openfoam.cavity` | Everything in the `grading:` block. The cavity is compared with Ghia et al. at **Re = 100 only**, so cavity questions vary L, U and ν but keep Re = 100. |

## The 18 questions

Every number below comes from running the reference in the engine. "Wrong answer" is the trap each task is
checked against: it must lose the criteria named and score below 100.

### DWSIM: `chemical_simulation.steady_state_flowsheet_simulation`

Ids `dwsim-chemical-steady-state-flowsheet-simulation-l{1,2,3}-0{1,2}`.

| # | Level | Title | Given | Check | Wrong answer |
| --- | --- | --- | --- | --- | --- |
| D1 | 1 | Mixing Hot and Cold Water | 1000 kg/h at 25 °C + 500 kg/h at 80 °C, 1 atm; Steam Tables | 1500 kg/h; 43.35 ± 0.3 °C | hot feed at 70 °C |
| D2 | 1 | Blending Methanol and Water | 50 kmol/h methanol at 30 °C + 50 kmol/h water at 60 °C, 1 atm; NRTL | 2502.9 ± 2 kg/h; 44.24 ± 0.5 °C | Raoult's law |
| D3 | 2 | Heating a Water Stream | 2000 kg/h water, 20 → 90 °C, 1 atm | outlet 90 °C; duty 162.77 ± 1.5 kW | outlet 80 °C |
| D4 | 2 | Preheating a Benzene–Toluene Feed | 100 kmol/h, 50/50 mol%, 30 → 85 °C; Peng-Robinson | duty 219.94 ± 2 kW; feed matched | 30/70 feed |
| D5 | 3 | Flashing a Benzene–Toluene Feed | 100 kmol/h, 50/50, 95 °C, 1 atm; PR, SRK or Raoult | vapour fraction (≈ 0.450) and benzene in each phase against the grader's re-flash; balances within 0.1 % | feed at 85 °C |
| D6 | 3 | Flashing a Methanol–Water Feed | 100 kmol/h, 30/70 methanol/water, 85 °C, 1 atm; NRTL | as D5 (≈ 0.454), key methanol | Raoult's law |

Methanol–water accepts **NRTL only**: DWSIM's UNIQUAC, with its default parameters, predicts no vapour at all for
D6's feed, so the plan's "NRTL or UNIQUAC" became NRTL. D5's Raoult alternate scores 100.

### FreeCAD: `chemical_design.equipment_cad` (new topic)

Ids `freecad-chemical-equipment-cad-l{1,2,3}-0{1,2}`. Each has a `drawing.svg`; the statement gives the volume as
a self-check, and the rubric checks it within about 0.1 %. Levels 2 and 3 also check the sketches are fully
constrained.

| # | Level | Title | Given | Volume (mm³) | Wrong answer |
| --- | --- | --- | --- | --- | --- |
| F1 | 1 | Stepped shaft | Ø30 × 60 + Ø20 × 40 | 54 977.9 | plain Ø30 × 100 rod |
| F2 | 1 | Pump shaft | Ø50 × 80 + Ø35 × 120 | 272 533.2 | step at 120 instead of 80 |
| F3 | 2 | Pipe-support bracket | 120 × 80 × 50, plates 10, 2 × Ø8 at 40 and 100 | 93 994.7 | holes shifted |
| F4 | 2 | Sensor mounting bracket | 80 × 50 × 30, plates 6, 2 × Ø6 at 30 and 70 | 21 980.7 | base 8 thick |
| F5 | 3 | Six-bolt pipe flange | OD 150, bore 60, t 15, 6 × Ø12 on PCD 115 | 212 481.6 | 4 holes |
| F6 | 3 | Eight-bolt nozzle flange | OD 200, bore 90, t 20, 8 × Ø16 on PCD 160 | 468 914.1 | PCD 150 |

The flanges accept a rotated bolt pattern (it scores 100).

**The topic.** No roadmap had a CAD topic, so `chemical_design.equipment_cad` ("Equipment modelling in CAD
(FreeCAD)", level 2) was added to the chemical domain's design track as a SHOULD. The skill graph it is built from
lives outside this repo, so the topic comes from `apps/api/scripts/domain_extras/chemical/` (skills, prerequisites,
resources), which `skill_graph_to_seed.py` appends to the graph's rows. Its four modules are the FreeCAD Wiki
tutorials (CHE-107-01..07 in `data/sources.csv`, CC BY 3.0, link only).

### OpenFOAM: `chemical_cfd.cfd_setup_openfoam` (level 1), `chemical_cfd.cfd_flow_cases` (2–3)

| # | Level | Title | Given | Reference result | Wrong answer |
| --- | --- | --- | --- | --- | --- |
| O1 | 1 | Fix the Lid-Driven Cavity | starter zip: lid `noSlip`, ν = 0.01 (Re = 10) | Ghia RMS u 0.0013, v 0.0035 (≤ 0.02) | the starter as given; lid fixed but ν left |
| O2 | 1 | Laminar Flow Between Plates | h 0.1, 1 m, ν 1e-5, U 0.01 (Re 100) | profile 0.29 %, dp/dx 0.12 % (≤ 2 %) | slip walls |
| O3 | 2 | A 1 m Cavity at Re = 100 | L 1, U 1, ν 0.01; student picks Δt and end time | Co 0.74; RMS as O1 | Δt 0.05 s (Co 1.85) |
| O4 | 2 | Water in a Narrow Channel | h 0.02, ν 1e-6, U 0.005 (Re 100) | profile 0.25 %, dp/dx 0.50 % | ν of air |
| O5 | 3 | Slow Lid, Same Reynolds Number | L 0.1, U 0.01, ν 1e-5; steady after ~100 s | RMS as O1 | stopped at 10 s (RMS 0.07) |
| O6 | 3 | Viscous Oil Between Plates | h 0.1, 2 m, ν 1e-4, U 0.05 (Re 50), ≥ 30 cells across | profile 0.11 %, dp/dx 0.22 % | 20 cells across |

O3 also accepts a 60 × 60 mesh. The plan's "written line" for O6 was dropped: practicals here are graded on the
case alone.

## What changed in the code

- `facts/dwsim.py`: the heater and flash facts read their targets from `grading:`; the flash adds
  `flash.*.x_key` and `component_balance.key_error_pct` next to the ethanol ones. The templates grade as before.
- `scripts/append_practicals.py`: takes `dwsim`, `freecad` and `openfoam`; binary files (the `.dwxmz`, `.FCStd`
  and case zips) are packed as base64.
- `scripts/skill_graph_to_seed.py`: appends `scripts/domain_extras/<domain>/` rows to the skill graph's.

## Not done

- **Blind check** (plan step 6): no separate agent has solved the tasks from their statements yet. The references,
  alternates and traps are the only answers graded so far.
- Checking in the app that the three topics show a Practise button after the grader restart.
