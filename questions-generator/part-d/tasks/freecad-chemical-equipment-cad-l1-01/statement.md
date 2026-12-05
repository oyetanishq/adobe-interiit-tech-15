An agitator in a small mixing tank is driven through a stepped shaft: the Ø30 mm section sits in the coupling and the Ø20 mm section carries the impeller hub. Model the shaft in **FreeCAD** from the drawing.

## What to build

- A single **PartDesign Body** in millimetres.
- The easiest route is one sketch of half the profile (a stepped outline from the axis up to the radii), then a **Revolution** of 360° about the sketch's horizontal axis. Two stacked Pads of circles also work.
- Section 1 is Ø30 mm and 60 mm long; section 2 is Ø20 mm and 40 mm long, so the shaft is 100 mm long.

## Assumptions

- Sharp shoulder at the step, no fillets, chamfers or keyways.
- Constraining your sketch fully is good practice; this task does not grade it.

Check your model: its volume should be π/4 · (30² · 60 + 20² · 40) ≈ 54 977.9 mm³ (Part workbench → Check geometry lists it under Shape content).

## How it is graded

The grader opens your document in FreeCAD, recomputes it and measures the solid itself: the overall length along the axis and the diameter of each cylindrical section, and the volume. It also checks that the model is one valid solid built from sketch-based features in a single Body.
