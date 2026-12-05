## Problem

The **lid-driven cavity** is the standard first validation case in CFD: a square box of fluid whose top wall slides at constant speed, driving a recirculating vortex. Simulate it at $Re = 100$ in **OpenFOAM** and validate your result against the benchmark data of **Ghia, Ghia & Shin (1982)**.

## Setup

- Square cavity, $L = 0.1$ m, 2-D (one cell in $z$, front/back `empty`).
- Top wall (**movingWall**) moves at $U = 1$ m/s in $+x$; the other walls (**fixedWalls**) are no-slip.
- $\nu = 10^{-3}$ m²/s, so $Re = UL/\nu = 100$.
- Mesh: at least **40 × 40** uniform cells.

## Time step

For a stable, accurate transient solution keep the Courant number $Co = U\,\Delta t/\Delta x \le 1$. With 40 cells, $\Delta x = 0.0025$ m, so $\Delta t \le 0.0025$ s. Run to about $t = 1$ s; the flow is then steady.

## What to build

1. `system/blockMeshDict` with patches **movingWall**, **fixedWalls** and **frontAndBack**.
2. `constant/transportProperties` with `nu 0.001;`.
3. `0/U` (lid `fixedValue (1 0 0)`, walls `noSlip`) and `0/p` (`zeroGradient` on walls).
4. `system/controlDict` with `application icoFoam;`, a suitable `deltaT` and `endTime`, and make sure the final time is written. Add `fvSchemes` and `fvSolution` (PISO).
5. Run it locally, then zip the case folder and upload it.

## How it is graded

The grader re-runs your case with a pinned OpenFOAM (v2606) in an isolated container. It then samples **u along the vertical centreline** and **v along the horizontal centreline** at the 17 benchmark points of Ghia et al., and compares them as fractions of the lid speed.
