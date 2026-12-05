A DN50 process line needs a slip-on style flange with six bolt holes. Model it in **FreeCAD** from the drawing: a Ø150 mm disc, 15 mm thick, with a Ø60 mm bore and 6 Ø12 mm bolt holes equally spaced on a Ø115 mm pitch circle.

## What to build

- A single **PartDesign Body** in millimetres.
- **Pad** a sketch of two concentric circles (Ø150 and Ø60) by 15 mm.
- Add the bolt holes: sketch one Ø12 hole on the pitch circle, Pocket it through all and use a **Polar Pattern** of 6 occurrences, or sketch all 6 holes and pocket them together.
- **Fully constrain every sketch**: this task grades it. A hole's centre needs its position fixed (for example a distance from the origin along an axis, or a construction line at the pitch radius), not only its diameter.

## Assumptions

- Plain through-holes parallel to the flange axis; no raised face, chamfers or fillets.
- The angular position of the first hole is free: only the spacing between holes is graded.

Check your model: the volume should be [π/4 · (150² − 60²) − 6 · π/4 · 12²] · 15 ≈ 212 481.6 mm³.

## How it is graded

The grader opens your document in FreeCAD, recomputes it and measures the solid itself: the outer and bore diameters, the thickness, each bolt hole's diameter, its distance from the axis (the pitch circle), the number of holes and the angular spacing between them, and the volume. It also checks that the model is one valid solid built from sketch-based features in a single Body, and that every sketch is fully constrained.
