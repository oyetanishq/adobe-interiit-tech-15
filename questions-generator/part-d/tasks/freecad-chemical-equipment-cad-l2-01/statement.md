A pipe rack needs an L-shaped support bracket: the vertical leg bolts to a column and the pipe clamp bolts through two holes in the base. Model the bracket in **FreeCAD** from the two views in the drawing.

## What to build

- A single **PartDesign Body** in millimetres.
- Sketch the L profile (front view) on a vertical plane: base 120 mm long and 10 mm thick, leg 80 mm high overall and 10 mm thick. **Pad** it 50 mm (a symmetric pad keeps the centreline on the origin).
- Sketch the two Ø8 mm holes on the base and **Pocket** them through all, at 40 mm and 100 mm from the leg's outer face, on the base's centreline.
- **Fully constrain every sketch**: this task grades it. The Sketcher shows "Fully constrained" when no degrees of freedom are left.

## Assumptions

- Sharp inside corner (no fillet between base and leg), plain through-holes.

Check your model: the volume should be 120·50·10 + (80 − 10)·50·10 − 2·π/4·8²·10 ≈ 93 994.7 mm³.

## How it is graded

The grader opens your document in FreeCAD, recomputes it and measures the solid itself: the length, height and width, the base and leg thicknesses, each hole's diameter, its distance from the leg face and the base centreline, the spacing between the holes, and the volume. It also checks that the model is one valid solid built from sketch-based features in a single Body, and that every sketch is fully constrained.
