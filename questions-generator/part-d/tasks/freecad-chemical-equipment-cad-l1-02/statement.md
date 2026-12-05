A centrifugal pump's shaft has a Ø50 mm section that carries the bearing and a Ø35 mm section that carries the impeller. Model the shaft in **FreeCAD** from the drawing.

## What to build

- A single **PartDesign Body** in millimetres.
- The easiest route is one sketch of half the profile (a stepped outline from the axis up to the radii), then a **Revolution** of 360° about the sketch's horizontal axis. Two stacked Pads of circles also work.
- Section 1 is Ø50 mm and 80 mm long; section 2 is Ø35 mm and 120 mm long, so the shaft is 200 mm long.

## Assumptions

- Sharp shoulder at the step, no fillets, chamfers or keyways.
- Constraining your sketch fully is good practice; this task does not grade it.

Check your model: its volume should be π/4 · (50² · 80 + 35² · 120) ≈ 272 533.2 mm³ (Part workbench → Check geometry lists it under Shape content).

## How it is graded

The grader opens your document in FreeCAD, recomputes it and measures the solid itself: the overall length along the axis and the diameter of each cylindrical section, and the volume. It also checks that the model is one valid solid built from sketch-based features in a single Body.
