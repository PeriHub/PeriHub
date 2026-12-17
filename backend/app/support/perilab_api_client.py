"""Thin client for the PeriLab Simulation API (see project root
`openapi.json`).

This replaces two things PeriHub used to do itself for non-cluster jobs:
    - running PeriLab via `docker exec` inside the bundled perihub_perilab
      container (support/solver_backend.py's old LocalSolverBackend)
    - the never-finished "customer-hosted PeriLab server" placeholder
      (ExternalSolverBackend)

Both are now the same PeriLab API, just reachable at a different URL and
(for "local") sharing a docker volume with this container - see
support/solver_backend.py for how the two are told apart.

NOTE ON RESPONSE SHAPES: field names below are taken from the PeriLab API's
own `Job.to_dict()` (see its support/jobs.py): a job is serialized as `id`,
`status` (one of "queued"/"running"/"completed"/"failed"/"cancelled"/
"interrupted"), `exit_code`, `error`, `created_at`, `started_at`,
`finished_at`, `user_id`, `step`, `total_steps`, `sim_time`, and `progress`
(a 0-1 fraction, present only once `step`/`total_steps` are known - see
`Job.progress`). `PeriLabJob.raw` always keeps the untouched response dict
so callers/log output can fall back to it if the real API ever changes shape.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import BinaryIO, Iterator, Optional

import requests
from fastapi import HTTPException, status

from .globals import log, perilab_api_timeout_seconds

INSPECT_TIMEOUT = 300  # seconds; see PeriLabApiClient.inspect
DOWNLOAD_READ_TIMEOUT = 300  # seconds between two chunks: a busy server can pause a large result download that long

# Exact statuses the PeriLab API's JobStatus enum uses (support/jobs.py).
# "completed" is neither active nor failed - it's the success terminal state.
_ACTIVE_JOB_STATUSES = {"queued", "running"}
_FAILED_JOB_STATUSES = {"failed", "cancelled", "interrupted", "lost"}


class PeriLabApiError(RuntimeError):
    """Raised when the PeriLab API can't be reached or returns an error."""


@dataclass
class PeriLabJob:
    """Normalized view of a GET /jobs/{job_id} response."""

    job_id: str
    status: str
    raw: dict = field(default_factory=dict)

    @property
    def is_active(self) -> bool:
        return self.status.lower() in _ACTIVE_JOB_STATUSES

    @property
    def is_failed(self) -> bool:
        return self.status.lower() in _FAILED_JOB_STATUSES

    @property
    def progress(self) -> Optional[float]:
        """0-1 fraction (Job.progress); absent until `step`/`total_steps`
        are both known, i.e. before PeriLab's own log file appears."""
        return self.raw.get("progress")

    @property
    def current_step(self) -> Optional[int]:
        return self.raw.get("step")

    @property
    def total_steps(self) -> Optional[int]:
        return self.raw.get("total_steps")


class PeriLabApiClient:
    """One instance per base URL (local bundled container, or an external
    customer-hosted server - see support/solver_backend.py)."""

    def __init__(
        self, base_url: str, timeout: float | None = None, token: str = "", license: tuple[str, str] | None = None
    ):
        self.base_url = base_url.rstrip("/")
        self._headers = {"X-PeriLab-Token": token} if token else {}
        if license:  # key and signing secret; PeriLab before 3.1.1 ignores them
            self._headers |= {"X-License-Key": license[0], "X-Content-Signing-Secret": license[1]}
        self.timeout = timeout if timeout is not None else perilab_api_timeout_seconds

    def _url(self, path: str) -> str:
        return f"{self.base_url}{path}"

    def _request(self, method: str, path: str, allow_404: bool = False, **kwargs) -> requests.Response:
        kwargs.setdefault("timeout", self.timeout)
        try:
            response = requests.request(method, self._url(path), headers=self._headers, **kwargs)
        except (requests.ConnectionError, requests.Timeout) as exc:
            log.error("PeriLab API %s %s unreachable: %s", method, path, exc)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"The PeriLab API at {self.base_url} is not online. Please try again later.",
            ) from exc
        except requests.RequestException as exc:
            log.error("PeriLab API %s %s failed: %s", method, path, exc)
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Could not reach the PeriLab API at {self.base_url}: {exc}",
            ) from exc
        if response.status_code == 404 and allow_404:
            return response
        if response.status_code >= 400:
            log.error(
                "PeriLab API %s %s -> %s: %s",
                method,
                path,
                response.status_code,
                response.text[:500],
            )
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"PeriLab API returned {response.status_code} for {path}: {response.text[:500]}",
            )
        return response

    # --- /health, /version --------------------------------------------------

    def mpi_available(self) -> bool:
        """Whether the server can run num_procs > 1 (its image has an MPI launcher)."""
        return bool(self._request("GET", "/health").json().get("mpi_launcher"))

    def health(self) -> bool:
        try:
            self._request("GET", "/health")
            return True
        except HTTPException:
            return False

    def version(self) -> str:
        """Returns the PeriLab version string the API serves, or "unknown"
        if the field isn't where expected (see module docstring)."""
        data = self._request("GET", "/version").json()
        if isinstance(data, dict):
            return str(data.get("version", data.get("perilab_version", "unknown")))
        return str(data)

    def inspect(self, program_path: str, program_type: str) -> dict | None:
        """POST /inspect: toolpath summary of a G-code (`Gcode`) or KUKA (`Kuka`) program. None if this PeriLab has
        no such endpoint (404)."""
        with open(program_path, "rb") as fh:
            response = self._request(
                "POST",
                "/inspect",
                allow_404=True,
                files={"program": (os.path.basename(program_path), fh)},
                data={"type": program_type},
                # ponytail: each /inspect starts a PeriLab process that loads the licensed modules (~70 s today);
                # drop back to the default timeout once PeriLab's /inspect skips that.
                timeout=INSPECT_TIMEOUT,
            )
        return None if response.status_code == 404 else response.json()

    # --- job submission -------------------------------------------------------

    def submit_job(
        self,
        input_file_path: str,
        extra_file_paths: Optional[list[str]] = None,
        args: str = "",
        num_procs: int = 1,
        user_id: Optional[str] = None,
        num_threads: int = 1,
    ) -> str:
        """POSTs the YAML input deck plus any mesh/auxiliary files to
        /jobs, matching Body_submit_job_jobs_post exactly. Returns the new
        job's id.

        Used as-is for the external (no shared volume) backend, and also
        for the local/bundled backend for now - see
        support/solver_backend.py's PeriLabSolverBackend docstring for why
        the local case still uploads rather than passing a path, even
        though perihub_backend and the bundled perilab container share a
        volume (`perihub:/app/simulations` in docker-stack-extern.yml):
        the API as specified only accepts multipart uploads, with no
        "read this path I already have mounted" option. If the PeriLab API
        gains such an option (e.g. an optional `working_dir` form field
        that skips `input_file`/`extra_files` when set), the local
        backend should use it instead to skip re-uploading files that are
        already on disk in both containers.
        """
        extra_file_paths = extra_file_paths or []
        opened: list[BinaryIO] = []
        try:
            files = []
            input_fh = open(input_file_path, "rb")
            opened.append(input_fh)
            files.append(("input_file", (os.path.basename(input_file_path), input_fh)))
            for extra_path in extra_file_paths:
                fh = open(extra_path, "rb")
                opened.append(fh)
                files.append(("extra_files", (os.path.basename(extra_path), fh)))

            data = {"args": args, "num_procs": str(num_procs)}
            if num_threads > 1:  # sent only when asked for: PeriLab APIs before 3.0.0 have no num_threads
                data["num_threads"] = str(num_threads)
            if user_id is not None:
                data["user_id"] = user_id

            response = self._request("POST", "/jobs", files=files, data=data)
        finally:
            for fh in opened:
                fh.close()

        payload = response.json()
        job_id = payload.get("job_id") or payload.get("id") if isinstance(payload, dict) else None
        if not job_id:
            raise PeriLabApiError(f"PeriLab API did not return a job_id from POST /jobs: {payload!r}")
        return str(job_id)

    # --- job control / status --------------------------------------------------

    def get_job(self, job_id: str) -> PeriLabJob:
        response = self._request("GET", f"/jobs/{job_id}", allow_404=True)
        if response.status_code == 404:
            # The API forgot the job (e.g. its container restarted) - report it
            # as finished so the run doesn't stay "running" forever.
            return PeriLabJob(job_id=job_id, status="lost", raw={"error": "PeriLab API no longer knows this job"})
        payload = response.json()
        if not isinstance(payload, dict):
            payload = {}
        job_status = str(payload.get("status", payload.get("state", "unknown")))
        return PeriLabJob(job_id=job_id, status=job_status, raw=payload)

    def cancel_job(self, job_id: str) -> None:
        self._request("POST", f"/jobs/{job_id}/cancel")

    def delete_job(self, job_id: str) -> None:
        self._request("DELETE", f"/jobs/{job_id}")

    # --- logs -------------------------------------------------------------------

    def get_log(self, job_id: str, tail: Optional[int] = None) -> str:
        params = {"tail": tail} if tail else None
        response = self._request("GET", f"/jobs/{job_id}/log", params=params)
        return response.text

    def stream_log(self, job_id: str) -> Iterator[str]:
        """GET /jobs/{job_id}/log/stream: the log so far, then whatever is
        appended, as plain text chunks - the response ends once the job
        finishes. The request is opened eagerly, so an unknown job/missing
        log raises HTTPException here rather than mid-iteration. No read
        timeout: a running simulation can be silent for a long time."""
        response = self._request("GET", f"/jobs/{job_id}/log/stream", stream=True, timeout=(self.timeout, None))
        response.encoding = response.encoding or "utf-8"

        def chunks() -> Iterator[str]:
            try:
                yield from response.iter_content(chunk_size=None, decode_unicode=True)
            finally:
                response.close()

        return chunks()

    # --- result files -------------------------------------------------------------

    def list_files(self, job_id: str) -> list[str]:
        payload = self._request("GET", f"/jobs/{job_id}/files").json()
        if isinstance(payload, list):
            return payload
        return payload.get("files", [])

    def get_file(self, job_id: str, file_path: str) -> bytes:
        return self._request("GET", f"/jobs/{job_id}/files/{file_path}").content

    def download_file(self, job_id: str, file_path: str, dest: str, known_version: str | None = None) -> str | None:
        """Streams a result file to `dest` (Exodus output can be far too big to hold in memory) and returns its
        version (ETag, else size + mtime). If that equals `known_version`, the connection is closed after the headers
        and nothing is downloaded - the PeriLab API's FileResponse doesn't answer If-None-Match with a 304."""
        with self._request(
            "GET", f"/jobs/{job_id}/files/{file_path}", stream=True, timeout=(self.timeout, DOWNLOAD_READ_TIMEOUT)
        ) as response:
            headers = response.headers
            version = headers.get("etag")
            if not version and headers.get("content-length") and headers.get("last-modified"):
                version = f"{headers['content-length']}-{headers['last-modified']}"
            if version and version == known_version:
                return version
            try:
                with open(dest + ".part", "wb") as file:
                    for chunk in response.iter_content(chunk_size=1 << 20):
                        file.write(chunk)
            except requests.RequestException as exc:
                # A running job's Exodus file grows while it is sent (IncompleteRead), or a busy server stalls.
                os.remove(dest + ".part")
                raise PeriLabApiError(f"Download of {file_path} from PeriLab job {job_id} broke off: {exc}") from exc
        os.replace(dest + ".part", dest)  # readers never see a half-written file
        return version
