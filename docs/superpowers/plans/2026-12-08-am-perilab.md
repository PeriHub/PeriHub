# AM workflow — PeriLab part Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give PeriHub's new AM page what it needs from PeriLab: a toolpath inspection (`PeriLab --inspect`, API `POST /inspect`), a `Source_Line` mesh column, and `Layer` / `Source_Line` in the Exodus output.

**Architecture:** `inspect_toolpath` reuses the G-code importer's parser (`parseFile` + callbacks in `Gcode_Mesh.jl`) without meshing and returns facts about the program; the licensed Kuka importer implements the same function. A CLI flag prints it as JSON (like `--json_schema`), and the HTTP API wraps the CLI in a scratch folder (like `/validate`). `Source_Line` is one more column of the shared mesh DataFrame (`new_pd_mesh` / `deposit_mesh_points!`, also used by the Kuka importer); extra mesh columns already become node fields of the same name (`mesh_data.jl: check_mesh_elements` / `distribution_to_cores`).

**Tech Stack:** Julia (PeriLab.jl), Python/FastAPI (`app/main.py`), Test.jl.

**Spec:** `PeriHub/docs/superpowers/specs/2026-12-08-am-workflow-design.md` (section "1. PeriLab changes"). The consumer is PeriHub's `POST /am/inspect` (PeriHub plan `2026-12-08-am-perihub.md`, Task 3) — the JSON keys below are the contract; don't rename them.

## Global Constraints

- PeriHub only calls `/inspect` and reads `Layer` / `Source_Line` from Exodus; nothing else in PeriLab's behaviour may change.
- `Kuka` stays licensed: `--inspect --type Kuka` loads the licensed MeshImport module exactly like meshing does and fails with the same license error without it.
- Line numbers are 1-based line numbers of the program file as the user sees it in an editor.
- Release as a new PeriLab version; PeriHub pins `perihub/perilab:<version>` afterwards.

## Review Focus

- Program without any extruding move (only travel, or wrong Start/Stop commands) → `--inspect` returns `layer_count: 0`, `path_length: 0.0`, empty `paths`, exit code 0 — not an abort. (Task 2 test.)
- Very large programs (millions of lines) → `paths` stays small: decimated to at most 20 000 points in total. (Task 2 test.)
- G-code without slicer `;WIDTH:` comments → `strand_width_hint: null`, never a guess. (Task 2 test.)
- Upload with a path in the filename (`../x.gcode`) → API refuses with 400 (reuse `_safe_relative_path`). (Task 4 step.)
- `--inspect` on a file that isn't a toolpath at all (binary / YAML) → non-zero exit, API answers 400 with PeriLab's error text, no 500. (Task 4 step.)

---

### Task 1: `Source_Line` mesh column

**Files:**

- Modify: `src/IO/Mesh_Import/Gcode_Mesh.jl` (`parseFile` ~l.111, `deposit_mesh_points!` ~l.452, `new_pd_mesh` ~l.826)
- Test: `test/unit_tests/IO/ut_gcode_mesh.jl`
- Licensed Kuka importer (separate repo): set `dataobject["line"]` per program line before its motion callbacks.

**Interfaces:**

- Produces: mesh DataFrame column `Source_Line::Int64` (after `Layer`), written to the `.txt` mesh header by `save_mesh` (header comes from the column names already) → node field `"Source_Line"`.

- [ ] **Step 1: Write the failing test** (append to `ut_gcode_mesh.jl`, uses the file's `gcode_mesh` helper)

```julia
@testset "ut_gcode_source_line" begin
    # line 1 travel, line 2 prints along x, line 3 along y
    df = gcode_mesh(["G0 X0 Y0 Z0.2 F600", "G1 X3 Y0 E1", "G1 X3 Y3 E2"])
    @test "Source_Line" in names(df)
    @test all(==(2), df.Source_Line[df.y .< 1e-9])
    @test all(==(3), df.Source_Line[df.y .> 0.5])
    # comment lines count: the move after them keeps its real line number
    df = gcode_mesh(["; header", "G0 X0 Y0 Z0.2 F600", "G1 X3 Y0 E1"])
    @test all(==(3), df.Source_Line)
end
```

- [ ] **Step 2: Run it, expect FAIL** (`"Source_Line" in names(df)` false)

Run: `julia --project -e 'using Pkg; Pkg.test(test_args=["ut_gcode_mesh"])'` (or the project's usual single-file test invocation)

- [ ] **Step 3: Implement**

`parseFile`: store the current 1-based file line in `dataObject["line"]` before dispatching (check what index `progress_bar(0, length(lines) - 1, silent)` yields and convert so the test's numbers hold). `new_pd_mesh`: add `Source_Line = Int64[]` after `Layer`. `deposit_mesh_points!`: push `get(dataobject, "line", 0)` as the last value. Arc moves (`trace_arc!`) go through `deposit_mesh_points!`, so they're covered.

- [ ] **Step 4: Run, expect PASS** — also the existing `ut_gcode_layer` / arc tests.

---

### Task 2: `inspect_toolpath` for G-code

**Files:**

- Modify: `src/IO/Mesh_Import/Gcode_Mesh.jl` (new function, exported)
- Test: `test/unit_tests/IO/ut_gcode_mesh.jl`
- Licensed Kuka importer: same function, same keys.

**Interfaces:**

- Produces: `inspect_toolpath(path::String; start_command=nothing, stop_command=nothing, end_command=nothing)::Dict{String,Any}` with exactly these keys:
  - `"layer_heights"`: `Dict("dominant" => Float64, "min" => Float64, "max" => Float64)` — Z steps between consecutive layers of extruding moves (empty program: all `0.0`);
  - `"layer_count"`: `Int`;
  - `"strand_width_hint"`: `Float64` or `nothing` — median of slicer `;WIDTH:<value>` comments of extruding moves (PrusaSlicer/OrcaSlicer/SuperSlicer write them); `nothing` if none;
  - `"path_length"`: `Float64` — length of extruding moves only;
  - `"print_time"`: `Float64` — seconds, the same clock `advance_clock!` / Activation_Time uses (incl. dwells);
  - `"bbox"`: `Dict("min" => [x,y,z], "max" => [x,y,z])` of extruding moves;
  - `"paths"`: `Vector` of `Dict("layer" => Int, "points" => Vector{Vector{Float64}})` — polylines of extruding moves per layer, decimated so that all points together are ≤ 20 000 (drop points evenly; keep each polyline's first and last point).
- A layer starts when an extruding move's Z rises more than half the dominant Z step — same rule as `Layer` in `deposit_mesh_points!`, so `layer_count` equals `maximum(Layer)` of a mesh of the same program.

- [ ] **Step 1: Write the failing tests**

```julia
@testset "ut_gcode_inspect" begin
    file = tempname() * ".gcode"
    write(file, join(["G0 X0 Y0 Z0.2 F600", ";WIDTH:0.45", "G1 X10 Y0 E1", "G1 X10 Y10 E2",
                      "G0 X0 Y0 Z0.4", ";WIDTH:0.45", "G1 X10 Y0 E3"], "\n"))
    info = Gcode_Mesh.inspect_toolpath(file)
    @test info["layer_count"] == 2
    @test isapprox(info["layer_heights"]["dominant"], 0.2; atol = 1e-9)
    @test isapprox(info["path_length"], 30.0; atol = 1e-6)
    @test isapprox(info["strand_width_hint"], 0.45)
    @test info["bbox"]["max"] ≈ [10.0, 10.0, 0.4]
    @test isapprox(info["print_time"], maximum(gcode_mesh(readlines(file)).Activation_Time); rtol = 0.05)
    @test length(info["paths"]) == 2
    # no slicer comments -> no width guess
    write(file, "G0 X0 Y0 Z0.2 F600\nG1 X10 Y0 E1")
    @test Gcode_Mesh.inspect_toolpath(file)["strand_width_hint"] === nothing
    # only travel -> empty, no abort
    write(file, "G0 X0 Y0 Z0.2 F600\nG0 X10 Y0")
    info = Gcode_Mesh.inspect_toolpath(file)
    @test info["layer_count"] == 0 && info["path_length"] == 0.0 && isempty(info["paths"])
    # decimation cap
    write(file, join(["G0 X0 Y0 Z0.2 F600"; ["G1 X$(i % 2 * 10) Y$(i * 0.01) E$i" for i in 1:50_000]], "\n"))
    @test sum(length(p["points"]) for p in Gcode_Mesh.inspect_toolpath(file)["paths"]) <= 20_000
    rm(file)
end
```

- [ ] **Step 2: Run, expect FAIL** (`inspect_toolpath` not defined)

- [ ] **Step 3: Implement `inspect_toolpath`** reusing `parseFile`, `resolve_axis!`, `resolve_feedrate!`, `resolve_extrusion!`, `advance_clock!` with recording callbacks (G0/G1/G2/G3/G4, Start/Stop/End like `write_mesh`, and a `;WIDTH:` handler — note `parseFile` treats `;` lines as commands, so add the handler there or as a prefix match). No mesh is built. Arcs: record the chord points `trace_arc!` would visit.

- [ ] **Step 4: Run, expect PASS**

---

### Task 3: CLI flag `--inspect`

**Files:**

- Modify: `src/PeriLab.jl` (`parse_commandline` ~l.146, `main` ~l.248)
- Test: `test/unit_tests/ut_perilab.jl`

**Interfaces:**

- Consumes: `Gcode_Mesh.inspect_toolpath` (Task 2); licensed MeshImport module's `inspect_toolpath` for `Kuka`.
- Produces: `PeriLab --inspect <file> --type <Gcode|Kuka> [--start_command S] [--stop_command S] [--end_command S]` prints the Dict as one JSON line to stdout, exit 0; unknown type / unreadable file / missing license → message on stderr, exit 1. Also `PeriLab.inspect_toolpath(path, type; kwargs...)` as the testable entry.

- [ ] **Step 1: Write the failing test**

```julia
@testset "ut_inspect_cli" begin
    file = tempname() * ".gcode"
    write(file, "G0 X0 Y0 Z0.2 F600\nG1 X10 Y0 E1")
    info = PeriLab.inspect_toolpath(file, "Gcode")
    @test info["layer_count"] == 1
    @test_throws Exception PeriLab.inspect_toolpath(file, "Nope")
    io = IOBuffer(); PeriLab.print_inspect(io, file, "Gcode")
    @test JSON.parse(String(take!(io)))["path_length"] ≈ 10.0
    rm(file)
end
```

- [ ] **Step 2: Run, expect FAIL**

- [ ] **Step 3: Implement** the ArgParse options (`--inspect` String, `--type` String default `"Gcode"`, the three command options), `inspect_toolpath(path, type; kwargs...)` dispatching to Gcode_Mesh or the licensed Kuka module (load it the way `Mesh_Import.read_mesh` does, via `licensed_modules(..., "MeshImport")` + `invokelatest`), `print_inspect(io, path, type; kwargs...)`, and the early return in `main` next to `--json_schema` (before `MPI.Init()`).

- [ ] **Step 4: Run, expect PASS**

---

### Task 4: API `POST /inspect`

**Files:**

- Modify: `app/main.py` (after `/validate`; module docstring list)

**Interfaces:**

- Produces: `POST /inspect` (operation_id `inspect`), multipart: `program: UploadFile`, `type: str = Form("Gcode")` (`Gcode` | `Kuka`), optional `start_command`, `stop_command`, `end_command` forms. 200 → the JSON of Task 3. 400 → `{"detail": "<PeriLab stderr / reason>"}` for bad type, bad filename, non-zero exit; 504 on timeout (600 s).

- [ ] **Step 1: Implement** like `validate`: scratch dir under `JOBS_DIR` via `tempfile.mkdtemp(prefix="inspect_")`, write the upload with `_safe_relative_path` (ValueError → 400), `subprocess.run([PERILAB_BIN, "--inspect", str(path), "--type", type, ...], cwd=work, capture_output=True, text=True, timeout=600)` in `asyncio.to_thread`, `json.loads` of the last stdout line, `shutil.rmtree` in `finally`. Validate `type in {"Gcode", "Kuka"}` before running.

- [ ] **Step 2: Verify against a running container**

Run: `curl -s -F program=@test/fullscale_tests/test_Additive/Zugstab_small.gcode -F type=Gcode localhost:3000/inspect | python3 -m json.tool | head`
Expected: JSON with `layer_count` > 0, `print_time` > 0, `paths` non-empty.
Run: `curl -s -o /dev/null -w '%{http_code}' -F program=@README.md -F type=Gcode localhost:3000/inspect` → `400`.
Run: `curl -s -o /dev/null -w '%{http_code}' -F 'program=@README.md;filename=../x.gcode' localhost:3000/inspect` → `400`.

---

### Task 5: `Layer` and `Source_Line` in the Exodus output

**Files:**

- Test: `test/fullscale_tests/test_Additive/` (new deck `additive_gcode_layer.yaml`, copy of `additive_gcode.yaml` with `Final Time: 10`, `Number of Output Steps: 2`, Output Variables `Temperature`, `Active`, `Layer`, `Source_Line`) + its testset
- Modify (only if the test fails): whatever restricts Output Variables to known fields / drops Int64 constant fields from the Exodus writer (`src/IO/exodus_export.jl`)

**Interfaces:**

- Produces: Exodus node variables `Layer` and `Source_Line` (constant over time, written at every output step) when listed under Output Variables. PeriHub reads them through `exodusreader.read_timestep` like any other point variable.

- [ ] **Step 1: Write the test**: run the deck, open the `.e` file, assert node variables `Layer` and `Source_Line` exist, `maximum(Layer) >= 1`, every `Source_Line > 0`.
- [ ] **Step 2: Run.** If it passes, done. If not, make constant node fields (Int64 included) selectable as Output Variables and written by the Exodus export, then rerun.

---

### Task 6: Release

- [ ] Bump `PERILAB_VERSION` / `Project.toml`, CHANGELOG entry ("`--inspect` / `POST /inspect`, `Source_Line` mesh column"), build and push the image; tell PeriHub the version (pinned image in PeriHub's `docker-compose*.yml`, minimum version in PeriHub's `/am/inspect` error text).
