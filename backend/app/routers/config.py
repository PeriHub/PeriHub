"""Public, unauthenticated deployment config for the frontend.

Before this, the frontend duplicated deployment flags as its own VITE_*
env vars (see src/lib/config.ts), baked into the build or substituted into
the compiled JS at container startup (entrypoint.sh) - the same values had
to be set twice, once for the backend and once for the frontend container,
with nothing keeping them in sync. This endpoint is the single source of
truth: the backend already has these in support/globals.py, so the
frontend just asks for them at startup (src/lib/config.ts's
loadPublicConfig()) instead of carrying its own copies.

Nothing sensitive is returned here: whether OAuth/OIDC login is currently
enabled is meant to be public (that's how the browser-side "log in" flow
decides whether to kick off at all), and no client id/secret or discovery
URL is ever included - the frontend never talks to the IdP directly, it
only calls PeriHub's own /oauth/oidc/login and /oauth/oidc/callback.
"""

from fastapi import APIRouter

from ..db import base
from ..support.admin_settings import allowed_cluster_hosts, instance_setting, signup_allowed
from ..support.entitlements import has_feature
from ..support.globals import deployment_mode, oauth_discovery_url
from ..support.guest import guest_limits
from ..support.mailer import mail_enabled, smtp_configured
from ..support.solver_backend import default_solver, external_available

router = APIRouter(prefix="/config", tags=["Config Methods"])


@router.get("/public", operation_id="get_public_config")
def get_public_config() -> dict:
    """Deployment settings the frontend needs before login: deployment mode, whether anonymous visitors get a guest
    account (and its limits), whether new accounts can sign up, whether password reset by email and job notification emails are available, and whether OIDC login is available (configured and
    licensed)."""
    guest_access, limits, signup_open, cluster_hosts = False, None, False, set()
    if base.SessionLocal is not None:  # guest accounts and signups are DB rows - no DB, neither
        with base.SessionLocal() as db:
            guest_access = bool(instance_setting(db, "guest_access"))
            if guest_access:
                limits = guest_limits(db)
            signup_open = signup_allowed(db)
            cluster_hosts = allowed_cluster_hosts(db)
    return {
        "deployment_mode": deployment_mode,
        "guest_access": guest_access,
        "guest_limits": limits,
        "signup_open": signup_open,
        # Only advertise OAuth login to the frontend if it's both
        # configured AND actually licensed - a community deployment
        # that happens to have OAUTH_DISCOVERY_URL set (e.g. copied from an
        # old .env) still shouldn't get an SSO login screen, matching the
        # enterprise-only gating on the /oauth/oidc/* routes themselves.
        "oauth_enabled": bool(oauth_discovery_url) and has_feature("oauth_login"),
        # "Forgot password?" by email - needs SMTP and PUBLIC_URL configured (support/mailer.py).
        "password_reset": mail_enabled(),
        # The "email me when my jobs end" account setting - needs SMTP only.
        "job_notifications": smtp_configured(),
        # Run-on-server choice next to the Run button: offered when an external PeriLab is configured.
        "external_solver": external_available(),
        "default_solver": default_solver(),
        # Slurm cluster jobs with the user's own login (ee/cluster.py): licensed and an admin allowed a host.
        "cluster_solver": bool(cluster_hosts) and has_feature("cluster_jobs"),
        "cluster_hosts": sorted(cluster_hosts),
        # The AM page (ee/am.py).
        "am_enabled": has_feature("additive"),
    }
