The overhead of a methanol stripper (100 kmol/h, 30 mol% methanol) is partly condensed and separated in a flash drum at 85 °C and 1 atm. Model the drum in **DWSIM** and find the vapour fraction and the two phase compositions.

## Engineering background

Methanol–water is **non-ideal**: the activity coefficient of methanol in water is well above 1, so methanol is more volatile than Raoult's law predicts. At 1 atm a 30 mol% mixture starts to boil near 78 °C and is all vapour near 92 °C. At **85 °C** it splits into a methanol-rich vapour and a water-rich liquid.

Use an activity-coefficient model with methanol–water interaction parameters: **NRTL**. For the flash: F = V + L and F·z = V·y + L·x.

## What to build

1. Add **Methanol** and **Water** and choose the **NRTL** property package.
2. Create the feed: 100 kmol/h, 30 mol% methanol / 70 mol% water, 85 °C, 1 atm.
3. Add one **gas–liquid separator**, with a vapour product on the first outlet and a liquid product on the second.
4. Run the simulation and save the file.

## Assumptions

- Isothermal flash at the feed conditions (85 °C, 1 atm). No pressure drop or heat input.
- 1 atm = 101.325 kPa.

## How it is graded

The grader re-solves your flowsheet and then **independently re-flashes your feed with your chosen property package**. Your vapour fraction and methanol mole fractions must agree with that calculation, and the mass and methanol balances must close. The property package is graded separately: an ideal model solves cleanly but predicts the wrong split.
