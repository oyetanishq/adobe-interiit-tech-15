A fermentation broth pre-concentrate (40 mol% ethanol) is partially vaporised and sent to a flash drum to produce an ethanol-enriched vapour. Model the flash drum in DWSIM and determine how the feed splits between vapour and liquid.

## Engineering background

At 1 atm, a 40 mol% ethanol–water mixture starts to boil at about 81 °C (bubble point) and is fully vapour above about 89 °C (dew point). At **84 °C** the feed lies between the two, so it separates into two phases in equilibrium.

Ethanol–water is **strongly non-ideal**: it forms a minimum-boiling azeotrope near 89 mol% ethanol. Raoult's law and cubic equations of state with default parameters predict the wrong phase behaviour. Use an activity-coefficient model with ethanol–water interaction parameters, such as **NRTL** or **UNIQUAC**.

For the flash: F = V + L and F·z = V·y + L·x, with yᵢ = Kᵢ·xᵢ given by the thermodynamic model.

## What to build

1. Add **Ethanol** and **Water** as compounds and choose an appropriate property package.
2. Create the feed stream: 100 kmol/h, 40 mol% ethanol / 60 mol% water, 84 °C, 1 atm.
3. Add one **gas–liquid separator** (flash drum). Connect the feed, then a vapour product to the first (vapour) outlet and a liquid product to the second (liquid) outlet.
4. Run the simulation and save the file.

## Assumptions

- Isothermal flash at the feed conditions (84 °C, 1 atm). Do not add a pressure drop or heat input.
- 1 atm = 101.325 kPa.

## How it is graded

The grader re-solves your flowsheet and then **independently re-flashes your feed with your chosen property package** at the separator conditions. Your vapour fraction and phase compositions must agree with that calculation. The property package itself is graded separately, so a self-consistent but unsuitable model loses those marks.
