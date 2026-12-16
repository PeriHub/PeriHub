import csv
import io
import json
import os
import shutil
from typing import Optional

import matplotlib
import netCDF4
import numpy as np
from exodusreader import exodusreader
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import FileResponse, JSONResponse, Response

from ..db import base as db_base
from ..db.models import JOB_QUEUED, JOB_RUNNING, JobQueueEntry
from ..support import netcdf_lock
from ..support.base_models import AnalysisRequest, NodeHistory, RunSummary
from ..support.db_auth import resolve_user
from ..support.file_handler import FileHandler, safe_segment
from ..support.globals import log, max_nodes
from ..support.guest import require_non_guest, user_folder
from ..support.job_queue import perilab_job_ids, sync_status
from ..support.model import loader
from ..support.model.model_api import AnalysisContext
from ..support.model.point_cloud import valves_to_dict
from ..support.results.summary import summarize
from ..support.solver_backend import collect_batch_results, fetch_external_results, get_solver_backend
from .jobs import _can_view_entry, _latest_entry

matplotlib.use("Agg")  # analyses render in worker threads; never an interactive backend
import matplotlib.pyplot as plt  # noqa: E402

PLOT_STYLE = os.path.join(os.path.dirname(loader.__file__), "perihub.mplstyle")

router = APIRouter(prefix="/results", tags=["Results Methods"])


def _result_folder(request: Request, model_name: str, model_folder_name: str, run_id: Optional[str]) -> str:
    """The folder holding a run's output: simulations/<perilab_job_id>/ for the local solver (shared volume), a
    downloaded copy for an external one (solver_backend.fetch_external_results). `run_id` picks the run, else the
    folder's latest run is used."""

    def not_found(detail: str):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=detail)

    if db_base.SessionLocal is None:
        raise not_found("Results need a database to find the run.")
    with db_base.SessionLocal() as db:
        identity = resolve_user(request, db)
        if identity.user is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Login required.")
        if run_id:
            entry = db.get(JobQueueEntry, run_id)
            if entry is not None and not _can_view_entry(identity, entry):
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not your run.")
        else:
            entry = _latest_entry(db, identity.user.id, model_name, model_folder_name)
        job_ids = perilab_job_ids(entry) if entry else []
        if not job_ids:
            raise not_found("No run found for this model.")
        backend = get_solver_backend(entry.solver, entry.user_id)
        if len(job_ids) > 1:
            # A batch (deviation samples): every job's output merged into one folder for the analyses.
            if not backend.shares_local_filesystem:
                sync_status(db, entry)
            finished = entry.status not in (JOB_QUEUED, JOB_RUNNING)
            variants = (entry.job_ids or "-1").split(",")
            job_folder = collect_batch_results(backend, entry.id, job_ids, variants, finished)
        elif backend.shares_local_filesystem:
            job_folder = os.path.join(FileHandler.get_local_simulation_path(), job_ids[0])
        else:
            # ponytail: a running external job is re-downloaded on every call; add per-file size/mtime checks if
            # live result views of big external runs get slow.
            sync_status(db, entry)
            finished = entry.status not in (JOB_QUEUED, JOB_RUNNING)
            job_folder = fetch_external_results(backend.client(), job_ids[0], finished)
    if not os.path.isdir(job_folder):
        raise not_found("Results can not be found, maybe they are not generated yet.")
    return job_folder


@router.post(
    "/analysis",
    operation_id="render_perihub_analysis",
    openapi_extra={"x-las-async": False},
    response_class=Response,
    responses={200: {"content": {"image/png": {}}, "description": "The analysis image"}},
    dependencies=[Depends(require_non_guest)],
)
def run_analysis(
    body: AnalysisRequest,
    model_name: str,
    analysis_id: str,
    model_folder_name: str = "Default",
    run_id: Optional[str] = None,
    request: Request = "",
):
    """Run one of the model's @analysis functions on a run's results; returns the image as PNG."""
    try:
        analyses = loader.load_analyses(model_name)
        param_list = loader.load_model(model_name).params()
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    fn = analyses.get(analysis_id)
    if fn is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"{model_name} has no analysis {analysis_id}")

    result_dir = _result_folder(request, model_name, model_folder_name, run_id)
    params = valves_to_dict(body.valves)
    params = {p.name: p.cast(params[p.name]) if p.name in params else p.default for p in param_list}
    analysis_params = {
        p.name: p.cast(body.analysis_params[p.name]) if p.name in body.analysis_params else p.default
        for p in fn.perihub_analysis["params"]
    }
    ctx = AnalysisContext(params, analysis_params, result_dir, model_name, body.data)
    try:
        # The style is read both when the axes are created and when they're drawn, so it wraps both.
        with plt.style.context(PLOT_STYLE):
            return Response(content=analysis_png(fn(ctx), result_dir), media_type="image/png")
    except Exception as e:
        log.warning("Analysis %s of %s failed: %s", analysis_id, model_name, e)
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"{type(e).__name__}: {e}")


def analysis_png(result, result_dir: str) -> bytes:
    """PNG bytes of what an @analysis function returned: a matplotlib Figure, or the path of
    an image it wrote — which must be inside the run's result folder."""
    if hasattr(result, "savefig"):
        buffer = io.BytesIO()
        result.savefig(buffer, format="png", dpi=150, bbox_inches="tight")
        plt.close(result)  # no-op for Figure(), frees pyplot figures
        return buffer.getvalue()
    if isinstance(result, (str, os.PathLike)):
        path = os.path.realpath(result if os.path.isabs(result) else os.path.join(result_dir, result))
        root = os.path.realpath(result_dir)
        if os.path.commonpath([path, root]) != root:
            raise ValueError("the analysis returned a file outside the result folder")
        if not os.path.isfile(path):
            raise ValueError(f"the analysis returned {os.path.basename(path)}, which does not exist")
        with open(path, "rb") as file:
            return file.read()
    raise ValueError(f"an analysis must return a matplotlib Figure or an image path, not {type(result).__name__}")


@router.get("/plot", operation_id="get_plot", response_model=dict[str, list[float | str]])
def get_plot(
    model_name: str = "Dogbone",
    model_folder_name: str = "Default",
    output: str = "Output1",
    deviations_enabled: bool = False,
    run_id: Optional[str] = None,
    request: Request = "",
) -> JSONResponse:
    """A run's global CSV output as `{column: values}` for the charts. With `deviations_enabled`, every deviation
    run's CSV is included and its columns are suffixed with the run's number."""
    safe_segment(output)
    resultpath = _result_folder(request, safe_segment(model_name), model_folder_name, run_id)

    matching_files = FileHandler.get_all_output_files_with_extension(
        resultpath, model_name, output, ".csv", deviations_enabled
    )

    data = {}
    first_row = True
    for file in matching_files:
        with open(file, "r", encoding="UTF-8") as csv_file:
            reader = csv.reader(csv_file)
            for row in reader:
                if first_row:
                    # Extract column names from the first row
                    column_names = row
                    for idx, column_name in enumerate(column_names):
                        if len(matching_files) > 1:
                            column_names[idx] = column_name + "_" + file.split(".")[0].split("_")[-1]
                        data[column_names[idx]] = []

                    first_row = False
                else:
                    # Populate data dictionary with values. Values come out of
                    # csv.reader as strings (e.g. "0.00", "1.000000E+02"); cast
                    # to float so the frontend receives real numbers and can
                    # compute a correct numeric axis domain instead of doing a
                    # lexicographic string comparison ("10.0" < "9.0").
                    for i, value in enumerate(row):
                        try:
                            parsed_value = float(value)
                        except ValueError:
                            log.warning(
                                "Non-numeric value %r in column %s of %s; keeping as string",
                                value,
                                column_names[i],
                                file,
                            )
                            parsed_value = value
                        data[column_names[i]].append(parsed_value)
        first_row = True
    return JSONResponse(content=data)


@router.get(
    "/summary", operation_id="get_perihub_run_summary", response_model=RunSummary, openapi_extra={"x-las-async": False}
)
def get_run_summary(run_id: str, request: Request = "") -> RunSummary:
    """Compact digest of a run's results - call this once get_perihub_run reports `results: true`. Per Exodus output:
    the last written step, its time, min/max of every point variable (vectors also as magnitude) and the global
    variables; per CSV output: final/min/max of every column; plus the analyses render_perihub_analysis can render
    and the result `files` get_perihub_result_file downloads.
    While a run is still active this reflects the output written so far (see `status`). Only available when PeriLab
    runs locally."""
    result_dir = _result_folder(request, "", "", run_id)
    with db_base.SessionLocal() as db:
        entry = db.get(JobQueueEntry, run_id)
        sync_status(db, entry)
        model_name, run_status = entry.model_name, entry.status
    outputs, csv_outputs = summarize(result_dir, model_name)
    try:
        analyses = list(loader.load_analyses(model_name))
    except LookupError:
        analyses = []
    files = sorted(name for name in os.listdir(result_dir) if os.path.isfile(os.path.join(result_dir, name)))
    return RunSummary(
        run_id=run_id, status=run_status, outputs=outputs, csv=csv_outputs, analyses=analyses, files=files
    )


@router.get(
    "/{run_id}/files/{filename}",
    operation_id="get_perihub_result_file",
    response_class=FileResponse,
    responses={
        200: {
            "content": {"application/octet-stream": {"schema": {"type": "string", "format": "binary"}}},
            "description": "The file's bytes",
        }
    },
    openapi_extra={"x-las-async": False},
)
def get_result_file(run_id: str, filename: str, request: Request = ""):
    """Download one result file of a run, e.g. its Exodus output `Dogbone_Output1.e`, as raw bytes. `filename` is
    one of get_perihub_run_summary's `files` (with its extension). 404 if the run has no such file (yet)."""
    path = os.path.join(_result_folder(request, "", "", run_id), safe_segment(filename))
    if not os.path.isfile(path):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"The run has no result file {filename}")
    return FileResponse(path, media_type="application/octet-stream", filename=filename)


@router.get("/download", operation_id="get_results")
def get_results(
    model_name: str = "Dogbone",
    model_folder_name: str = "Default",
    output: str = "Output1",
    all_data: bool = False,
    run_id: Optional[str] = None,
    request: Request = "",
):
    """Download a run's results: the Exodus `.e` file, or with `all_data` (or when there is none) the whole result
    folder as a zip."""
    username = user_folder(request)

    resultpath = FileHandler.get_local_model_path(username, model_name)
    zip_file = os.path.join(resultpath, model_name + "_" + safe_segment(model_folder_name))
    result_folder = _result_folder(request, model_name, model_folder_name, run_id)

    # check if folder contains only one .e file
    if not all_data:
        for file in os.listdir(result_folder):
            if file.endswith(".e"):
                return FileResponse(os.path.join(result_folder, file))

    try:
        shutil.make_archive(zip_file, "zip", result_folder)

        response = FileResponse(
            zip_file + ".zip",
            media_type="application/x-zip-compressed",
        )
        response.headers["Content-Disposition"] = (
            "attachment; filename=" + model_name + "_" + model_folder_name + ".zip"
        )
        return response
    except IOError:
        log.error("%s results can not be found", model_name)
        return model_name + " results can not be found"


def displaced_points(points, point_data, displ_factor):
    """Result points moved by `displ_factor` times the displacements (z only when the output has Displacementsz)."""
    if "Displacementsx" not in point_data or "Displacementsy" not in point_data:
        return points[:, 0], points[:, 1], points[:, 2]
    x = points[:, 0] + displ_factor * point_data["Displacementsx"]
    y = points[:, 1] + displ_factor * point_data["Displacementsy"]
    if "Displacementsz" in point_data:
        return x, y, points[:, 2] + displ_factor * point_data["Displacementsz"]
    return x, y, np.zeros_like(x)


def point_values(variable, magnitude, point_data, count):
    """Values of `variable` per point; `magnitude` is the length of its x, y(, z) vector. Zero where it's missing."""
    if magnitude:
        return np.linalg.norm([point_data[variable + a] for a in "xyz" if variable + a in point_data], axis=0)
    return point_data.get(variable, np.zeros(count))


def encode_frame(nodes, values, header: dict) -> bytes:
    """Binary frame for the results view: uint32 LE header length, JSON header (space-padded to a multiple of 4 so
    the float arrays stay aligned), then float32 LE `nodes` (xyz per point) and `values` (one per point). About a
    fifth of the JSON size and parsed for free by the browser (Float32Array views on the buffer)."""
    head = json.dumps({**header, "count": len(values)}).encode()
    head += b" " * (-len(head) % 4)
    return (
        len(head).to_bytes(4, "little")
        + head
        + np.asarray(nodes, dtype="<f4").tobytes()
        + np.asarray(values, dtype="<f4").tobytes()
    )


@router.get(
    "/points",
    operation_id="get_point_data_results",
    response_class=Response,
    responses={200: {"content": {"application/octet-stream": {}}, "description": "Binary frame, see encode_frame"}},
)
def get_data(
    model_name: str = "Dogbone",
    model_folder_name: str = "Default",
    output: str = "Output1",
    axis: str = "Magnitude",
    step: int = 78,
    displ_factor: float = 100,
    variable: str = "Displacements",
    filter: str = "",
    range_variable: str = "",
    range_min: Optional[float] = None,
    range_max: Optional[float] = None,
    color_bar_min: Optional[float] = None,
    color_bar_max: Optional[float] = None,
    run_id: Optional[str] = None,
    request: Request = "",
) -> Response:
    """One time step of a run's Exodus output for the 3D view: points displaced by `displ_factor` and the values of
    `variable`/`axis`, optionally clamped to the color-bar range and restricted to points where the `filter`
    variable is non-zero and/or the `range_variable` lies within `range_min`..`range_max` (either bound optional;
    an unknown range variable reads as zero, like an unknown filter). Falls back to the last step when `step` is
    out of range, and to the first available variable when `variable` doesn't exist."""
    safe_segment(output)
    resultpath = _result_folder(request, safe_segment(model_name), model_folder_name, run_id)
    file = os.path.join(resultpath, model_name + "_" + output + ".e")

    if not os.path.exists(file):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Results can not be found, maybe they are not generated yet.",
        )
    number_of_steps = exodusreader.get_number_of_steps(file)

    try:
        # get_number_of_steps is the last valid index; past it, show the last step.
        points, point_data, _, _, _, _, time = exodusreader.read_timestep(file, min(step, number_of_steps))
    except IndexError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Results can not be found, maybe they are not generated yet.",
        )

    variable_list = sorted({key[:-1] if key[-1].lower() in "xyz" else key for key in point_data})
    if variable not in variable_list:
        log.warning(f"Variable {variable} not found, using first available: {variable_list[0]}")
        variable = variable_list[0]

    # Vectors are written as one variable per component; only for these does `axis` mean anything.
    vectors = [v for v in variable_list if v not in point_data and f"{v}x" in point_data and f"{v}y" in point_data]
    use_multi_data = variable in vectors
    if use_multi_data and axis in ("X", "Y", "Z"):
        variable += axis.lower()

    np_points_all_x, np_points_all_y, np_points_all_z = displaced_points(points, point_data, displ_factor)
    cell_value = point_values(variable, axis == "Magnitude" and use_multi_data, point_data, len(points))

    keep = np.ones(len(points), dtype=bool)
    if filter:
        keep &= point_values(filter, False, point_data, len(points)) != 0
    if range_variable and (range_min is not None or range_max is not None):
        ranged = point_values(range_variable, False, point_data, len(points))
        if range_min is not None:
            keep &= ranged >= range_min
        if range_max is not None:
            keep &= ranged <= range_max
    if not keep.all():
        cell_value = cell_value[keep]
        np_points_all_x = np_points_all_x[keep]
        np_points_all_y = np_points_all_y[keep]
        np_points_all_z = np_points_all_z[keep]

    if len(cell_value) == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="All nodes are filtered out. Remove filter or change time value.",
        )

    min_cell_value = np.min(cell_value) if color_bar_min is None else color_bar_min
    max_cell_value = np.max(cell_value) if color_bar_max is None else color_bar_max

    reduce_factor = 1
    if len(np_points_all_x) > max_nodes:
        reduce_factor = int(len(np_points_all_x) / max_nodes)
        log.info(f"Number of nodes in file is too large, only every {reduce_factor}th node is read!")
    nodes = np.ravel(
        [np_points_all_x[::reduce_factor], np_points_all_y[::reduce_factor], np_points_all_z[::reduce_factor]],
        order="F",
    )
    header = {
        "variables": variable_list,
        "vectors": vectors,
        "number_of_steps": number_of_steps,
        "min_value": float(min_cell_value),
        "max_value": float(max_cell_value),
        "time": float(time),
    }
    return Response(
        content=encode_frame(nodes, np.asarray(cell_value)[::reduce_factor], header),
        media_type="application/octet-stream",
    )


@router.get("/node-history", operation_id="get_node_history", response_model=NodeHistory)
def get_node_history(
    model_name: str = "Dogbone",
    model_folder_name: str = "Default",
    output: str = "Output1",
    variable: str = "Displacements",
    x: float = 0.0,
    y: float = 0.0,
    z: float = 0.0,
    run_id: Optional[str] = None,
    request: Request = "",
) -> NodeHistory:
    """`variable` at every step for the node nearest to (x, y, z) in the undeformed geometry (step 0); vector
    variables as magnitude."""
    safe_segment(output)
    resultpath = _result_folder(request, safe_segment(model_name), model_folder_name, run_id)
    file = os.path.join(resultpath, model_name + "_" + output + ".e")
    if not os.path.exists(file):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Results can not be found, maybe they are not generated yet.",
        )
    return node_history(file, variable, (x, y, z))


def node_history(file: str, variable: str, xyz) -> NodeHistory:
    """Reads only `variable` at the one node over all steps - reading every step whole (all variables, all nodes)
    took seconds on a large AM result while holding the netCDF lock."""
    with netcdf_lock.lock, netCDF4.Dataset(file) as nc:
        if "coord" in nc.variables:
            points = np.asarray(nc.variables["coord"][:]).T
        else:
            axes = [nc.variables[k][:] if k in nc.variables else None for k in ("coordx", "coordy", "coordz")]
            n = len(axes[0])
            points = np.column_stack([np.zeros(n) if a is None else np.asarray(a) for a in axes])
        node = int(np.argmin(np.sum((points - list(xyz)) ** 2, axis=1)))
        times = [float(t) for t in nc.variables["time_whole"][:]]
        names_var = nc.variables["name_nod_var"]
        names_var.set_auto_mask(False)
        names = [b"".join(c).decode("UTF-8") for c in names_var[:]]

        def over_time(name):
            values = nc.variables[f"vals_nod_var{names.index(name) + 1}"]
            values.set_auto_mask(False)
            return np.asarray(values[:, node], dtype=float)

        if variable + "x" in names and variable + "y" in names:  # vectors as magnitude, like point_values
            values = np.linalg.norm([over_time(variable + a) for a in "xyz" if variable + a in names], axis=0)
        elif variable in names:
            values = over_time(variable)
        else:
            values = np.zeros(len(times))
    return NodeHistory(
        node=node, position=[float(c) for c in points[node]], times=times, values=[float(v) for v in values]
    )
