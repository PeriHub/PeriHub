"""Feature gating on top of support/license_client.py.

Open-core model: every feature is available by default (an unconfigured
license server means `has_feature()` always returns True) so PeriHub works
fully without any license server set up. Gating only kicks in once
LICENSE_SERVER_URL is actually configured, at which point a feature must be
present in the current LicenseStatus.features list.

Exception: STRICT_FEATURES are off without a license server and need the license to grant them.

Gated features: "oauth_login" (ee/oauth.py) and "cluster_jobs" (Slurm
submission with the user's own cluster login, ee/cluster.py) and "additive"
(the AM page, ee/am.py; strict). Gating a new
feature is a one-line `require_feature()` at the relevant router.
"""

from fastapi import HTTPException, status

from .globals import license_server_url
from .license_client import get_status


STRICT_FEATURES = {"additive"}


def has_feature(feature: str) -> bool:
    if not license_server_url:
        return feature not in STRICT_FEATURES  # open-core: no license server configured, nothing else is gated
    return feature in get_status().features


def require_feature(feature: str) -> None:
    """Raises 402 Payment Required if `feature` isn't in the current plan.
    No-op when no license server is configured, except for STRICT_FEATURES."""
    if not has_feature(feature):
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail=f"'{feature}' requires a plan that includes it. See /license/status.",
        )
