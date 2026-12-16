---
layout: default
title: First Simulation
nav_order: 2
---

# Your first simulation

In this walkthrough you pull a metal specimen apart until it breaks. It uses the
built-in **Dogbone** model, whose settings are ready to run, so you don't have to fill
in anything. The simulation itself takes a few minutes.

You need a running PeriHub and an account. See **[Getting Started](GettingStarted.html)**
if you don't have them yet.

## 1. Open the model

Click **PeriHub** in the header to open the editor. On your first visit it starts with
the Dogbone. If you see something else, open the **Model** section on the left and choose
**Dogbone** under **Model name**.

![The editor: settings on the left, preview of the dogbone on the right](assets/images/firstSimulation_setup.png)

The **Preview** tab shows what will happen:

- The colored areas are **blocks**, the regions that can have their own material and
  settings.
- **BC_1** and **BC_2** are the boundary conditions: the left end is held in place, the
  right end is pulled to the right.

## 2. Generate the mesh

Press **Generate mesh**. PeriHub fills the shape with points and writes the input deck,
the file that tells the solver PeriLab what to do.

The **Model** tab now shows the points. Drag to rotate, scroll to zoom and right-drag to
move. The **Input** tab below shows the input deck.

## 3. Run the simulation

Press **Run simulation**. PeriHub first shows how much of the power grid is currently
renewable, in case you'd rather wait for a greener moment. Press **Run simulation** there
to start. You can turn this question off with the leaf button in the header.

The **Jobs** tab shows the progress, and the **Log** tab below shows what PeriLab reports.
**Cancel job** stops the simulation. When everything went well, the log ends with
`PeriLab finished` and `status=completed`.

## 4. See where it breaks

Open the **Results** tab and choose **Damage** in the list at the top left. Damage is the
share of broken connections around a point: 0 is intact, 1 is completely separated.

![Damage in the dogbone at the end of the simulation](assets/images/firstSimulation_damage.png)

Drag the slider at the bottom, or press **Play**, to go through the simulation. The
specimen breaks where it gets wider, first near the pulled end and later near the fixed
end.

Choose **Displacements** or **von Mises Stress** to see how far the points move and how
the load spreads. The gear button has more options, such as the size of the points.

## 5. Plot force over displacement

Open the **Plot** tab. Set **X** to `External_Displacementx` and select `External_Forcex`
for **Y**.

![Force over displacement of the pulled end](assets/images/firstSimulation_plot.png)

The force is negative because the specimen pulls back against the movement. It peaks
just as the specimen starts to break. After that, the curve swings around zero because
the broken-off end vibrates.

## 6. Keep your work

- **Runs** stay in the **Jobs** tab. Click one to open it again with its settings, log and
  results.
- **Download Results** (the arrow next to **Run simulation**) saves the results to your
  computer.
- **Save model as JSON** (the disk next to **Generate mesh**) saves your settings to a
  file. The folder button beside it loads them again.

## Try something else

Change one thing, then generate the mesh and run again:

- **Finer mesh:** raise **Discretization** in the **Model** section from 21 to 31. The
  result gets more detailed, but the run takes about five times as long.
- **Tougher material:** raise **Critical Value** in the **Damage Models** section from
  0.00000001 to 0.000001. The specimen then no longer breaks.
- **Another specimen:** choose a different model, for example **Compact Tension**.

**Reset to model defaults** in the **⋯** menu next to **Generate mesh** brings back the
original settings.

The **[Input reference](input.html)** explains the settings, and the
**[Output reference](output.html)** the results. To build your own specimen, see
**[Own Models](OwnModels.html)**.
