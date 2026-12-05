A colleague set up the classic **lid-driven cavity** in OpenFOAM: a 0.1 m square box whose top wall slides at 1 m/s, at $Re = UL/\nu = 100$. The case in **cavity-starter.zip** runs to the end without errors, but its centreline velocities look nothing like the benchmark of **Ghia, Ghia & Shin (1982)**. Find the two mistakes, fix them and upload the corrected case.

## Where to look

- `0/U`: the boundary condition of each patch. The lid (**movingWall**) must move at 1 m/s in $+x$; the other walls (**fixedWalls**) are no-slip.
- `constant/transportProperties`: the kinematic viscosity. With $U = 1$ m/s and $L = 0.1$ m, $Re = 100$ needs $\nu = UL/Re$.
- The mesh (40 × 40), the schemes, the solver settings and the time step ($\Delta t = 0.0025$ s, $Co \le 1$) are correct. The run ends at $t = 1$ s, when the flow is steady.

## What to upload

Zip the corrected case folder (with `0/`, `constant/` and `system/`) and upload it. You don't need to upload results: the grader runs the case itself.

## How it is graded

The grader re-runs your case with a pinned OpenFOAM (v2606) in an isolated container. It checks the solver, the mesh, the boundary conditions, ν and that the run finished with a Courant number ≤ 1. It then samples **u along the vertical centreline** and **v along the horizontal centreline** at the 17 benchmark points of Ghia et al. (1982), as fractions of the lid speed: the RMS difference must be ≤ 0.02 for each.
