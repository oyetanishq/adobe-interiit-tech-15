# DWSIM, FreeCAD and OpenFOAM practicals

Builds the hands-on tasks for the three simulation graders, six each, two per level
(docs/sim-practicals/README.md): DWSIM flowsheets for `chemical_simulation.steady_state_flowsheet_simulation`,
FreeCAD parts for `chemical_design.equipment_cad`, OpenFOAM cases for `chemical_cfd.cfd_setup_openfoam` (level 1)
and `chemical_cfd.cfd_flow_cases` (levels 2 and 3).

Every task is checked in the real engines before it goes into the seed. The reference is built inside the
executor image (the same DWSIM, FreeCAD and OpenFOAM versions the grader runs), run through the executor, and
graded by the grader's own loader, facts and checks: it must score 100. Each task also has at least one wrong
answer (a trap) that must lose the criteria its spec names, and some have alternates (other right answers, such
as Raoult's law for the benzene–toluene flash, or a rotated bolt pattern) that must also score 100.

## Inputs and outputs

```
part-d/
├── tasks/<id>/                 input, in git, written by hand: what the student sees and how it is graded
│   ├── question.yaml           the bank record: title, topic, module, objective
│   ├── challenge.yaml          for the grader: given values, constraints, facts module, grading block, rubric
│   ├── statement.md
│   ├── editorial.md            the worked answer, with the numbers from the reference run
│   └── drawing.svg             FreeCAD tasks only
├── specs/<id>.json             input, in git: "reference", "alternates", "traps" (each with "loses") and,
│                               for a task that hands out a broken case, "starter"; the builders' parameters
├── lib/                        input, in git: the builders
│   ├── dwsim_build.py          DWSIM Fluent API: a mixer, heater or flash flowsheet from a spec
│   ├── freecad_build.py        FreeCAD PartDesign: a shaft, L-bracket or flange, every sketch fully constrained
│   └── openfoam_case.py        writes a cavity or channel case and zips it
├── sims.py                     the command line: build, extract, grade, all
├── out/<id>/                   output, gitignored: tasks/<id>/ plus reference/solution.{dwxmz,FCStd,zip},
│                               reference/spec.json and starter/ (the folders that go into the seed)
└── work/<id>/                  output, gitignored: built alternates and traps, each engine's model.json,
                                built.json (the numbers each build printed: duties, volumes, vapour fractions)
```

## Run

Needs the executor images (`make grader` builds them). Grading imports `grader_core`, so it runs with the
grader's environment. From this folder:

```sh
uv run --project ../../apps/grader python sims.py all [ID ...]       # build, run in the engines, grade
uv run --project ../../apps/grader python sims.py build [ID ...]     # out/<id>/ and work/<id>/ only
uv run --project ../../apps/grader python sims.py extract [ID ...]   # every built file through its executor image
uv run --project ../../apps/grader python sims.py grade [ID ...]     # grade what extract wrote
```

`SIMS_JOBS` sets how many engine runs go in parallel (default 4). OpenFOAM writes its results inside the
container, so if Docker's disk is nearly full use `SIMS_JOBS=1`.

Then append to the seed, from `apps/api`, and restart the grader (`make grader`):

```sh
uv run python scripts/append_practicals.py ../../questions-generator/part-d/out/*
```

## Changing a task

Edit `tasks/<id>/` or `specs/<id>.json`, then run `sims.py all <id>`. When a spec change moves a number the
rubric checks (a DWSIM duty or outlet temperature, a FreeCAD volume), `work/<id>/built.json` has the new value:
update `challenge.yaml`, the statement and the editorial to match. Then take the old record out and append the
new one: `append_practicals.py --remove <id>`, then append again.

## What the graders can check

A task can only ask for what its facts module measures (`apps/grader/core/src/grader_core/facts/`):

- DWSIM: `dwsim.mixer`, `dwsim.heater`, `dwsim.flash`. The heater and flash targets come from the challenge's
  `grading:` block (`feed_temperature_c`, `outlet_temperature_c`, `feed_pressure_kpa`, `key_component`).
- FreeCAD: `freecad.shaft` (two diameters, the length), `freecad.bracket` (an L with two holes in the base, length >
  height > width), `freecad.flange` (any number of holes). `solid.volume_mm3` catches a step or wall in the wrong
  place that the dimension checks miss.
- OpenFOAM: `openfoam.cavity` compares with Ghia et al. at Re = 100 only, so every cavity task keeps Re = 100;
  `openfoam.channel` compares with plane Poiseuille flow for any height, ν and mean velocity.

Write numbers in `grading:` blocks with a decimal point (`1.0e-05`, not `1e-05`): PyYAML reads `1e-05` as a string.
