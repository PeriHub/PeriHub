# AM workflow — PeriHub part Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A license-gated `/am` page: drop a G-code / KUKA program, get recommended mesh settings, pick an AM material preset, run, and inspect layers, hot spots, node histories and the program lines behind critical regions — built from PeriHub's existing components.

**Architecture:** Core gets plain KUKA discretization support, two results-endpoint extensions (range filter, node history) and a modelStore workspace key. Everything AM-specific on the backend lives in `backend/app/ee/am.py` behind `require_feature("am_workflow")` + `require_non_guest`, mounted in `main.py` like `ee/cluster.py`. The frontend factors the `/perihub` shell into a shared component and adds `/am` with a different left column; `ResultsView` gains layer/critical/hot-spot/probe additions that appear only when the result has a `Layer` field.

**Tech Stack:** FastAPI, SQLAlchemy/Alembic, pytest; Svelte 5 runes, SvelteKit, TypeScript, Tailwind, three.js; vitest, Playwright.

**Spec:** `docs/superpowers/specs/2026-12-08-am-workflow-design.md`. PeriLab counterpart: `docs/superpowers/plans/2026-12-08-am-perilab.md` (its Task 2 defines the `/inspect` JSON this plan consumes).

## Global Constraints

- Reuse, don't rewrite: `/am` must look and behave like PeriHub; no AM copies of existing components (spec anti-goal).
- License feature name: `am_workflow`. `/am/*` routes: 402 without it, 401 without login, 403 for guests. Page + nav entry hidden unless `publicConfig.amEnabled` and the user isn't a guest.
- Core must not import from `ee/` except `main.py` mounting the router (CLAUDE.md).
- Every deck still goes through the normal generate/submit path and `deck_guard.py`.
- No PeriHub-side G-code/KRL parser; without PeriLab `/inspect`, `/am/inspect` answers 502 with `"PeriLab <version> has no /inspect - AM needs PeriLab >= <release from PeriLab plan Task 6>"`.
- Recommendation rules (my calls in the spec, keep exact): `height` = `layer_heights.dominant`; `width` = `strand_width_hint` or `1.5 × height` (`width_guessed: true`); `sampling` = `width / 2`, raised to `path_length × nw × nh / max_nodes` when that is larger (`capped: true`); `horizon` = `3 × max(sampling, width / nw, height / nh)`; `final_time` = `1.1 × print_time`; output steps `100`.
- Exodus field names `Layer`, `Source_Line`, `Active`, `Temperature` are fixed; the HDT field names (`HDT Exceedance`, `HDT Critical`, `HDT Duration`), the hot spot report and corrected-program file names come from licensed PeriLab code — keep them as constants in `ee/am.py` (`HDT_FIELDS`, `REPORT_GLOBS`) and confirm them against a real licensed run (Task 11).
- Backend style: black/isort, line length 120, module docstring with the "why" (CLAUDE.md). Regenerate `src/lib/client/` with `npm run client` after backend endpoint changes; never hand-edit it.
- No git commits (user preference): where a step would commit, skip it.

## Review Focus

- `.src` upload: python-magic may report KRL files as `text/x-c` or similar → upload refused with 415. Expected: `.src` accepted. (Task 1 test.)
- A result without `Layer` (any non-AM run, or an AM run whose deck didn't output it) → `/perihub` results view unchanged, no layer slider, no errors. (Task 10 test.)
- Range filter that matches no node (layer slider beyond the last printed layer at an early step) → the existing "All nodes are filtered out" 404 is shown as a notice, playback continues. (Task 4 test.)
- `/am/inspect` on a program with no extruding moves (`path_length` 0) → no division by zero; 422 "No printed paths found - check Start/Stop commands". (Task 3 test.)
- Switching between `/perihub` and `/am` repeatedly → each keeps its own model; "Open in full editor" overwrites the `/perihub` model only after a confirm when that one differs from the default. (Task 7 test.)

---

### Task 1: KUKA discretization (core)

**Files:**

- Modify: `backend/app/support/writer/yaml_writer_perilab.py:22,64-68` (`MESH_TYPES`, discretization)
- Modify: `backend/app/support/base_models.py:412` (comment: `"txt" | "e" | "gcode" | "kuka"`)
- Modify: `backend/app/support/gcode_mesh_cache.py` (`_gcode_of`, `_mesh_name`, docstring)
- Modify: `backend/app/routers/upload.py:32-37` (accept `.src` regardless of sniffed text MIME)
- Modify: `src/lib/utils/mesh-file.ts`
- Modify: `src/lib/components/expansions/Discretization.svelte:76-79` (show `node(['Kuka'], ...)` for `kuka`)
- Test: `backend/app/tests/unit/test_writer.py`, `backend/app/tests/unit/test_gcode_mesh_cache.py`, `test/unit/mesh-file.test.ts`

**Interfaces:**

- Produces: `discType: "kuka"` → deck `Discretization: {Type: Kuka, Input Mesh File: <meshFile>, Kuka: {<disc.gcode.params>, Blocks: ...}}` (the `Gcode` model object is reused for both formats). `MeshType = 'txt' | 'e' | 'gcode' | 'kuka'`, `MESH_EXTENSIONS` gains `.src`.

- [ ] **Step 1: Write the failing tests**

```python
# test_writer.py
def test_kuka_discretization_written_as_kuka_block(model_data_factory):
    data = model_data_factory(discType="kuka", meshFile="part.src", gcode_params={"Sampling": 2.0, "Width": 4.0})
    disc = yaml.safe_load(write_deck(data))["PeriLab"]["Discretization"]
    assert disc["Type"] == "Kuka"
    assert disc["Input Mesh File"] == "part.src"
    assert disc["Kuka"] == {"Sampling": 2.0, "Width": 4.0}
    assert "Gcode" not in disc

# test_gcode_mesh_cache.py
def test_kuka_mesh_is_cached_and_dropped_like_gcode(tmp_path):
    # same flow as the existing G-code tests with Type: Kuka, Input Mesh File: part.src, section "Kuka"
    ...  # mirror the existing gcode test's assertions: part.txt kept with key, dropped when part.src changes
```

```ts
// mesh-file.test.ts
it('recognizes KUKA programs', () => {
  expect(meshTypeFromFilename('Part.SRC')).toBe('kuka');
  expect(MESH_EXTENSIONS.split(',')).toContain('.src');
});
```

Plus an upload test (`test_mesh_source.py` or a new one): uploading `part.src` with KRL content (`DEF part()\nLIN {X 0,Y 0,Z 0}\nEND`) returns 200.
(Use the existing helpers/fixtures of those test files for `model_data_factory` / `write_deck`; name them after what's there.)

- [ ] **Step 2: Run, expect FAIL**

Run: `env -C backend/app env PYTHONPATH=/home/jt/PeriHub python3 -m pytest tests/unit/test_writer.py tests/unit/test_gcode_mesh_cache.py -q` and `npm run test:unit -- mesh-file`

- [ ] **Step 3: Implement**: `MESH_TYPES["kuka"] = ("Kuka", ".src")`; write the section under `"Kuka"` when `discType == "kuka"`, `"Gcode"` when `"gcode"`. `gcode_mesh_cache`: accept `Type in {"Gcode", "Kuka"}` with suffix `.gcode` / `.src`, read settings from the matching section, `_mesh_name` strips either suffix. Upload: allow any `text/*` MIME for names ending in `.src`.

- [ ] **Step 4: Run, expect PASS**

---

### Task 2: AM license gate and public flag

**Files:**

- Create: `backend/app/ee/am.py` (router skeleton, `FEATURE = "am_workflow"`, `HDT_FIELDS`, `REPORT_GLOBS`)
- Modify: `backend/app/main.py:12-13,180` (import + `include_router`), `backend/app/routers/config.py:45-66` (`"am_enabled": has_feature("am_workflow")`), `backend/app/support/entitlements.py:9-11` (docstring list)
- Modify: `src/lib/config.ts` (`am_enabled` → `publicConfig.amEnabled`, default `false`)
- Test: `backend/app/tests/unit/test_am.py`

**Interfaces:**

- Produces: `router = APIRouter(prefix="/am", tags=["AM Methods"], dependencies=[Depends(_licensed), Depends(require_non_guest)])` in `ee/am.py`; later tasks add endpoints to it. `GET /config/public` → `am_enabled: bool`.

- [ ] **Step 1: Write the failing tests** (`test_am.py`, reuse the client/user fixtures of `test_cluster.py`)

```python
def test_am_routes_need_the_license(client, member_headers, monkeypatch):
    monkeypatch.setattr(am, "require_feature", lambda f: (_ for _ in ()).throw(HTTPException(402)))
    assert client.post("/am/inspect", headers=member_headers, json={}).status_code == 402

def test_am_routes_refuse_guests(client, guest_headers):
    assert client.post("/am/inspect", headers=guest_headers, json={}).status_code == 403

def test_public_config_advertises_am(client, monkeypatch):
    monkeypatch.setattr(config, "has_feature", lambda f: f == "am_workflow")
    assert client.get("/config/public").json()["am_enabled"] is True
```

- [ ] **Step 2: Run, expect FAIL** — Step 3: implement — Step 4: run, expect PASS (the 402/403 tests need the `/am/inspect` route from Task 3; add a placeholder endpoint now or run them after Task 3).

---

### Task 3: `/am/inspect` with recommendation

**Files:**

- Modify: `backend/app/support/perilab_api_client.py` (new method after `version`)
- Modify: `backend/app/ee/am.py`
- Test: `backend/app/tests/unit/test_am.py`, `backend/app/tests/unit/test_perilab_api_client.py`

**Interfaces:**

- Consumes: PeriLab `POST /inspect` (PeriLab plan Task 4).
- Produces:
  - `PeriLabApiClient.inspect(program_path: str, program_type: str) -> dict | None` — `None` when PeriLab answers 404 (no endpoint).
  - `recommend(info: dict, max_nodes: int, nw: int = 1, nh: int = 1) -> Recommendation` (pure).
  - `class Recommendation(BaseModel): sampling: float; width: float; height: float; horizon: float; final_time: float; output_steps: int; width_guessed: bool; capped: bool; expected_nodes: int`
  - `class InspectResult(BaseModel): info: dict; recommendation: Recommendation`
  - `POST /am/inspect` (operation_id `inspect_toolpath`), body `{model_name, model_folder_name, file_name}` (the program was uploaded with the existing `upload_files`; type from the suffix: `.gcode` → `Gcode`, `.src` → `Kuka`) → `InspectResult`. `max_nodes` from `support.globals.max_nodes`.

- [ ] **Step 1: Write the failing tests**

```python
INFO = {"layer_heights": {"dominant": 0.2, "min": 0.2, "max": 0.2}, "strand_width_hint": 0.45,
        "path_length": 1000.0, "print_time": 600.0, "layer_count": 10, "bbox": {}, "paths": []}

def test_recommend_uses_program_values():
    r = am.recommend(INFO, max_nodes=100_000)
    assert (r.height, r.width, r.sampling) == (0.2, 0.45, 0.225)
    assert r.horizon == pytest.approx(3 * 0.45)
    assert r.final_time == pytest.approx(660.0)
    assert r.output_steps == 100 and not r.width_guessed and not r.capped

def test_recommend_guesses_width_and_caps_nodes():
    r = am.recommend({**INFO, "strand_width_hint": None}, max_nodes=1000)
    assert r.width == pytest.approx(0.3) and r.width_guessed
    assert r.sampling == pytest.approx(1.0) and r.capped and r.expected_nodes <= 1000

def test_recommend_refuses_empty_program():
    with pytest.raises(HTTPException) as e:
        am.recommend({**INFO, "path_length": 0.0}, max_nodes=1000)
    assert e.value.status_code == 422

def test_inspect_without_perilab_endpoint_says_which_version(client, member_headers, uploaded_gcode, monkeypatch):
    monkeypatch.setattr(PeriLabApiClient, "inspect", lambda self, p, t: None)
    response = client.post("/am/inspect", headers=member_headers, json=uploaded_gcode)
    assert response.status_code == 502 and "/inspect" in response.json()["detail"]
```

and in `test_perilab_api_client.py`: `inspect` posts multipart `program` + `type` to `/inspect` and returns the JSON; returns `None` on 404 (mock `requests.request` like the existing tests).

- [ ] **Step 2: Run, expect FAIL** — Step 3: implement — Step 4: run, expect PASS

---

### Task 4: Results range filter and node history (core)

**Files:**

- Modify: `backend/app/routers/results.py` (`get_data` ~l.313-412; new endpoint after it)
- Test: `backend/app/tests/unit/test_results_am.py` (new; monkeypatch `exodusreader.read_timestep` / `get_number_of_steps` and `_result_folder`)

**Interfaces:**

- Produces:
  - `GET /results/points` gains `range_variable: str = ""`, `range_min: Optional[float] = None`, `range_max: Optional[float] = None`: keeps points with `range_min <= value <= range_max` (either bound optional), applied together with `filter`.
  - `GET /results/node-history` (operation_id `get_node_history`), params `model_name, model_folder_name, output, variable, x, y, z, run_id` → `NodeHistory(BaseModel): node: int; position: list[float]; times: list[float]; values: list[float]` — node nearest to (x, y, z) in undeformed coordinates, its `variable` at every step (magnitude for vectors, like `point_values`).

- [ ] **Step 1: Write the failing tests**: range filter keeps only `Layer` 2..3 of a 4-layer fake frame; range with no match → 404 "All nodes are filtered out"; node-history picks the nearest node and returns one value per step with matching times.
- [ ] **Step 2: Run, expect FAIL** — Step 3: implement (reuse `point_values`, `displaced_points`; nearest node by `np.argmin` of squared distance) — Step 4: run, expect PASS

---

### Task 5: `/am/report`

**Files:**

- Modify: `backend/app/ee/am.py`
- Test: `backend/app/tests/unit/test_am.py`

**Interfaces:**

- Consumes: `_result_folder` from `routers/results.py` (import into `ee/am.py` is ee → core, allowed).
- Produces:
  - `summarize_layers(layer: np.ndarray, source_line: np.ndarray | None, critical: np.ndarray, exceedance: np.ndarray) -> AmReport` (pure).
  - `class LayerStats(BaseModel): layer: int; nodes: int; flagged: int; max_exceedance: float`
  - `class LineRange(BaseModel): layer: int; first_line: int; last_line: int; nodes: int; max_exceedance: float`
  - `class AmReport(BaseModel): layers: list[LayerStats]; ranges: list[LineRange]; total_nodes: int; flagged_nodes: int; files: list[str]` — `files`: result files matching `REPORT_GLOBS` (hot spot report, corrected program), downloadable via `get_perihub_result_file`.
  - `GET /am/report` (operation_id `get_am_report`), params `model_name, model_folder_name, output, run_id` → `AmReport` from the last step of the Exodus output. Fields missing (no HDT fields / no `Source_Line`) → empty lists, not an error.
- Line ranges: flagged nodes grouped by layer, sorted by `Source_Line`, split where consecutive line numbers differ by more than 1; sorted by `max_exceedance` descending.

- [ ] **Step 1: Write the failing test**

```python
def test_summarize_layers_groups_flagged_lines():
    layer = np.array([1, 1, 1, 2, 2, 2])
    line = np.array([10, 11, 30, 40, 41, 42])
    critical = np.array([1, 1, 1, 0, 1, 1])
    exceed = np.array([2.0, 5.0, 1.0, 0.0, 3.0, 4.0])
    report = am.summarize_layers(layer, line, critical, exceed)
    assert [(s.layer, s.nodes, s.flagged) for s in report.layers] == [(1, 3, 3), (2, 3, 2)]
    assert [(r.layer, r.first_line, r.last_line) for r in report.ranges] == [(1, 10, 11), (2, 41, 42), (1, 30, 30)]
    assert report.flagged_nodes == 5
```

- [ ] **Step 2: Run, expect FAIL** — Step 3: implement — Step 4: run, expect PASS
- [ ] **Step 5: Regenerate the client**: backend on :8000 (`backend/dev.sh`), then `npm run client`; `npm run check` passes.

---

### Task 6: AM material presets

**Files:**

- Create: `backend/alembic/versions/0002_am_material_presets.py`
- Modify: `src/lib/utils/material-library.ts` (`fromLibrary` drops `am`), create `src/lib/utils/am-deck.ts` (`applyPreset`)
- Test: `backend/app/tests/unit/test_library.py` (migration data visible as public), `test/unit/material-library.test.ts`, `test/unit/am-deck.test.ts`

**Interfaces:**

- Produces: public `Material` rows tagged `["am"]`, `source = "PeriHub built-in"`, owned by a system user the migration creates (`email "system@perihub.local"`, no password, role `viewer`; fill the other non-nullable `User` columns from `db/models.py`). `properties` = a library Material (`{name, params: {}}`) plus `am: {block: {...}, thermal: {...}, additive: {...}}` — PeriLab keys verbatim. Seed PLA exactly from PeriLab's `test/fullscale_tests/test_Additive/additive_gcode.yaml` (block: `Density 1.31e-9`, `Specific Heat Capacity 1800.0e+6`; thermal: `Thermal Model "Thermal Flow+Heat Transfer"`, `Type "Bond based"`, `Thermal Conductivity 0.12`, `Bed Temperature 298.15`, `Bed Thermal Conductivity 1.2`, `Environmental Temperature 298.15`, `Heat Transfer Coefficient 15.0e-3`; additive: `Print Temperature 653.15`) plus `Heat Deflection Temperature` and two more polymers (PETG, ABS) with literature values in the same unit system (mm, s, t, K).
  - `applyPreset(modelData: ModelData, item: LibraryItemOut): void` (in `am-deck.ts`) — sets `materials[0]` via `fromLibrary`, merges `am.block` into every block's `params`, `am.thermal` into `thermal[0].params`, `am.additive` into `additive[0].params` (keeps the user's `Additive Model` choice).
  - Downgrade deletes the seeded rows and the system user.

- [ ] **Step 1: Write the failing tests**: `fromLibrary` of an item whose properties carry `am` returns a Material without `am`; `applyPreset` fills block/thermal/additive params and leaves `Additive Model` untouched; `test_library`: after `alembic upgrade head` on the test DB, listing materials as a member returns the three `am` presets.
- [ ] **Step 2: Run, expect FAIL** — Step 3: implement — Step 4: run, expect PASS (`env -C backend alembic upgrade head` against the dev DB as well).

---

### Task 7: modelStore workspaces

**Files:**

- Modify: `src/lib/stores/model-store.svelte.ts`
- Test: `test/e2e/am.spec.ts` (created here, extended in Task 9)

**Interfaces:**

- Produces: `modelStore.workspace: '' | 'am'` (default `''`); localStorage keys are `` `${workspace ? workspace + ':' : ''}modelData` `` (same for `modelParams`, `selectedModel`, `modelDataFile`, `modelParamsFile`) — so `/perihub`'s keys are unchanged. `modelStore.useWorkspace(name: '' | 'am'): void` (loads that workspace's saved state, or the default model; persistence effects write to the new keys from then on). `modelStore.copyTo(name: '' | 'am'): void` (writes the current state under the other workspace's keys).

- [ ] **Step 1: Write the failing e2e test**: edit a field on `/perihub`, open `/am` (license mocked on, see Task 9 for the route mock), change a field there, go back to `/perihub` → the first edit is still there and the `/am` change isn't.
- [ ] **Step 2: Run, expect FAIL** (`npx playwright test test/e2e/am.spec.ts`) — Step 3: implement — Step 4: run, expect PASS (with Task 9 in place).

---

### Task 8: Shared workspace shell and `ExpansionComp` groups

**Files:**

- Create: `src/lib/components/layout/WorkspaceShell.svelte` (the whole desktop/mobile layout of `src/routes/perihub/+page.svelte:22-155,241-420`, incl. splitters and their localStorage keys)
- Create: `src/lib/components/panel-groups.ts` (`PanelSection`, `PanelGroup`, `PANEL_GROUPS` moved out of `ExpansionComp.svelte:42-216`, plus `AM_PANEL_GROUPS`)
- Modify: `src/lib/components/ExpansionComp.svelte`, `src/routes/perihub/+page.svelte`

**Interfaces:**

- Produces: `<WorkspaceShell setupActions={Snippet} groups={PanelGroup[]} />` — renders `setupActions` where `ModelActions` was and `<ExpansionComp {groups} />` below it; ViewActions/ViewComp/TextActions/TextComp unchanged. `/perihub/+page.svelte` = tutorial code + `<WorkspaceShell setupActions={modelActions} groups={PANEL_GROUPS} />`. `ExpansionComp` prop `groups: PanelGroup[] = PANEL_GROUPS`. `AM_PANEL_GROUPS`: one group "AM" with the existing `discretization`, `material`, `thermal`, `additive` sections, one group "Simulation" with `output`, `solver`.

- [ ] **Step 1: Verify the refactor keeps `/perihub` identical**: `npm run check`, `npm run lint`, `npx playwright test` (all existing e2e) pass; open `/perihub` in dev, compare layout, splitters and mobile tabs with before.

---

### Task 9: `/am` page

**Files:**

- Create: `src/routes/am/+page.svelte`, `src/lib/components/actions/AmActions.svelte` (step header), `src/lib/components/views/ToolpathView.svelte` (KUKA polyline preview)
- Modify: `src/lib/utils/am-deck.ts` (`amModelData`, `applyRecommendation`), `src/lib/components/views/ModelView.svelte:15-17,65` (KUKA → `ToolpathView`), `src/lib/components/layout/Header.svelte` (nav entry when `publicConfig.amEnabled` and not guest)
- Test: `test/unit/am-deck.test.ts`, `test/e2e/am.spec.ts`

**Interfaces:**

- Consumes: `inspectToolpath`, `getAmReport` (generated client), `applyPreset` (Task 6), `modelStore.useWorkspace` / `copyTo` (Task 7), `WorkspaceShell` + `AM_PANEL_GROUPS` (Task 8), existing upload service and the same generate/run calls `ModelActions` / `ViewActions` make.
- Produces:
  - `amModelData(base: ModelData, process: 'Simple' | 'Goldak'): ModelData` — `meshSource 'upload'`, one block (`Thermal Model`, `Additive Model` set to the entry names), one thermal entry, one additive entry with `Additive Model: process`, solver params `Additive Models: true`, `Thermal Models: true`, `Material Models: false`, one Exodus output with `Temperature`, `Active`, `Layer`, `Source_Line` and the `HDT_FIELDS`.
  - `applyRecommendation(modelData: ModelData, r: Recommendation): void` — `discretization.gcode.params` `Sampling`/`Width`/`Height`, every block's `Horizon`, solver `Final Time`, output `Number of Output Steps`.
  - `AmActions`: drop zone (`accept=".gcode,.src"`) → upload → set `discType`/`meshFile` → `/am/inspect` → `applyRecommendation` + hint ("recommended", "width guessed", "capped to N nodes") → preview; process select (Simple / Goldak) → `amModelData`; preset select (library materials tagged `am`) → `applyPreset`; buttons Generate mesh, Run (existing calls); "Open in full editor" → `copyTo('')` (confirm if the `/perihub` model isn't the default) → `goto('/perihub')`. On mount: `useWorkspace('am')`; on destroy: `useWorkspace('')`.
  - `/am`: redirect to `/perihub` unless `publicConfig.amEnabled` and not guest; otherwise `<WorkspaceShell setupActions={amActions} groups={AM_PANEL_GROUPS} />`.

- [ ] **Step 1: Write the failing unit tests** (`am-deck.test.ts`): `amModelData(default, 'Goldak')` has the additive entry `Additive Model: 'Goldak'`, block references both entries, output contains `Layer` and `Source_Line`; `applyRecommendation` writes the five values where listed.
- [ ] **Step 2: Write the failing e2e test**: with `/config/public` mocked to `am_enabled: true` and `/am/inspect` mocked, dropping `test/e2e/fixtures/small.gcode` shows the toolpath preview and the recommended Sampling in the Discretization panel; with `am_enabled: false`, `/am` redirects to `/perihub` and the nav has no AM entry.
- [ ] **Step 3: Run, expect FAIL** — Step 4: implement — Step 5: run unit + e2e, expect PASS; `npm run check`, `npm run lint`.

---

### Task 10: Results view additions

**Files:**

- Modify: `src/lib/components/views/ResultsView.svelte` (params ~l.45-56, `loadFrame` ~l.115-145, controls), `src/lib/components/views/ResultsScene.svelte` (point pick)
- Create: `src/lib/components/views/AmResultsPanel.svelte` (per-layer chart, hot spot / line-range table, probe chart, file downloads), `src/lib/utils/am-report.ts` (pure helpers)
- Test: `test/unit/am-report.test.ts`, `test/e2e/am.spec.ts`

**Interfaces:**

- Consumes: `/results/points` range params and `/results/node-history` (Task 4), `/am/report` (Task 5), `SeriesLineChart`, `CodeBlock`, `get_perihub_result_file`.
- Produces:
  - `ResultsView` state `layerMode: 'off' | 'upTo' | 'only'`, `layer: number`; when `variableOptions` includes `Layer`: a slider (1..max layer) → `range_variable: 'Layer'`, `range_min` (`only`) / `range_max`. Toggle "critical only" when `HDT Critical` is a variable → `filter: 'HDT Critical'`. Playback is the existing one (additive runs already filter on `Temperature`) and keeps the layer range. All of this hidden when `Layer` isn't a variable.
  - `ResultsScene` prop `onpick?: (position: [number, number, number]) => void` (raycast on the points).
  - `AmResultsPanel` (rendered by `ResultsView` only when `publicConfig.amEnabled` and `Layer` exists): per-layer chart of `flagged / nodes` and `max_exceedance` (click → slider to that layer, mode `only`); line-range table (click → `range_variable: 'Source_Line'`, `range_min/max` = the range, and the program source around it in `CodeBlock`, read via the existing model-folder file download); node probe chart from `onpick` (temperature over time with the HDT value of `additive[0].params` as a reference line); download links for `report.files`.
  - `layerSeries(report: AmReport): { layer: number[]; flaggedPct: number[]; maxExceedance: number[] }` and `sourceWindow(lines: string[], first: number, last: number, context = 5): { start: number; text: string }` in `am-report.ts`.

- [ ] **Step 1: Write the failing unit tests** for `layerSeries` (percentages, empty report → empty arrays) and `sourceWindow` (clamps at file start/end, 1-based numbers).
- [ ] **Step 2: Write the failing e2e test** with mocked frames: a frame whose `variables` include `Layer` shows the slider and the panel; one without shows neither (`/perihub` unchanged).
- [ ] **Step 3: Run, expect FAIL** — Step 4: implement — Step 5: run, expect PASS; `npm run check`, `npm run lint`.

---

### Task 11: Pin PeriLab, confirm field names, end-to-end check

**Files:**

- Modify: the PeriLab image tag in `docker-compose*.yml` / stack files (currently `perihub/perilab:3.0.0`), the version in `/am/inspect`'s 502 message, `ee/am.py` `HDT_FIELDS` / `REPORT_GLOBS` if the real names differ, `CHANGELOG`.

- [ ] **Step 1:** `docker compose up perihub_db perilab -d` with the new PeriLab image and a license; `backend/dev.sh`; `npm run dev`.
- [ ] **Step 2:** On `/am`: drop PeriLab's `Zugstab_small.gcode`, check recommendations, pick PLA, Simple with HDT + bands, Generate, Run. Then Goldak. Confirm: layer slider, critical toggle, per-layer chart, line ranges jump to the right G-code lines, node probe, report files download.
- [ ] **Step 3:** Fix `HDT_FIELDS` / `REPORT_GLOBS` to the names the run produced; rerun `env -C backend/app env PYTHONPATH=/home/jt/PeriHub python3 -m pytest tests -q`, `npm run test:unit`, `npx playwright test`, `pre-commit run --all-files`.
