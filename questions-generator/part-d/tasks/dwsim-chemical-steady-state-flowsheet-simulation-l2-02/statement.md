The feed to a benzene–toluene distillation column (100 kmol/h, equimolar) is stored at 30 °C and must be preheated to 85 °C, just below its bubble point, before it enters the column. Model the preheater in **DWSIM** and find the duty.

## Engineering background

Benzene and toluene are chemically similar, so their mixture is close to ideal and a cubic equation of state such as **Peng-Robinson** describes it well. At 1 atm an equimolar mixture starts to boil at about 92 °C, so at 85 °C the outlet is still all liquid and the duty is sensible heat only: Q ≈ n c_p,mix ΔT.

## What to build

1. Add **Benzene** and **Toluene** and choose the **Peng-Robinson** property package.
2. Create the feed: 100 kmol/h, 50 mol% benzene and 50 mol% toluene, 30 °C, 1 atm.
3. Add one **Heater** with an **energy stream**. Set the calculation mode **Outlet Temperature** to 85 °C, with no pressure drop.
4. Run the simulation and save the file.

## Assumptions

- No pressure drop, no heat loss. 1 atm = 101.325 kPa.

## How it is graded

The grader re-solves your flowsheet and checks the compounds, the property package, the feed, the heater's specification and connections, and convergence. It then reads the outlet temperature and the heat duty.
