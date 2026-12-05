A level transmitter on a storage tank is held by a small L-bracket: the leg is welded to the tank's nozzle plate and the transmitter bolts through two holes in the base. Model the bracket in **FreeCAD** from the two views in the drawing.

## What to build

- A single **PartDesign Body** in millimetres.
- Sketch the L profile (front view) on a vertical plane: base 80 mm long and 6 mm thick, leg 50 mm high overall and 6 mm thick. **Pad** it 30 mm (a symmetric pad keeps the centreline on the origin).
- Sketch the two Ø6 mm holes on the base and **Pocket** them through all, at 30 mm and 70 mm from the leg's outer face, on the base's centreline.
- **Fully constrain every sketch**: this task grades it. The Sketcher shows "Fully constrained" when no degrees of freedom are left.

## Assumptions

- Sharp inside corner (no fillet between base and leg), plain through-holes.

Check your model: the volume should be 80·30·6 + (50 − 6)·30·6 − 2·π/4·6²·6 ≈ 21 980.7 mm³.

## How it is graded

The grader opens your document in FreeCAD, recomputes it and measures the solid itself: the length, height and width, the base and leg thicknesses, each hole's diameter, its distance from the leg face and the base centreline, the spacing between the holes, and the volume. It also checks that the model is one valid solid built from sketch-based features in a single Body, and that every sketch is fully constrained.
