A 0.1 m lid-driven cavity is filled with a fluid of $\nu = 10^{-5}$ m²/s, and the lid moves slowly, at $U = 0.01$ m/s. The Reynolds number is again $Re = UL/\nu = 100$, so the steady flow must match **Ghia, Ghia & Shin (1982)**. Simulate it in **OpenFOAM**.

## Setup

- Square cavity, $L = 0.1$ m, 2-D (one cell in $z$, front/back `empty`).
- **movingWall** at $U = 0.01$ m/s in $+x$; **fixedWalls** no-slip.
- $\nu = 10^{-5}$ m²/s. Mesh: at least **40 × 40** cells.

## The catch

The textbook cavity (lid at 1 m/s) is steady after about 1 s. This one is not. Work out:

1. The largest time step that keeps $Co = U\,\Delta t/\Delta x \le 1$.
2. The convective time unit $L/U$, and so how long the flow needs to become steady (the textbook case needs about 10 units).

A run that stops too early still finishes without errors, but its centreline profiles won't match the benchmark.

## What to build

Patches **movingWall**, **fixedWalls** and **frontAndBack**; `nu 1e-05;`; the lid `fixedValue (0.01 0 0)`; `application icoFoam;` with your time step and end time, and the final time written. Zip the case folder and upload it.

## How it is graded

The grader re-runs your case with a pinned OpenFOAM (v2606) in an isolated container. It checks the solver, the mesh, the boundary conditions, ν and that the run finished with a Courant number ≤ 1. It then samples **u along the vertical centreline** and **v along the horizontal centreline** at the 17 benchmark points of Ghia et al. (1982), as fractions of the lid speed: the RMS difference must be ≤ 0.02 for each.
