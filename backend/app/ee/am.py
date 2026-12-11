"""Backend of the AM (additive manufacturing) page: toolpath inspection and the HDT report (enterprise,
"additive" license feature).

Why: the AM workflow turns a G-code toolpath into a PeriLab thermal run and reads the hot-spot report back. It is a
licensed feature, and guests are refused because every AM run needs a PeriLab license, which anonymous accounts
don't have. Phase 1 - later endpoints are added to `router`.
"""

import fnmatch
import math
import os

import numpy as np
from exodusreader import exodusreader
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel

from ..routers.results import _result_folder
from ..support.entitlements import require_feature
from ..support.file_handler import FileHandler, safe_segment
from ..support.globals import max_nodes
from ..support.guest import require_non_guest, user_folder
from ..support.solver_backend import get_solver_backend

FEATURE = "additive"
MIN_PERILAB = "3.1.0"  # first PeriLab with POST /inspect; confirmed when PeriLab releases (Task 11)
PROGRAM_TYPES = {".gcode": "Gcode", ".src": "Kuka"}
HDT_FIELDS = ("HDT Exceedance", "HDT Critical", "HDT Duration")  # confirmed with PeriLab nightly d7798444f
# G-code alternates printing (G1) and travel (G0) lines, so flagged lines come as 198, 200, 202...: merge small gaps.
LINE_GAP = 3
REPORT_GLOBS = ("*hot*spot*", "*corrected*")  # placeholder, to be confirmed


def _licensed() -> None:
    require_feature(FEATURE)


router = APIRouter(prefix="/am", tags=["AM Methods"], dependencies=[Depends(_licensed), Depends(require_non_guest)])


class Recommendation(BaseModel):
    sampling: float
    width: float
    height: float
    horizon: float
    final_time: float
    output_steps: int
    width_guessed: bool
    capped: bool
    expected_nodes: int
    fixed_dt: float


class InspectResult(BaseModel):
    info: dict
    recommendation: Recommendation


class InspectRequest(BaseModel):
    model_name: str
    model_folder_name: str = "Default"
    file_name: str


def recommend(info: dict, max_nodes: int, nw: int = 1, nh: int = 1) -> Recommendation:
    """Mesh/run settings for a toolpath summary from PeriLab's /inspect (rules fixed by the AM spec)."""
    path_length = info["path_length"]
    if not path_length or path_length <= 0:
        raise HTTPException(422, "No printed paths found - check Start/Stop commands")
    height = (info.get("layer_heights") or {}).get("dominant")
    if not height or height <= 0:
        raise HTTPException(422, "No layer height found in the program")
    if not info.get("print_time") or info["print_time"] <= 0:
        raise HTTPException(422, "No print time found in the program - check Start/Stop commands")
    hint = info.get("strand_width_hint")
    width = hint or 1.5 * height
    sampling = width / 2
    capped = path_length * nw * nh / max_nodes > sampling
    if capped:
        sampling = path_length * nw * nh / max_nodes
    final_time = 1.1 * info["print_time"]
    fixed_dt = info["print_time"] * sampling / path_length  # time to print one node: one node per step
    return Recommendation(
        sampling=sampling,
        width=width,
        height=height,
        horizon=3 * max(sampling, width / nw, height / nh),
        final_time=final_time,
        fixed_dt=fixed_dt,
        output_steps=min(100, math.ceil(final_time / fixed_dt)),
        width_guessed=not hint,
        capped=capped,
        expected_nodes=round(path_length / sampling * nw * nh),
    )


class LayerStats(BaseModel):
    layer: int
    nodes: int
    flagged: int
    max_exceedance: float


class LineRange(BaseModel):
    layer: int
    first_line: int
    last_line: int
    nodes: int
    max_exceedance: float


class AmReport(BaseModel):
    layers: list[LayerStats]
    ranges: list[LineRange]
    total_nodes: int
    flagged_nodes: int
    files: list[str]  # hot spot report / corrected program in the result folder


def summarize_layers(
    layer: np.ndarray, source_line: np.ndarray | None, critical: np.ndarray, exceedance: np.ndarray
) -> AmReport:
    """Per-layer hot spot counts and the program line ranges behind flagged nodes (worst first)."""
    # NaN (unset field) must not become a fake layer: drop those nodes from the layer statistics.
    total = len(layer)
    valid = np.isfinite(layer)
    if source_line is not None:
        valid &= np.isfinite(source_line)
    layer = np.rint(layer[valid]).astype(int)
    if source_line is not None:
        source_line = source_line[valid]
    critical, exceedance = critical[valid], exceedance[valid]
    flagged = critical > 0
    layers, ranges = [], []
    for value in np.unique(layer):
        in_layer = layer == value
        hot = in_layer & flagged
        layers.append(
            LayerStats(
                layer=int(value),
                nodes=int(in_layer.sum()),
                flagged=int(hot.sum()),
                max_exceedance=float(exceedance[hot].max()) if hot.any() else 0.0,
            )
        )
        if source_line is None or not hot.any():
            continue
        lines = np.rint(source_line[hot]).astype(int)
        exceed = exceedance[hot]
        order = np.argsort(lines, kind="stable")
        lines, exceed = lines[order], exceed[order]
        for group in np.split(np.arange(len(lines)), np.flatnonzero(np.diff(lines) > LINE_GAP) + 1):
            ranges.append(
                LineRange(
                    layer=int(value),
                    first_line=int(lines[group[0]]),
                    last_line=int(lines[group[-1]]),
                    nodes=len(group),
                    max_exceedance=float(exceed[group].max()),
                )
            )
    ranges.sort(key=lambda r: -r.max_exceedance)
    return AmReport(layers=layers, ranges=ranges, total_nodes=total, flagged_nodes=int(flagged.sum()), files=[])


@router.get("/report", operation_id="get_am_report")
def get_am_report(
    model_name: str, output: str, request: Request, model_folder_name: str = "Default", run_id: str | None = None
) -> AmReport:
    """Hot spot summary of a run's last Exodus step; empty when the run has no layer/HDT fields."""
    model_name = safe_segment(model_name)
    folder = _result_folder(request, model_name, model_folder_name, run_id)
    path = os.path.join(folder, f"{model_name}_{safe_segment(output)}.e")
    if not os.path.isfile(path):
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{os.path.basename(path)} not found")
    points, data = exodusreader.read_timestep(path, exodusreader.get_number_of_steps(path))[:2]
    exceedance, critical = data.get(HDT_FIELDS[0]), data.get(HDT_FIELDS[1])
    if "Layer" not in data or exceedance is None or critical is None:
        report = AmReport(layers=[], ranges=[], total_nodes=len(points), flagged_nodes=0, files=[])
    else:
        report = summarize_layers(data["Layer"], data.get("Source_Line"), critical, exceedance)
    report.files = sorted(f for f in os.listdir(folder) if any(fnmatch.fnmatch(f.lower(), g) for g in REPORT_GLOBS))
    return report


@router.post("/inspect", operation_id="inspect_toolpath")
def inspect_toolpath(body: InspectRequest, request: Request) -> InspectResult:
    """Summarize an uploaded G-code/KUKA program via PeriLab and recommend mesh settings for it."""
    program_type = PROGRAM_TYPES.get(os.path.splitext(body.file_name)[1].lower())
    if program_type is None:
        raise HTTPException(422, "Unsupported program type - expected .gcode or .src")
    folder = FileHandler.get_local_model_folder_path(user_folder(request), body.model_name, body.model_folder_name)
    path = os.path.join(folder, safe_segment(body.file_name))
    if not os.path.isfile(path):
        raise HTTPException(404, f"{body.file_name} not found")
    client = get_solver_backend().client()
    info = client.inspect(path, program_type)
    if info is None:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            f"PeriLab {client.version()} has no /inspect - AM needs PeriLab >= {MIN_PERILAB}",
        )
    return InspectResult(info=info, recommendation=recommend(info, max_nodes))
