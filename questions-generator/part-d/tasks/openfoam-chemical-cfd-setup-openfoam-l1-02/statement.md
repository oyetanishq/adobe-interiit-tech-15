Flow between two parallel plates is the simplest case with an exact solution, so it is the usual first check of a CFD setup. Set up a 2-D channel in **OpenFOAM**, run it with **simpleFoam** and compare the result with the analytical **plane Poiseuille** solution.

## Setup

- Channel 1 m long, plates $h = 0.1$ m apart, 2-D (one cell in $z$, front and back `empty`).
- Fluid with $\nu = 10^{-5}$ m²/s, entering with a uniform velocity $U = 0.01$ m/s, so $Re = Uh/\nu = 100$.
- Patches: **inlet** (left), **outlet** (right), **walls** (top and bottom), **frontAndBack**.
- Mesh: at least **20 cells** across the height. 100 × 20 is plenty.

## Analytical solution

Once the flow has developed (after an entrance length of about $0.05\,Re\,h = 0.5$ m), the profile is a parabola, $u(y) = 6U\,(y/h)(1 - y/h)$ with $u_{max} = 1.5U$, and the kinematic pressure falls linearly with $dp/dx = -12\nu U/h^2$.

## What to build

1. `system/blockMeshDict`: one block with the four patches above.
2. `constant/transportProperties` (`transportModel Newtonian; nu 1e-05;`) and `constant/turbulenceProperties` (`simulationType laminar;`).
3. `0/U`: inlet `fixedValue (0.01 0 0)`, outlet `zeroGradient`, walls `noSlip`. `0/p`: inlet and walls `zeroGradient`, outlet `fixedValue 0`.
4. `system/controlDict` (`application simpleFoam;`), `fvSchemes` (steady state) and `fvSolution` (SIMPLE, with `residualControl` so the run stops once converged). Make sure the final iteration is written.
5. Run it, then zip the case folder and upload it.

## How it is graded

The grader re-runs your case with a pinned OpenFOAM (v2606) in an isolated container. It checks the solver, the mesh, the boundary conditions, ν and that the run converged. It then compares the velocity profile at x = 0.9 m with the analytical parabola (largest deviation within 2 % of u_max), fits dp/dx along the centreline between x = 0.6 and 0.95 m (within 2 % of −12νU/h²), and checks that the inlet and outlet fluxes agree.
