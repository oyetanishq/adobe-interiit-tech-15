Boiler feed water (2000 kg/h at 20 °C) is preheated to 90 °C before it enters the deaerator. Model the preheater in **DWSIM** and find the heat duty it needs.

## Engineering background

For a heater with no phase change, the steady-state energy balance is Q = ṁ (h_out − h_in) ≈ ṁ c_p (T_out − T_in). With c_p ≈ 4.18 kJ/(kg·K) this gives a first estimate; DWSIM uses the Steam Tables enthalpies.

## What to build

1. Add **Water** and choose the **Steam Tables** property package.
2. Create the feed: 2000 kg/h at 20 °C and 1 atm.
3. Add one **Heater**. Connect the feed, a new outlet stream and an **energy stream**.
4. In the heater, choose the calculation mode **Outlet Temperature** and set 90 °C, with no pressure drop.
5. Run the simulation and save the file.

## Assumptions

- No pressure drop and no heat loss. 1 atm = 101.325 kPa.

## How it is graded

The grader re-solves your flowsheet and checks the compound, the property package, the feed, the heater's specification and connections, and convergence. It then reads the outlet temperature and the heat duty.
