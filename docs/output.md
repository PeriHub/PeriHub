---
layout: default
title: Output
nav_order: 2
has_children: true
---

# The output reference

The right side of the editor runs your simulation and shows what it found. For a guided
example, see **[First Simulation](FirstSimulation.html)**.

## Run

**Run simulation** is available once the mesh exists. Next to it you choose how many
processes and threads the simulation uses, and the PeriLab server if there is more than
one. The steps on the right show how far you are.

## Tabs

A tab appears as soon as there is something to show in it.

| Tab           | What you see                                                                                     |
| ------------- | ------------------------------------------------------------------------------------------------ |
| **Preview**   | The shape, its blocks and boundary conditions. Follows your settings.                            |
| **Model**     | The points of the generated mesh. See **[3D views](output/Modelview.html)**.                     |
| **Jobs**      | All your runs.                                                                                   |
| **Results**   | The results on the points. See **[3D views](output/Modelview.html)**.                            |
| **Plot**      | Values over time, or one value over another.                                                     |
| **Analysis**  | The picture of the last analysis you ran.                                                        |
| **Renewable** | The share of renewable power in the grid, if the **Renewable energy check** in the header is on. |

Below them are the **[input deck and log](output/Textview.html)**.

**Results** needs an output with **Output File Type** `Exodus`, and **Plot** one with
`CSV`. Add them in the **Output** section before you run.

## Jobs

Click a run to open it again with its settings, input deck, log and results. If your open
model has changes, PeriHub asks before it replaces them.

The buttons on the right open, download, cancel or delete a run. Deleting removes its log
and results. **Delete all** next to a model's name removes all its runs and its files on
the server. Cancel running jobs first.

## Plot

Choose the value for the horizontal axis under **X** and click the values to draw next to
**Y**. If the model writes several CSV outputs, choose one under **Output**.

## Analysis

Some models can draw a result picture, for example a crack path. They have a picture
button next to **Run simulation**. To add this to your own model, see
**[Own Models](OwnModels.html)**.

## Download

The arrow next to **Run simulation** downloads the results of the open run:

- **Only the result:** the Exodus file, for example to open it in ParaView.
- **All data:** a `.zip` file with the results, input files and log.
