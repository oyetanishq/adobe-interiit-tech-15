A solvent make-up tank blends pure methanol (50 kmol/h at 30 °C) with hot process water (50 kmol/h at 60 °C). Model the blend in **DWSIM** and find the flow and temperature of the mixed stream.

## Engineering background

With no heat loss, a mixer conserves mass and enthalpy. A first estimate of the blend temperature is the average of the inlet temperatures weighted by each stream's heat capacity flow, n·c_p. Methanol and water are polar and form a non-ideal solution, so DWSIM needs an activity-coefficient model with methanol–water interaction parameters: **NRTL**.

## What to build

1. Add **Methanol** and **Water** as compounds and choose the **NRTL** property package.
2. Create the two feeds: 50 kmol/h pure methanol at 30 °C and 50 kmol/h pure water at 60 °C, both at 1 atm.
3. Add one **Mixer**, connect both feeds and a new outlet stream.
4. Run the simulation and save the file.

## Assumptions

- Adiabatic mixing, no pressure drop. 1 atm = 101.325 kPa.
- Specify each feed by its molar flow and composition (mole fraction 1 for its own compound).

## How it is graded

The grader re-solves your flowsheet in DWSIM and checks the compounds, the property package, both feeds, the mixer and its connections, and convergence. It then reads the blend's mass flow and temperature.
