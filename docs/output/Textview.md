---
layout: default
title: Input deck and log
parent: Output
nav_order: 2
---

# Input deck and log

The panel at the bottom right has two tabs.

## Input

The input deck: the file that tells PeriLab what to simulate. PeriHub writes it when you
press **Generate mesh**. You can edit it here by hand and keep your changes with **Save**.

> Generating again replaces the input deck, including your changes.

## Log

What PeriLab reports while the simulation runs. **Debug** adds more detail.

![The log of a finished simulation](../assets/images/output_log.png)

A successful run ends with `PeriLab finished` and `status=completed`. If something went
wrong, look for lines that start with `[Error]`.
