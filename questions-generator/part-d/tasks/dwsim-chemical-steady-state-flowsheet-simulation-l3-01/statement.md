The overhead of a toluene recovery unit (100 kmol/h, 50 mol% benzene) is partly vaporised and sent to a flash drum. Model the drum in **DWSIM** and find how the feed splits between vapour and liquid at 95 °C and 1 atm.

## Engineering background

At 1 atm an equimolar benzene–toluene mixture starts to boil at about 92 °C (bubble point) and is all vapour above about 98 °C (dew point). At **95 °C** the feed is between the two, so it separates into a benzene-rich vapour and a toluene-rich liquid in equilibrium.

The pair is close to ideal, so Raoult's law or a cubic equation of state (Peng-Robinson, Soave-Redlich-Kwong) is appropriate. For the flash: F = V + L and F·z = V·y + L·x, with yᵢ = Kᵢ·xᵢ from the model.

## What to build

1. Add **Benzene** and **Toluene** and choose a suitable property package.
2. Create the feed: 100 kmol/h, 50 mol% benzene / 50 mol% toluene, 95 °C, 1 atm.
3. Add one **gas–liquid separator**. Connect the feed, a vapour product to the first (vapour) outlet and a liquid product to the second (liquid) outlet.
4. Run the simulation and save the file.

## Assumptions

- Isothermal flash at the feed conditions (95 °C, 1 atm). No pressure drop or heat input.
- 1 atm = 101.325 kPa.

## How it is graded

The grader re-solves your flowsheet and then **independently re-flashes your feed with your chosen property package** at the separator conditions. Your vapour fraction and benzene mole fractions must agree with that calculation, and the mass and benzene balances must close. The property package is graded separately.
