A light lubricating oil ($\nu = 10^{-4}$ m²/s, about 100 times more viscous than water) flows at a mean velocity of 0.05 m/s between two plates 0.1 m apart. Simulate it in **OpenFOAM** with **simpleFoam** and validate it against the plane Poiseuille solution. This time you plan the case yourself.

## Setup

- Channel **2 m** long, $h = 0.1$ m, 2-D (one cell in $z$, front/back `empty`).
- $\nu = 10^{-4}$ m²/s, uniform inlet velocity $U = 0.05$ m/s.
- Patches: **inlet**, **outlet**, **walls**, **frontAndBack**.
- Mesh: at least **30 cells** across the height (graded). Choose the cells along the length yourself.

## Plan before you build

- $Re = Uh/\nu$ and the entrance length $L_e \approx 0.05\,Re\,h$: where is the flow developed?
- The expected $u_{max}$ and $dp/dx = -12\nu U/h^2$.
- Solver settings that converge (SIMPLE with `residualControl`), and a final iteration that is written.

## What to upload

A zip of the case folder. The profile is checked at x = 1.8 m and dp/dx is fitted between x = 1.2 and 1.9 m.

## How it is graded

The grader re-runs your case with a pinned OpenFOAM (v2606) in an isolated container. It checks the solver, the mesh, the boundary conditions, ν and that the run converged. It then compares the velocity profile at x = 1.8 m with the analytical parabola (largest deviation within 2 % of u_max), fits dp/dx along the centreline between x = 1.2 and 1.9 m (within 2 % of −12νU/h²), and checks that the inlet and outlet fluxes agree.
