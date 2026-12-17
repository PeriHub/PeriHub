import json
import os
import shutil
from typing import Iterator, List, Literal, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request, status
from fastapi.responses import PlainTextResponse, StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db.base import get_db

# db/models.py's JobQueueEntry powers all run-status tracking now (see
# support/solver_backend.py's module docstring). A model_name/
# model_folder_name pair is *not* a 1:1 stand-in for "the job" any more -
# a folder can be resubmitted, and each submission gets its own durable
# JobQueueEntry.id ("run_id"). That id, not the folder name, is what the
# per-run endpoints (log stream, cancel, delete) key off; getStatus below
# still takes a folder and summarizes its *latest* run for convenience,
# while GET /jobs/runs exposes the full history so nothing about an older
# run is lost once a folder is resubmitted.
#
# Model *configuration* (which model/model_folder_name combinations exist,
# whether their input deck/mesh has been written) still lives on local
# disk - models are generated into a shared volume mount and only the
# resulting files are submitted to the PeriLab API, so that part of this
# router keeps using FileHandler as before. Everything about a job's
# actual run - submitted/running, progress, result files, logs, cancel,
# delete - goes exclusively through the PeriLab API (support/
# perilab_api_client.py) plus the JobQueueEntry rows that record which
# PeriLab job_id a submission became; there is no cluster/sftp path.
from ..db.models import JOB_DONE, JOB_QUEUED, JOB_RUNNING, JobQueueEntry
from ..support import audit_log
from ..support.admin_settings import instance_setting
from ..support.base_models import ModelData, RunCancelled, RunDeleted, RunStatus, RunSubmitted, Status
from ..support.db_auth import ResolvedIdentity, resolve_user
from ..support.file_handler import FileHandler, safe_segment
from ..support.globals import log
from ..support.guest import GUEST_DENIED, user_folder
from ..support.job_concurrency import count_active_local_jobs
from ..support.job_queue import cancel_running, enforce_user_quota, perilab_job_ids, submit_job, sync_status
from ..support.perilab_api_client import PeriLabJob
from ..support.solver_backend import (
    default_solver,
    drop_result_cache,
    drop_run_results,
    external_available,
    get_solver_backend,
)

router = APIRouter(tags=["Jobs Methods"])

# Tells LAS these return right away; it guesses "async" from names containing run/job/status.
SYNC = {"x-las-async": False}


def _run_status_dict(
    entry: Optional[JobQueueEntry], job: Optional[PeriLabJob] = None, check_files: bool = True
) -> dict:
    """Progress and result-file presence for one specific JobQueueEntry,
    sourced entirely from the PeriLab API (support/perilab_api_client.py) -
    no filesystem/cluster access. `job` is the entry's already-fetched
    PeriLab job (see sync_status), used for progress. With
    check_files=False the result-file lookup (one API call per job) is
    skipped and `results` just means the run finished successfully.
    Returns all-false/None if `entry` is None or has no perilab_job_id yet
    (not submitted, or submission failed before the API accepted it)."""
    empty = {
        "results": False,
        "csvResults": False,
        "progress": None,
        "currentStep": None,
        "totalSteps": None,
    }
    if entry is None or not entry.perilab_job_id:
        return empty

    result = dict(empty)
    job_ids = perilab_job_ids(entry)
    if not job_ids:
        return result

    # A comma-separated perilab_job_id (batch submission, see
    # PeriLabSolverBackend.submit) reports progress for its first job
    # only - good enough for a single progress bar.
    if entry.status == JOB_RUNNING and job is not None:
        result["progress"] = job.progress
        result["currentStep"] = job.current_step
        result["totalSteps"] = job.total_steps

    if not check_files:
        result["results"] = entry.status == JOB_DONE
        return result

    # Result files only mean something once the job has actually started -
    # skip the API call while it's still sitting in the queue.
    if entry.status != JOB_QUEUED:
        for job_id in job_ids:
            try:
                for filename in get_solver_backend(entry.solver, entry.user_id).client().list_files(job_id):
                    if filename.endswith(".e"):
                        result["results"] = True
                    if filename.endswith(".csv"):
                        result["csvResults"] = True
            except HTTPException:
                continue

    return result


def _output_missing(entry: JobQueueEntry) -> bool:
    """A finished run whose PeriLab output folder is gone (deleted, or cleaned up by PeriLab). Only knowable for
    the local solver, whose folders are on this disk; running/queued jobs may not have created theirs yet."""
    if entry.status != JOB_DONE or entry.solver != "local":
        return False
    root = FileHandler.get_local_simulation_path()
    return not any(os.path.isdir(os.path.join(root, job_id)) for job_id in perilab_job_ids(entry))


def _to_run_status(entry: JobQueueEntry, job: Optional[PeriLabJob] = None, check_files: bool = True) -> RunStatus:
    run = _run_status_dict(entry, job, check_files)
    output_missing = _output_missing(entry)
    if output_missing:
        run["results"] = run["csvResults"] = False
    return RunStatus(
        id=entry.id,
        run_id=entry.id,
        model_name=entry.model_name,
        model_folder_name=entry.model_folder_name,
        status=entry.status,
        perilab_job_id=entry.perilab_job_id,
        submitted_at=entry.submitted_at,
        started_at=entry.started_at,
        finished_at=entry.finished_at,
        error=entry.error,
        results=run["results"],
        csvResults=run["csvResults"],
        progress=run["progress"],
        currentStep=run["currentStep"],
        totalSteps=run["totalSteps"],
        files_missing=output_missing or not os.path.isdir(entry.remotepath),
    )


def _can_view_entry(identity: ResolvedIdentity, entry: JobQueueEntry) -> bool:
    """Owner, or an org admin over the same org - the same owner-or-org-
    admin pattern support.rbac.can_edit uses elsewhere for shared
    resources."""
    if entry.user_id == identity.user.id:
        return True
    return identity.user.role == "admin" and identity.user.org_id == entry.org_id


def _viewable_entry(db: Session, request: Request, run_id: str) -> JobQueueEntry:
    """The run `run_id` if the caller may see it: 401 without a login, 404 for an unknown id, 403 for
    someone else's run."""
    identity = resolve_user(request, db)
    if identity.user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Login required.")
    entry = db.get(JobQueueEntry, run_id)
    if entry is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found.")
    if not _can_view_entry(identity, entry):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not your run.")
    return entry


def _latest_entry(db: Session, user_id: str, model_name: str, model_folder_name: str) -> Optional[JobQueueEntry]:
    """The most recently submitted run for this folder, or None if it's
    never been submitted. A folder can have many runs over time (see
    module docstring) - this is only ever used for the folder-level
    "quick glance" summary and the already-submitted duplicate guard, not
    as a stand-in for "the" job."""
    return db.scalar(
        select(JobQueueEntry)
        .where(
            JobQueueEntry.user_id == user_id,
            JobQueueEntry.model_name == model_name,
            JobQueueEntry.model_folder_name == model_folder_name,
        )
        .order_by(JobQueueEntry.submitted_at.desc())
    )


def _folder_summary(db: Session, request: Request, model_name: str, model_folder_name: str) -> dict:
    """Latest-run snapshot for a model folder, plus run_id/run_count so
    callers can go fetch full detail/history instead of assuming this
    snapshot is the only run that ever existed. Returns all-false/None
    (run_count 0) if there's no logged-in DB user or no run has ever been
    submitted for this folder."""
    empty = {
        "submitted": False,
        "results": False,
        "csvResults": False,
        "progress": None,
        "currentStep": None,
        "totalSteps": None,
        "run_id": None,
        "run_count": 0,
    }

    identity = resolve_user(request, db)
    if identity.user is None:
        return empty

    run_count = (
        db.scalar(
            select(func.count())
            .select_from(JobQueueEntry)
            .where(
                JobQueueEntry.user_id == identity.user.id,
                JobQueueEntry.model_name == model_name,
                JobQueueEntry.model_folder_name == model_folder_name,
            )
        )
        or 0
    )
    if run_count == 0:
        return empty

    entry = _latest_entry(db, identity.user.id, model_name, model_folder_name)
    job = sync_status(db, entry)
    result = dict(empty)
    result["run_count"] = run_count
    result["run_id"] = entry.id
    result["submitted"] = entry.status in (JOB_QUEUED, JOB_RUNNING)
    result.update(_run_status_dict(entry, job))
    return result


@router.post(
    "/jobs",
    operation_id="run_perihub_simulation",
    response_model=RunSubmitted,
    # LAS (workflow tool) vendor extensions: a long-running job, polled via get_perihub_run, result via
    # get_perihub_run_summary.
    openapi_extra={
        "x-las-async": True,
        "x-las-job-id-field": "run_id",
        "x-las-status-path": "/jobs/{jobId}",
        "x-las-result-path": "/results/summary?run_id={jobId}",
        "x-las-poll-interval-ms": 15000,
    },
)
async def run_model(
    model_data: Optional[ModelData] = Body(
        None, description="Override of the ModelData generate_perihub_model saved in the folder"
    ),
    model_name: str = "Dogbone",
    model_folder_name: str = "Default",
    verbose: bool = False,
    job_ids: Optional[str] = "-1",
    solver: Optional[Literal["local", "external", "cluster"]] = Query(
        None,
        description="PeriLab server to run on; default: the instance's default (see GET /config/public). "
        "'cluster' submits to the caller's own Slurm cluster profile (enterprise, see save_cluster_profile)",
    ),
    request: Request = "",
    db: Session = Depends(get_db),
):
    """Submit a generated model folder to the PeriLab API as a new run and return its `run_id`. The body is optional:
    without it the ModelData generate_perihub_model saved in `model_name`/`model_folder_name` is used (404 if the
    folder was never generated); a body overrides it (only its `job` settings, e.g. `job.tasks` MPI processes, apply
    here - the input deck is always the one generate wrote). Requires a database-backed account; 429 when the
    caller's quota or the instance's job slots are used up, 503 when PeriLab is offline, 404 when this folder already
    has an active run. Poll GET /jobs/{run_id} (get_perihub_run) with the returned run_id."""
    # user_folder() already 401s without a login, and the `db` dependency above
    # 500s without a DATABASE_URL - so by this point the caller is always a
    # logged-in, database-backed account and db_user below is never None.
    username = user_folder(request)

    if model_data is None:
        saved = _saved_model(username, model_name, model_folder_name)
        if saved is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"{model_name}/{model_folder_name} has no generated model - call generate_perihub_model first.",
            )
        model_data = ModelData.model_validate(saved)

    # Fair-share queueing requires knowing which DB user is submitting.
    identity = resolve_user(request, db)
    db_user = identity.user
    if db_user.role == "guest":
        # Guests may only run a single job (no job_ids batches fanning out PeriLab jobs).
        if job_ids != "-1":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=GUEST_DENIED)
    solver = solver or ("local" if db_user.role == "guest" else default_solver())
    if solver != "local" and db_user.role == "guest":
        # Customer hardware or a personal cluster account - not for anonymous guests.
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=GUEST_DENIED)
    if solver == "external":
        if not external_available():
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No external PeriLab is configured.")
    try:
        enforce_user_quota(db, db_user)
    except ValueError as exc:
        audit_log.record(username, "run_model", model_name, request, result="rejected_quota")
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc

    # Instance-wide back-pressure: jobs run through the PeriLab API, so cap
    # how many can be in flight at once instead of silently piling them
    # all on.
    # External runs use the customer's hardware, not the bundled container's slots.
    active = count_active_local_jobs(db)
    max_concurrent_local_jobs = instance_setting(db, "max_concurrent_local_jobs")
    if solver == "local" and active >= max_concurrent_local_jobs:
        log.warning("Rejecting %s: %d/%d jobs already active", model_name, active, max_concurrent_local_jobs)
        audit_log.record(username, "run_model", model_name, request, result="rejected_capacity")
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                f"{active}/{max_concurrent_local_jobs} simulation slots are in use. "
                "Please retry once a running job finishes."
            ),
        )

    # The model/mesh files themselves are written to the shared volume
    # mount by model.py/generate.py before this endpoint is called; this
    # router no longer copies anything anywhere - the PeriLab API reads
    # (or is handed, on submit) whatever already lives at remotepath.
    remotepath = FileHandler.get_local_model_folder_path(username, model_name, model_folder_name)

    audit_log.record(username, "run_model", model_name, request)

    # Only one *active* run per folder at a time - not one run ever, just
    # one currently queued/running. Older, finished runs for this same
    # folder stay in its history (see GET .../runs) rather than being
    # overwritten or blocking a fresh submission.
    existing = _latest_entry(db, db_user.id, model_name, model_folder_name)
    if existing is not None and existing.status in (JOB_QUEUED, JOB_RUNNING):
        log.warning("%s already submitted", model_name)
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=model_name + " already submitted")

    args = "-v" if verbose else ""

    # Fail fast while the PeriLab API is down, before submit_job records a
    # FAILED run for what is only an outage.
    client = get_solver_backend(solver, db_user.id).client()
    if not client.health():
        audit_log.record(username, "run_model", model_name, request, result="rejected_perilab_offline")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The PeriLab API is not online. Please try again later.",
        )
    num_procs = 1 if db_user.role == "guest" else (model_data.job.tasks or 1)
    num_threads = 1 if db_user.role == "guest" else (model_data.job.threads or 1)
    max_cores = instance_setting(db, "max_cores_per_job") if solver == "local" else 0
    if max_cores and num_procs * num_threads > max_cores:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"A simulation may use {max_cores} core(s) here, but {num_procs} x {num_threads} "
            "(processes x threads) are set. Lower them or raise the limit in the settings.",
        )
    # Refuse up front rather than record a run that PeriLab can only fail.
    if num_procs > 1 and not client.mpi_available():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"The {solver} PeriLab server has no MPI - run with 1 process.",
        )

    # No queue: submit straight to the PeriLab API. If this fails (API
    # unreachable, bad input deck, etc.) submit_job marks the entry FAILED
    # and re-raises - let that propagate (HTTPException -> 502, or whatever
    # the solver backend raised) rather than pretending the job is running.
    try:
        entry = submit_job(
            db,
            db_user,
            model_name,
            model_folder_name,
            remotepath,
            solver_args=args,
            num_procs=num_procs,
            num_threads=num_threads,
            job_ids=job_ids,
            solver=solver,
        )
    except Exception:
        audit_log.record(username, "run_model", model_name, request, result="rejected_submit_failed")
        raise

    log.info("%s has been submitted (run_id=%s)", model_name, entry.id)
    return {
        "status": "running",
        "run_id": entry.id,
        "perilab_job_id": entry.perilab_job_id,
    }


@router.get("/workspaces/{model_name}", operation_id="get_job_folders")
def get_job_folders(
    model_name: str = "Dogbone",
    request: Request = "",
) -> List[str]:
    """The caller's model folders (workspaces) of this model; empty if there are none. Read from the
    simulations volume - PeriLab doesn't know about folders, only about submitted runs."""
    username = user_folder(request)

    localpath = FileHandler.get_local_model_path(username, model_name)

    if not os.path.exists(localpath):
        return []

    return next(os.walk(localpath))[1]


@router.get("/workspaces/{model_name}/{model_folder_name}/status", operation_id="get_status")
def get_status(
    model_name: str = "Dogbone",
    model_folder_name: str = "Default",
    meshfile: Optional[str] = None,
    request: Request = "",
    db: Session = Depends(get_db),
) -> Status:
    """Folder-level summary: model-config existence plus the *latest* run's status for this
    model_name/model_folder_name. Carries run_id; the full run history is in GET /jobs/runs."""
    username = user_folder(request)

    job_status = Status()

    # Model configuration existence (has this model_folder_name been
    # generated onto the shared volume mount yet) - local disk, since the
    # PeriLab API has no notion of it.
    localpath = FileHandler.get_local_model_folder_path(username, model_name, model_folder_name)

    if os.path.exists(localpath):
        job_status.created = True

    if meshfile is not None:
        safe_segment(meshfile)
    if meshfile is None or os.path.exists(os.path.join(localpath, meshfile)):
        job_status.meshfileExist = True

    # Everything about the actual run - submitted/running, result files,
    # progress - comes only from the DB + PeriLab API now. No more
    # cluster/sbatch/sftp branch.
    summary = _folder_summary(db, request, model_name, model_folder_name)
    job_status.submitted = summary["submitted"]
    job_status.results = summary["results"]
    job_status.csvResults = summary["csvResults"]
    job_status.progress = summary["progress"]
    job_status.currentStep = summary["currentStep"]
    job_status.totalSteps = summary["totalSteps"]
    job_status.run_id = summary["run_id"]

    return job_status


def _saved_model(username: str, model_name: str, model_folder_name: str) -> Optional[dict]:
    """The input deck (ModelData JSON) last written into a model folder, if any."""
    filepath = os.path.join(
        FileHandler.get_local_model_folder_path(username, model_name, model_folder_name), model_name + ".json"
    )
    if not os.path.exists(filepath):
        return None
    try:
        with open(filepath) as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return None


# Declared before GET /{run_id} so "runs" isn't captured as a run id.
@router.get("/jobs/runs", operation_id="list_perihub_runs", response_model=List[RunStatus], openapi_extra=SYNC)
def list_all_runs(request: Request, db: Session = Depends(get_db)):
    """Every run the logged-in user has submitted, across all models,
    ordered by model_name, model_folder_name and newest first. Each carries
    its model folder's saved input deck (`model`) so the frontend can load
    it back into the editor. Result files aren't looked up per run here -
    `results` just means the run finished successfully."""
    identity = resolve_user(request, db)
    if identity.user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Login required.")
    username = user_folder(request)

    # Materialized up front: sync_status commits mid-loop.
    entries = list(
        db.scalars(
            select(JobQueueEntry)
            .where(JobQueueEntry.user_id == identity.user.id)
            .order_by(
                JobQueueEntry.model_name,
                JobQueueEntry.model_folder_name,
                JobQueueEntry.submitted_at.desc(),
            )
        )
    )

    models = {}
    runs = []
    for entry in entries:
        run = _to_run_status(entry, sync_status(db, entry), check_files=False)
        key = (entry.model_name, entry.model_folder_name)
        if key not in models:
            models[key] = _saved_model(username, *key)
        run.model = models[key]
        runs.append(run)
    return runs


def _without_debug_lines(chunks: Iterator[str]) -> Iterator[str]:
    """Drops "[Debug]" lines from a chunked log. Chunks don't align with
    lines, so the trailing partial line is held back until it's complete."""
    pending = ""
    for chunk in chunks:
        pending += chunk
        *lines, pending = pending.split("\n")
        kept = [line + "\n" for line in lines if "[Debug]" not in line]
        if kept:
            yield "".join(kept)
    if pending and "[Debug]" not in pending:
        yield pending


@router.get(
    "/jobs/{run_id}/log/stream",
    operation_id="stream_run_log",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/plain": {}}}},
)
def stream_run_log(
    run_id: str,
    request: Request,
    debug: bool = False,
    db: Session = Depends(get_db),
):
    """Streams a run's log as plain text (proxied from PeriLab's own log stream): everything logged so far,
    then new output as PeriLab writes it; the response ends when the job finishes. `debug=false` drops
    "[Debug]" lines. 404 while the run has no PeriLab job/log yet - the frontend retries."""
    entry = _viewable_entry(db, request, run_id)

    job_ids = perilab_job_ids(entry)
    if not job_ids:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No PeriLab job ID associated with this run yet. The job may still be queued.",
        )

    # First job only for a batch submission, same as GET /{run_id}/log.
    try:
        chunks = get_solver_backend(entry.solver, entry.user_id).client().stream_log(job_ids[0])
    except HTTPException as e:
        # 503 = PeriLab API offline; keep it distinct from "no log yet" so the
        # frontend doesn't wait for a start that can't happen.
        if e.status_code == status.HTTP_503_SERVICE_UNAVAILABLE:
            raise
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e.detail)) from e

    if not debug:
        chunks = _without_debug_lines(chunks)
    # no-transform/X-Accel-Buffering keep proxies (vite, nginx) from
    # buffering the stream until it ends; an explicit Content-Encoding makes
    # GZipMiddleware pass it through instead of buffering it the same way.
    return StreamingResponse(
        chunks,
        media_type="text/plain; charset=utf-8",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
            "Content-Encoding": "identity",
        },
    )


@router.get("/jobs/{run_id}", operation_id="get_perihub_run", response_model=RunStatus, openapi_extra=SYNC)
def get_run(run_id: str, request: Request, db: Session = Depends(get_db)) -> RunStatus:
    """Live status of one run (synced with PeriLab first). Poll this with the `run_id` from `run_perihub_simulation`
    until `status` is final: `queued`/`running` are active; `done`, `failed` and `cancelled` are final. `results` is
    true once Exodus output exists (then call `get_perihub_run_summary`); on `failed`, `error` holds the reason and
    `get_perihub_run_log` the solver output."""
    entry = _viewable_entry(db, request, run_id)
    return _to_run_status(entry, sync_status(db, entry))


@router.get(
    "/jobs/{run_id}/log",
    operation_id="get_perihub_run_log",
    openapi_extra=SYNC,
    response_class=PlainTextResponse,
    responses={200: {"content": {"text/plain": {}}, "description": "The end of the run's log"}},
)
def get_run_log(
    run_id: str,
    request: Request,
    tail: int = Query(200, ge=1, le=10000, description="Number of trailing log lines to return"),
    debug: bool = False,
    db: Session = Depends(get_db),
) -> str:
    """The last `tail` lines of a run's PeriLab log as plain text - read this when a run failed. `debug=false`
    drops "[Debug]" lines (after tailing, so fewer than `tail` lines may come back). 404 while the run has no
    PeriLab job yet, 503 when PeriLab is offline."""
    entry = _viewable_entry(db, request, run_id)
    job_ids = perilab_job_ids(entry)
    if not job_ids:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No PeriLab job ID associated with this run yet. The job may still be queued.",
        )
    # First job only for a batch submission, same as the log stream.
    try:
        text = get_solver_backend(entry.solver, entry.user_id).client().get_log(job_ids[0], tail)
    except HTTPException as e:
        if e.status_code == status.HTTP_503_SERVICE_UNAVAILABLE:
            raise
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e.detail)) from e
    if not debug:
        text = "".join(_without_debug_lines(iter([text])))
    return text


@router.get(
    "/jobs/{run_id}/input",
    operation_id="get_run_input",
    response_class=PlainTextResponse,
    responses={200: {"content": {"text/plain": {}}, "description": "The input deck the run was started with"}},
)
def get_run_input(run_id: str, request: Request, db: Session = Depends(get_db)) -> str:
    """The PeriLab input deck (YAML) a run was actually started with - the model folder's own deck may have been
    regenerated since. 404 while the run has no PeriLab job yet or PeriLab no longer has its files, 503 when PeriLab
    is offline."""
    entry = _viewable_entry(db, request, run_id)
    job_ids = perilab_job_ids(entry)
    if not job_ids:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No PeriLab job ID associated with this run yet. The job may still be queued.",
        )
    # First job only for a batch submission, same as the log; a batch variant's deck is "<model>_<id>.yaml".
    try:
        client = get_solver_backend(entry.solver, entry.user_id).client()
        decks = [f for f in client.list_files(job_ids[0]) if f.endswith(".yaml")]
        if not decks:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="The run has no input deck")
        deck = entry.model_name + ".yaml" if entry.model_name + ".yaml" in decks else decks[0]
        return client.get_file(job_ids[0], deck).decode("utf-8", errors="replace")
    except HTTPException as e:
        if e.status_code == status.HTTP_503_SERVICE_UNAVAILABLE:
            raise
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e.detail)) from e


@router.delete("/jobs/{run_id}", operation_id="delete_run", response_model=RunDeleted)
def delete_run(run_id: str, request: Request, db: Session = Depends(get_db)):
    """Deletes a finished run: its PeriLab job(s) - log and result files -
    and its DB entry. Active runs have to be cancelled first. The model
    folder (input deck) is left alone; it may be shared with other runs."""
    username = user_folder(request)

    entry = _viewable_entry(db, request, run_id)
    sync_status(db, entry)
    if entry.status in (JOB_QUEUED, JOB_RUNNING):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Run is '{entry.status}' - cancel it before deleting.",
        )

    _delete_perilab_jobs(entry)
    audit_log.record(username, "delete_run", entry.model_name, request)
    db.delete(entry)
    db.commit()
    log.info("Run %s has been deleted", run_id)
    return {"deleted": run_id}


@router.delete("/jobs", operation_id="delete_model_runs")
def delete_model_runs(
    request: Request,
    model_name: str = Query(..., description="Model whose runs to delete"),
    db: Session = Depends(get_db),
) -> dict:
    """Deletes all of the caller's runs of `model_name` - their PeriLab jobs and DB entries - together with the
    model's folders (input decks, meshes, uploads). Refused while any of those runs is still active."""
    identity = resolve_user(request, db)
    if identity.user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Login required.")
    username = user_folder(request)

    entries = list(
        db.scalars(
            select(JobQueueEntry).where(
                JobQueueEntry.user_id == identity.user.id, JobQueueEntry.model_name == model_name
            )
        )
    )
    for entry in entries:
        sync_status(db, entry)
    if any(entry.status in (JOB_QUEUED, JOB_RUNNING) for entry in entries):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"{model_name} still has active runs - cancel them before deleting.",
        )

    for entry in entries:
        _delete_perilab_jobs(entry)
        db.delete(entry)
    db.commit()
    localpath = FileHandler.get_local_model_path(username, model_name)
    if os.path.exists(localpath):
        shutil.rmtree(localpath)
    audit_log.record(username, "delete_model_runs", model_name, request, extra={"runs": len(entries)})
    log.info("%d runs and the folders of %s have been deleted", len(entries), model_name)
    return {"deleted": len(entries)}


def _delete_perilab_jobs(entry: JobQueueEntry) -> None:
    drop_run_results(entry.id)
    for job_id in perilab_job_ids(entry):
        drop_result_cache(job_id)
        try:
            # Inside the try: a cluster run whose profile is gone must still be deletable here.
            get_solver_backend(entry.solver, entry.user_id).client().delete_job(job_id)
        except HTTPException as e:
            # Already gone on the PeriLab side (or the API is down) - don't
            # leave an undeletable entry behind because of it.
            log.warning("Could not delete PeriLab job %s of run %s: %s", job_id, entry.id, e.detail)


@router.put("/jobs/{run_id}/cancel", operation_id="cancel_perihub_run", response_model=RunCancelled, openapi_extra=SYNC)
def cancel_run(run_id: str, request: Request, db: Session = Depends(get_db)):
    """Cancels a queued or running run by its id (a model folder can have several runs, so cancelling
    names the run, not the folder). 409 if the run is no longer active."""
    username = user_folder(request)

    entry = _viewable_entry(db, request, run_id)
    if entry.status not in (JOB_QUEUED, JOB_RUNNING):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Run is '{entry.status}', not active - nothing to cancel.",
        )

    audit_log.record(username, "cancel_run", entry.model_name, request)

    cancel_running(db, entry)
    log.info("Run %s has been canceled", run_id)
    return {"cancelled": run_id}
