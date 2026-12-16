---
layout: default
title: 3D views
parent: Output
nav_order: 2
---

# 3D views

The **Model** and **Results** tabs show your part as points in 3D. Drag to rotate, scroll
to zoom and right-drag to move.

## Model

The points of the generated mesh, colored by block. Use it to check the mesh before you
run the simulation.

![The mesh of the dogbone, colored by block](../assets/images/output_model.png)

**Radius** sets the size of the points. **Resolution** makes them rounder, which is slower
for large models.

## Results

The points colored by a result, such as damage or displacement.

![Damage in the dogbone](../assets/images/firstSimulation_damage.png)

- **Value:** choose it at the top left. For values with a direction, choose **X**, **Y**,
  **Z** or **Magnitude** next to it.
- **Time:** drag the slider at the bottom or press **Play**.
- **Colors:** click the color bar to set its smallest and largest value. Otherwise they fit
  the step you see.
- **Camera:** the buttons at the top right reload the results, reset the view, look from a
  fixed direction and save a picture.

The gear button has the other options:

| Option                  | What it does                                                              |
| ----------------------- | ------------------------------------------------------------------------- |
| **Filter**              | Shows only points where this value isn't zero, for example damaged ones.  |
| **Displacement factor** | Exaggerates the movement, so that small deformations become visible.      |
| **Node size**           | Size of the points.                                                       |
| **Resolution**          | How round the points are.                                                 |
| **Background**          | Background color.                                                         |

A dot on the gear button means that a filter is on and some points may be hidden.
