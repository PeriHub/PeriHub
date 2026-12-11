# AM workflow page (`/am`) — design

Date: 2026-12-08 · Status: draft for approval

## Intent

Some customers only care about additive manufacturing (AM). Today they go through the general `/perihub` workflow
(14 input-deck panels in 3 groups) to do something that is conceptually three steps. The `/am` page gives them a
dedicated path:

1. **Drop** a G-code (`.gcode`) or KUKA KRL (`.src`) program → the toolpath is previewed.
2. **Mesh** with one click; Sampling / Width / Height are recommended from the program itself.
3. **Run** with one click → the results view shows the printed part by layer, with hot spots, critical areas and
   statistics from PeriLab's HDT analysis.

Success: an AM user gets from file to "which layers / regions are too hot when overprinted" without touching the
general editor.

## Goals

- Drop zone for `.gcode` and `.src`; toolpath preview for both.
- Recommended mesh settings (Sampling, Width, Height) and run settings (Horizon, Final Time) prefilled, editable.
- Material picked from preset library materials (AM presets seeded in the DB), editable after picking.
- Both additive models: `Simple` (polymer extrusion) and `Goldak` (laser-wire DED), with their process inputs.
- HDT band: user sets `Heat Deflection Temperature`, and for `Simple` also `HDT Overprints`, `HDT Band Lower`,
  `HDT Band Upper`. For `Goldak` (no band/overprint keys in PeriLab) only the HDT value; band-related UI is hidden.
- Results: layer slider (show up to layer N / single layer), critical-area highlighting, hot spot table, summary
  statistics (node count, layers, % nodes flagged, worst layers).
- "Open in full editor" hands the current model to `/perihub` at any point.
- **Licensed and hidden:** `/am` exists only for deployments with the AM license feature; otherwise (and for guests)
  it is not shown anywhere and its routes refuse.

## Non-goals (for now)

- Interlayer bonding (the "minimum bonding" check is meant to use PeriLab's Interlayer Bonding thermal model,
  `Bonding Target` / Bonding Degree) — wanted later, not in v1. Don't block it: the results additions should treat
  "critical field" generically so a bonding field can be added.
- Side-by-side run comparison and a PDF report — belong to the optimization phase.
- Process optimization / iteration (speed limits, feeding PeriLab's speed-corrected program back in, comparing runs).
  v1 only offers the corrected program as a download if PeriLab wrote one.
- Mechanical loading of the printed part, damage, contact.
- A landing-page switch for AM-only orgs (approach C) — cheap follow-up when a customer asks.
- A PeriHub-side fallback when PeriLab has no `/inspect`.

## Anti-goals

- A second G-code/KRL parser in PeriHub that drifts from PeriLab's.
- A parallel UI: new look, duplicated panels/viewers, or AM copies of existing components. `/am` must reuse the
  main components and keep the PeriHub look.
- Hiding the general editor's power: anything `/am` can't express must still be reachable via "Open in full editor".
- `/am` silently overwriting the model a user has open in `/perihub`.
- Bypassing `deck_guard.py` — every deck still goes through the normal submit path.

## Approaches considered

- **A. AM mode inside `/perihub`** — hide non-AM panels via `ExpansionComp`'s `visible()` hook, add a stepper and an
  AM results tab. Least code, but the 3-click flow stays inside the generic page and every AM tweak fights it.
- **B. Separate lean `/am` page on shared internals** — own route, same shell and components as `/perihub`, reusing
  `ExpansionComp`, the expansion panels, `ViewComp`/`ResultsView`, `TextComp`, generate/jobs/results endpoints.
  Clean UX and a natural home for the later optimization work. **Chosen.**
- **C. B + org/admin setting making `/am` the landing page** — deferred.

Recommended settings: **PeriLab measures, PeriHub decides** (agreed). PeriLab already parses both formats and owns
the sampling semantics (and the KRL parser is licensed); PeriHub owns the policy limits (`MAX_NODES`).

## Current state (what exists)

- PeriHub: `.gcode` upload as mesh (`src/lib/utils/mesh-file.ts`), toolpath preview (`views/GcodeView.svelte`,
  via `gcode-preview`), `Gcode` discretization settings (`expansions/Discretization.svelte`), Thermal and Additive
  panels, sliced-mesh cache (`backend/app/support/gcode_mesh_cache.py`), results 3D view (`views/ResultsView.svelte`,
  `ResultsScene.svelte`, `GET /results/points` binary frames with a non-zero `filter`), run summary
  (`GET /results/summary`), library materials (`db/models.py: Material`, `routers/library.py`), license gating
  (`entitlements.py`, `require_feature(...)`, used e.g. by `ee/oauth.py`).
- PeriHub has **no** `.src` upload/preview, no layer-aware view, no hot spot report or corrected-program handling.
- `modelStore` (`src/lib/stores/model-store.svelte.ts`) is one shared object persisted to localStorage.
- PeriLab schema (`src/lib/perilab/schema.json`): `Discretization.Kuka` (licensed) and `Discretization.Gcode`, both
  with `Sampling`, `Width`, `Height`, `Overwrite Mesh`; Additive Models `Goldak` and `Simple` with
  `Heat Deflection Temperature` (HDT Exceedance / Critical / Duration, hot spot report); `Simple` also has
  `HDT Overprints`, `HDT Band Lower/Upper` (need the `Layer` mesh column). The corrected program is written only when
  `Maximum Print Speed` is set.
- PeriLab source (`~/PeriLab.jl`): the G-code importer already fills `Layer` (`Gcode_Mesh.jl`, Z rises > half a
  layer height); the Kuka importer does too. **All** additive models need a PeriLab license
  (`Additive_Factory.load_licensed_models` loads licensed modules for any deck with `Models: Additive Models`).
  Kuka importer and HDT reporting live in licensed modules not in the open checkout.
- PeriLab's own example deck: `test/fullscale_tests/test_Additive/additive_gcode.yaml` (Horizon, Final Time, time
  step, outputs, thermal BCs for a G-code run).
- PeriLab HTTP API (`~/PeriLab.jl/app/main.py`): `/health`, `/version`, `/schema`, `/validate`, `/jobs/*`. PeriHub
  pins `perihub/perilab:3.0.0`; external-solver customers run their own version.

## Design

### 1. PeriLab changes (prerequisite)

- **`POST /inspect`** on the PeriLab API: multipart upload of the program + `type` (`Gcode` | `Kuka`). Returns JSON:
  `layer_heights` (dominant + min/max), `strand_width_hint` (from extrusion values or slicer comments for G-code;
  from the program for KRL when available; null otherwise), `path_length` (extruding moves only), `print_time`
  (from feed rates, same clock the mesher uses for activation times), `bbox`, `layer_count`, and `paths`: a decimated
  polyline per layer for preview (needed for KUKA, which PeriHub cannot preview itself). Uses the same parsers as
  meshing; Kuka requires the license like meshing does.
- **Source line per node:** both importers (G-code, Kuka) write a `Source_Line` mesh column (1-based line number in the
  program of the path segment the node was sampled from), carried to the Exodus output like `Layer`. Needed for the
  program mapping in the results view (feature 4 below).
- **Builder confirms `Layer` reaches the Exodus output** (so `GET /results/points` can filter on it). If it does
  not, exposing it as an output field is a PeriLab task in this list.
- Release a PeriLab version with `/inspect`; bump PeriHub's pinned image.

### 2. PeriHub backend

- **Licensing:** AM code lives under `backend/app/ee/am/` (`LICENSE_EE.md`); routes gated with
  `require_feature("additive")` (the license server's AM feature; strict: off without a license server); guests are refused (`require_feature` + guest check). `GET /config/public`
  exposes `am_enabled` (licensed and caller not a guest) so the frontend can hide the page and nav entry. Core code
  doesn't import from `ee/` except `main.py` mounting the router (existing convention).
- **Version check:** `/am/inspect` returns a clear error ("needs PeriLab ≥ X with /inspect") when PeriLab lacks the
  endpoint (404); the page shows it. No fallback parser.
- `perilab_api_client.inspect(file, type)` + `POST /am/inspect` (operation_id `inspect_toolpath`) forwards to
  PeriLab and adds the **recommendation** (my calls, tunable):
  - `height` = dominant layer height; `width` = strand width hint, else `1.5 × height` (flagged as guessed);
  - `sampling` = `width / 2`, increased until the expected node count (`path_length / sampling × nw × nh`, the
    formula PeriLab uses) fits `MAX_NODES`; response says when it was capped;
  - `horizon` = `3 × max(sampling, width / nw, height / nh)` (largest node spacing; PeriLab's `additive_gcode.yaml`
    uses Horizon 2.0 with Sampling 6.0, so a fixed multiple of Sampling doesn't hold);
  - `final_time` = `print_time` + cool-down (default 10 % of print time, editable);
  - output steps: fixed default (e.g. 100), time step / safety factor: PeriLab defaults.
- `.src` accepted wherever `.gcode` is (upload endpoint, `mesh-file.ts` → `MeshType` gains `'kuka'`, discretization
  `discType` gains `kuka`, `model_writer.py` writes `Discretization: Type: Kuka` + `Kuka:` block).
  `gcode_mesh_cache.py` generalised to cover `.src` → `.txt` the same way. These are core (plain discretization
  support, the license check is PeriLab's), not `ee/`.
- **AM results endpoint** `GET /am/report` (operation_id `get_am_report`, in `ee/am/`): parses PeriLab's hot spot
  report and returns JSON (hot spots: layer, position, value, duration; per-layer flagged counts; totals), plus
  whether a speed-corrected program exists (downloaded via the existing `get_perihub_result_file`).
- **AM material presets**: an Alembic data migration seeds public library `Material` rows tagged `am`, each holding
  material + thermal properties + HDT (density, conductivity, heat capacity, emissivity/convection, HDT, typical
  print temperature). `Material.owner_id` is non-nullable → owned by a system user created by the migration.
  Process values (bed temperature, ambient temperature, heat-transfer coefficient, laser power etc.) are **not** in
  the preset; they are entered in the Thermal/Additive panels with defaults.
- Regenerate `src/lib/client/` (`npm run client`).

### 3. PeriHub frontend — `/am` page

**Hard constraint: reuse, don't rewrite. `/am` must look and behave like PeriHub.** It is the `/perihub` page with a
different left column, not a new app. New frontend code is limited to the step header, the preset picker, the
KUKA polyline preview and the layer/hot-spot additions to the existing results view.

`src/routes/am/+page.svelte` reuses the `/perihub/+page.svelte` shell (same resizable layout, mobile tabs, styling):

```
┌ left (AM) ──────────────┐┌ ViewActions ─────────────────────────┐
│ AM step header           ││ ViewComp (unchanged): ModelView /    │
│  [drop .gcode/.src]      ││  GcodeView, ResultsView, Jobs, ...   │
│  [Generate mesh] [Run]   ││  ResultsView + layer slider (new)    │
│ ExpansionComp, AM groups:││  + hot spot panel (new)              │
│  Discretization (rec.)   │├ TextActions ─────────────────────────┤
│  Material (+preset ▾)    ││ TextComp (unchanged): deck, log      │
│  Thermal                 │└──────────────────────────────────────┘
│  Additive (Simple/Goldak)│
│ Open in full editor →    │
└──────────────────────────┘
```

- Factor the shell out of `/perihub/+page.svelte` into a shared layout component (left slot) used by both pages,
  instead of copying it. `ModelActions` stays as-is on `/perihub`; `/am` uses the AM step header in its place.
- Page and nav entry hidden unless `publicConfig.am_enabled`; direct navigation without it redirects to `/perihub`.
- `ExpansionComp` takes an optional `groups` prop (default: today's `PANEL_GROUPS`); `/am` passes an AM list
  (Discretization, Material, Thermal, Additive, optionally Output/Solver collapsed). The panels are the existing
  expansion components, unchanged except:
  - `Discretization` shows the "recommended / capped" hint next to the values the step header wrote;
  - the preset picker (library materials tagged `am`) sits in the AM step header, because a preset fills block,
    thermal and additive values besides the material; it reuses `material-library.ts` (`fromLibrary`), the
    `Material` panel stays unchanged;
  - `Additive` already renders the `Simple` / `Goldak` fields (HDT, bands, laser parameters) from the schema — no
    new forms.
- **Separate saved model:** `modelStore` gets a persistence key; `/am` uses its own key, so it never overwrites the
  `/perihub` model. "Open in full editor" copies the AM model into the `/perihub` key and navigates. (My call.)
- Everything else goes through `modelStore.modelData` (one block, chosen material, thermal + additive model,
  `Solver.Additive Models: true`, an output with temperature + HDT fields + `Layer`), so the existing generate /
  submit / results / jobs / log code works unchanged.
- Preview: G-code via existing `GcodeView`; KUKA via a small polyline renderer fed by `/am/inspect` `paths`, shown in
  the same `ModelView` slot.
- **No separate AM viewer.** `ResultsView` gains, only when the result has a `Layer` field (so `/perihub` benefits
  too, for licensed users):
  - layer slider (show `Layer ≤ N` or `= N`);
  - "critical only" toggle on a critical field (HDT Critical in v1; generic so a bonding field can be added later);
  - hot spot panel from `/am/report` (table; clicking a row jumps to its layer) with stats (nodes, layers,
    % flagged, worst layers) and the corrected-program download if present — shown only when `am_enabled`;
  - colouring by Temperature / HDT fields uses the existing variable picker;
  - `/results/points` may need a numeric range filter (e.g. `Layer` ≤ N) next to its non-zero `filter` — builder
    decides the minimal extension.
- **Viewer features (agreed, all in v1):**
  1. **Per-layer chart** — peak temperature at overprint and % nodes flagged per layer, with the HDT (and band)
     as reference lines; existing `SeriesLineChart`, data from `/am/report`'s per-layer values. Clicking a layer
     sets the layer slider.
  2. **Print playback** — existing time-step playback in `ResultsView` combined with the layer filter, so the part
     is seen building up and cooling (only activated nodes shown per step). No new controls beyond the layer filter.
  3. **Node probe** — click a node in the 3D view → its temperature history over time with HDT / band lines.
     New endpoint `GET /results/node-history` (core, next to `/results/points`): reads one node's variable over all
     steps of the Exodus file; chart via `SeriesLineChart`.
  4. **Program mapping** — critical nodes are grouped by `Source_Line` into line ranges per layer ("lines 1234–1260,
     layer 17, too hot"); listed in the hot spot panel, clicking a range highlights those nodes in 3D and shows the
     program source around it (existing `TextView`/`CodeBlock`). `/am/report` returns the ranges (computed in
     PeriHub from `Line` + the critical field if PeriLab's report doesn't carry them).

### 4. Tests

- Backend unit: recommendation logic (cap by node limit, width fallback, horizon/final time), `model_writer` Kuka
  block, am-report parsing on a fixture, `/am/*` refused without the license feature and for guests, deck_guard
  still passes AM decks.
- Frontend unit: pure helpers (node-count estimate, AM deck assembly) in `src/lib/utils/`, tested in `test/unit/`.
- e2e: drop a small G-code fixture → mesh → (mocked) results view renders.

## Left to the builder

- Exact names of PeriLab's HDT result fields, the hot spot report file name/format, and the speed-corrected program
  file name — read them from the licensed PeriLab modules / a real run.
- Polyline decimation and payload size for `/inspect`.
- Default values for the process inputs (bed/ambient temperature, heat-transfer coefficient, Goldak laser
  parameters) — take them from PeriLab's example decks.
- Which concrete AM materials to seed (a handful of common polymers is enough to start).
- Visual details of the step header and hot spot panel (existing UI components).
