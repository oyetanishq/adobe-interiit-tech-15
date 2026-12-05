Water at about 20 °C flows slowly through a narrow gap between two plates, as in a plate heat exchanger channel. Simulate it in **OpenFOAM** with **simpleFoam** and check it against the plane Poiseuille solution.

## Setup

- Channel 1 m long, plates $h = 0.02$ m (20 mm) apart, 2-D (one cell in $z$, front/back `empty`).
- Water: $\nu = 1.0 \times 10^{-6}$ m²/s. Uniform inlet velocity $U = 0.005$ m/s.
- Patches: **inlet**, **outlet**, **walls** (top and bottom), **frontAndBack**.
- Mesh: at least **20 cells** across the 20 mm gap.

## Before you run

1. Work out $Re = Uh/\nu$. Is the flow laminar?
2. Estimate the entrance length $L_e \approx 0.05\,Re\,h$. Is the flow developed well before $x = 0.9$ m, where the profile is checked?
3. Work out the expected $u_{max} = 1.5U$ and $dp/dx = -12\nu U/h^2$.

## What to build

The same structure as any simpleFoam case: `blockMeshDict` with the four patches, `transportProperties` with water's ν, `turbulenceProperties` with `simulationType laminar;`, a uniform `fixedValue` inlet, `noSlip` walls, `fixedValue 0` outlet pressure, steady-state schemes and SIMPLE with `residualControl`. Zip the case folder and upload it.

## How it is graded

The grader re-runs your case with a pinned OpenFOAM (v2606) in an isolated container. It checks the solver, the mesh, the boundary conditions, ν and that the run converged. It then compares the velocity profile at x = 0.9 m with the analytical parabola (largest deviation within 2 % of u_max), fits dp/dx along the centreline between x = 0.6 and 0.95 m (within 2 % of −12νU/h²), and checks that the inlet and outlet fluxes agree.
