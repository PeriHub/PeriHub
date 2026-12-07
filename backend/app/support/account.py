"""Deleting an account and everything it owns (Phase 1).

One path for both callers: users deleting themselves (routers/auth.py) and the
guest sweeper removing expired guests. "Everything" is deliberate - shared
model configs/materials the user created go too, even if others use them.
"""

import shutil

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..db.models import (
    JOB_QUEUED,
    JOB_RUNNING,
    ApiKey,
    JobQueueEntry,
    Material,
    ModelConfig,
    OAuthIdentity,
    TeamMembership,
    User,
)
from .file_handler import FileHandler
from .globals import log
from .job_queue import cancel_running, perilab_job_ids, sync_status
from .solver_backend import drop_result_cache, drop_run_results, get_solver_backend

_ACTIVE = (JOB_QUEUED, JOB_RUNNING)


def delete_account(db: Session, user: User) -> None:
    """Stops and deletes the user's jobs (PeriLab side too), deletes their rows and commits, then removes their
    simulation folder. Raises on a DB error - the caller rolls back."""
    for entry in db.scalars(select(JobQueueEntry).where(JobQueueEntry.user_id == user.id)).all():
        if entry.status in _ACTIVE:
            sync_status(db, entry)
            if entry.status in _ACTIVE:
                try:
                    cancel_running(db, entry)
                except HTTPException as e:  # unreachable solver/cluster: the account still goes
                    log.warning("account: could not cancel run %s: %s", entry.id, e.detail)
        # Results live under simulations/<perilab_job_id>/ or on the external PeriLab server, not in the user
        # folder - delete them with the entry (same as routers/jobs.py delete_run).
        drop_run_results(entry.id)
        for job_id in perilab_job_ids(entry):
            drop_result_cache(job_id)
            try:
                get_solver_backend(entry.solver, entry.user_id).client().delete_job(job_id)
            except HTTPException as e:
                log.warning("account: could not delete PeriLab job %s: %s", job_id, e.detail)
    db.execute(delete(JobQueueEntry).where(JobQueueEntry.user_id == user.id))

    db.execute(delete(ModelConfig).where(ModelConfig.owner_id == user.id))
    db.execute(delete(Material).where(Material.owner_id == user.id))
    db.execute(delete(TeamMembership).where(TeamMembership.user_id == user.id))
    db.execute(delete(ApiKey).where(ApiKey.user_id == user.id))
    db.execute(delete(OAuthIdentity).where(OAuthIdentity.user_id == user.id))

    folder = FileHandler.get_local_user_path(user.id)
    db.delete(user)
    db.commit()
    shutil.rmtree(folder, ignore_errors=True)
