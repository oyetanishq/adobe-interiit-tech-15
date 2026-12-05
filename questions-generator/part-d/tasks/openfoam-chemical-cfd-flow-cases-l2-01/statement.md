The lid-driven cavity results of **Ghia, Ghia & Shin (1982)** are given in dimensionless form, so they hold for any cavity with the same Reynolds number. Show it: simulate a cavity **ten times larger** than the textbook 0.1 m case, at the same $Re = 100$, in **OpenFOAM**.

## Setup

- Square cavity, $L = 1$ m, 2-D (one cell in $z$, front/back `empty`).
- The top wall (**movingWall**) moves at $U = 1$ m/s in $+x$; the other walls (**fixedWalls**) are no-slip.
- $\nu = 0.01$ m²/s, so $Re = UL/\nu = 100$.
- Mesh: at least **40 × 40** uniform cells.

## Choosing the time step and run time

You choose both:

- **Time step:** keep the Courant number $Co = U\,\Delta t/\Delta x \le 1$. Work out $\Delta x$ from your mesh.
- **End time:** the flow takes several convective time units $L/U$ to become steady. The 0.1 m case is steady after about 10 of them.

## What to build

Patches **movingWall**, **fixedWalls** and **frontAndBack**; `nu 0.01;`; the lid `fixedValue (1 0 0)` and the walls `noSlip`; `zeroGradient` pressure on the walls; `application icoFoam;` with your time step and end time, and the final time written. Zip the case folder and upload it.

## How it is graded

The grader re-runs your case with a pinned OpenFOAM (v2606) in an isolated container. It checks the solver, the mesh, the boundary conditions, ν and that the run finished with a Courant number ≤ 1. It then samples **u along the vertical centreline** and **v along the horizontal centreline** at the 17 benchmark points of Ghia et al. (1982), as fractions of the lid speed: the RMS difference must be ≤ 0.02 for each.
