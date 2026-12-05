A cooling-water return line (1000 kg/h at 25 °C) is joined by a hot condensate stream (500 kg/h at 80 °C). Model the junction in **DWSIM** as a mixer and find the temperature of the combined stream.

## Engineering background

A mixer with no heat loss conserves mass and enthalpy: ṁ₃ = ṁ₁ + ṁ₂ and ṁ₃·h₃ = ṁ₁·h₁ + ṁ₂·h₂. For liquid water with a nearly constant heat capacity, the outlet temperature is close to the flow-weighted average of the inlet temperatures. DWSIM solves the balance with real enthalpies from the property package, so its answer differs slightly from the hand estimate.

## What to build

1. Add **Water** as the only compound and choose the **Steam Tables** property package.
2. Create the two feed streams: 1000 kg/h at 25 °C and 500 kg/h at 80 °C, both at 1 atm.
3. Add one **Mixer**. Connect both feeds as inlets and a new material stream as its outlet.
4. Run the simulation and save the file.

## Assumptions

- Adiabatic mixing, no pressure drop. 1 atm = 101.325 kPa.

## How it is graded

The grader opens your file in DWSIM, re-solves it and checks the compound, the property package, both feeds, the mixer and its connections, and that the flowsheet converges. It then reads the mixed stream's mass flow and temperature.
