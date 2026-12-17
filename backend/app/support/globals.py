import logging
import os

from dotenv import load_dotenv

logging.basicConfig(level=logging.INFO, format="[%(asctime)s] %(levelname)s %(message)s", datefmt="%X")

log = logging.getLogger("perihub")

load_dotenv()

# Install own models' `requirements:` at startup unless FRONTMATTER_INSTALLATION=False.
frontmatter_installation = os.getenv("FRONTMATTER_INSTALLATION") != "False"
# Default for the `guest_access` admin setting (anonymous visitors get a guest account, see routers/auth.py).
guest_access = os.getenv("GUEST_ACCESS") == "True"
max_nodes = int(os.getenv("MAX_NODES", default="50000"))

# --- Multi-user database (Phase 0) -------------------------------------------
# Accounts, org settings, jobs and (Phase 1) shared model configs/materials. A SQLite file by default, which is fine
# for small teams; with many users set e.g. postgresql+psycopg://user:pass@host:5432/perihub. Set but empty
# (DATABASE_URL=): no accounts, only local model generation. See db/base.py.
_app_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
_data_dir = os.path.join(_app_dir, "data")
# User data outside the program folder, e.g. for the desktop app, whose updates replace that folder.
simulations_dir = os.getenv("SIMULATIONS_DIR", default=os.path.join(_app_dir, "simulations"))
own_models_dir = os.getenv("OWN_MODELS_DIR", default=os.path.join(_app_dir, "own_models"))
database_url = os.getenv("DATABASE_URL", default=f"sqlite:///{os.path.join(_data_dir, 'perihub.db')}")
if "DATABASE_URL" not in os.environ:
    os.makedirs(_data_dir, exist_ok=True)

# Signing secret for local-auth session JWTs (support/local_auth.py). Must be
# set to a long random value for local email/password login to work - there
# is deliberately no insecure default here.
session_secret = os.getenv("SESSION_SECRET", default="")
session_ttl_seconds = int(os.getenv("SESSION_TTL_SECONDS", default=str(60 * 60 * 24 * 7)))  # 7 days

# --- Deployment mode -----------------------------------------------------
# "community" | "enterprise" | "desktop". Distinct from license_server_url:
# community/enterprise both persist accounts; enterprise additionally
# requires a valid license (see support/entitlements.py) to unlock
# OAuth2/OIDC login and seat enforcement. "desktop" is set by the desktop app
# (one local account, made by the app): no signup, and the frontend hides
# login, teams, API keys and the admin page.
deployment_mode = os.getenv("DEPLOYMENT_MODE", default="community")

# --- Audit logging -------------------------------------------------------
audit_log_path = os.getenv(
    "AUDIT_LOG_PATH",
    default=os.path.join(os.path.dirname(__file__), "..", "logs", "audit.log"),
)

# --- Job back-pressure -----------------------------------------------------
# Simple in-process concurrency cap on locally-submitted jobs. This is a
# stop-gap, not a replacement for a real distributed queue (Celery/RQ) with
# retries, multi-worker fan-out, and persistence across restarts - see the
# roadmap for that larger follow-up.
max_concurrent_local_jobs = int(os.getenv("MAX_CONCURRENT_LOCAL_JOBS", default="4"))

# --- Compute fairness (Phase 3) ------------------------------------------
# Per-user cap on simultaneously queued+running local jobs - stops one user
# from filling the whole instance-wide slot pool above even when they're
# well under max_concurrent_local_jobs. Requires DATABASE_URL (queue state
# lives in job_queue_entries); without a DB, only the flat instance-wide
# cap above applies (support/job_concurrency.py falls back automatically).
max_concurrent_jobs_per_user = int(os.getenv("MAX_CONCURRENT_JOBS_PER_USER", default="2"))

# Cores one job may use on the local PeriLab (processes x threads); 0 = no limit besides the server's cores.
max_cores_per_job = int(os.getenv("MAX_CORES_PER_JOB", default="0"))

# --- Solver backend selection ------------------------------
# Both "local" and "external" now talk to a PeriLab API server (see
# support/perilab_api_client.py) instead of running PeriLab directly -
# "local" is the bundled perihub_perilab container (reachable over the
# docker-compose network at local_perilab_api_url, and sharing the
# `perihub` volume with this container, so job files don't need to be
# uploaded/downloaded - see support/solver_backend.py), "external" is a
# customer-hosted PeriLab API instance reachable only over HTTP, so files
# are uploaded/downloaded through the API instead.
solver_backend_kind = os.getenv("SOLVER_BACKEND", default="local")
local_perilab_api_url = os.getenv("LOCAL_PERILAB_API_URL", default="http://localhost:3000")
# The local PeriLab's PERILAB_API_TOKEN, if it has one; never sent to the external server.
local_perilab_api_token = os.getenv("LOCAL_PERILAB_API_TOKEN", default="")
external_perilab_url = os.getenv("EXTERNAL_PERILAB_URL", default="")
# Comma-separated SSH hosts users may submit Slurm jobs to (enterprise, ee/cluster.py); empty = feature off.
cluster_allowed_hosts = os.getenv("CLUSTER_ALLOWED_HOSTS", default="")
# How long to wait on a single call to the PeriLab API before giving up.
perilab_api_timeout_seconds = float(os.getenv("PERILAB_API_TIMEOUT_SECONDS", default="30"))

# --- License server integration ---------------------------------------------
# The PeriHub license server at LICENSE_SERVER_URL; see support/license_client.py (a license entered on the admin page
# replaces LICENSE_KEY)
# for the request/response contract (POST /api/v1/validate), and
# support/entitlements.py for how routers gate paid features behind it.
license_server_url = os.getenv("LICENSE_SERVER_URL", default="https://perihub-license.nimbus-extern.dlr.de")
license_key = os.getenv("LICENSE_KEY", default="")
# Unique, stable id for *this* PeriHub backend, sent as `machine_id`: the
# license server counts it as one activation (max_activations), so keep it
# the same across restarts/recreated containers.
license_instance_id = os.getenv("LICENSE_INSTANCE_ID", default="")
license_cache_path = os.getenv(
    "LICENSE_CACHE_PATH",
    default=os.path.join(os.path.dirname(__file__), "..", "logs", "license_cache.json"),
)
# How long a successfully-fetched entitlement grant stays valid before this
# instance tries to refresh it from the license server.
license_refresh_interval_seconds = int(os.getenv("LICENSE_REFRESH_INTERVAL_SECONDS", default=str(60 * 60)))
# If the license server is unreachable, how long PeriHub keeps honouring the
# last-known-good entitlements before falling back to open-core only. Keeps a
# transient outage on the license server from taking down paying customers'
# already-granted features.
license_offline_grace_period_seconds = int(os.getenv("LICENSE_OFFLINE_GRACE_PERIOD_SECONDS", default=str(72 * 60 * 60)))

# --- OAuth2/OIDC login (Phase 1, enterprise-only) ----------------------------
# Gated by support/entitlements.require_feature("oauth_login") - only
# reachable at all with a license that grants it. Standard authorization-code
# flow against any IdP that publishes a discovery document at
# OAUTH_DISCOVERY_URL (".../.well-known/openid-configuration"); PeriHub
# performs the code exchange itself using these values (see
# ee/oidc_client.py). This also covers a self-hosted Keycloak realm -
# point OAUTH_DISCOVERY_URL at
# "{your-keycloak-url}/realms/{your-realm}/.well-known/openid-configuration"
# and set OAUTH_CLIENT_ID/OAUTH_CLIENT_SECRET to that realm's client
# credentials; there's no separate Keycloak-specific login path any more.
oauth_discovery_url = os.getenv("OAUTH_DISCOVERY_URL", default="")  # e.g. https://idp/.well-known/openid-configuration
oauth_client_id = os.getenv("OAUTH_CLIENT_ID", default="")
oauth_client_secret = os.getenv("OAUTH_CLIENT_SECRET", default="")
oauth_redirect_uri = os.getenv("OAUTH_REDIRECT_URI", default="")
# What to ask the IdP for and which userinfo claims hold the name/email. The
# defaults fit Keycloak and most IdPs; Entra ID often has no `email` claim
# (try OAUTH_EMAIL_CLAIM=upn or preferred_username). Name and email claims
# are comma-separated lists, the first non-empty one wins.
oauth_scopes = os.getenv("OAUTH_SCOPES", default="openid email profile")
oauth_name_claims = [c.strip() for c in os.getenv("OAUTH_NAME_CLAIM", default="preferred_username,name").split(",")]
oauth_email_claims = [c.strip() for c in os.getenv("OAUTH_EMAIL_CLAIM", default="email").split(",")]
# Optional avatar URL claim (OIDC standard: `picture`); empty = no IdP avatars, Gravatar/default only.
oauth_picture_claims = [c.strip() for c in os.getenv("OAUTH_PICTURE_CLAIM", default="picture").split(",") if c.strip()]
# A first SSO login whose *verified* email (email_verified claim) belongs to an
# existing account signs into that account instead of creating a second one.
# IdPs that never send email_verified (some Entra ID setups) never link.
oauth_link_by_email = os.getenv("OAUTH_LINK_BY_EMAIL", default="true").lower() in ("1", "true", "yes")
# Treat every email from the IdP as verified, for IdPs that don't send
# email_verified=true (e.g. Keycloak over LDAP without "Trust Email"). Only for
# an IdP you trust: whoever can change their email there could take over the
# PeriHub account with that address.
oauth_trust_email = os.getenv("OAUTH_TRUST_EMAIL", default="false").lower() in ("1", "true", "yes")

# Outgoing mail for "forgot password" (support/mailer.py) - an existing SMTP
# server; the feature is hidden when SMTP_HOST is unset. SMTP_SECURITY is
# "starttls" (usually port 587), "ssl" (usually 465) or "none".
smtp_host = os.getenv("SMTP_HOST", default="")
smtp_port = int(os.getenv("SMTP_PORT", default="587"))
smtp_user = os.getenv("SMTP_USER", default="")
smtp_password = os.getenv("SMTP_PASSWORD", default="")
smtp_from = os.getenv("SMTP_FROM", default="")
smtp_security = os.getenv("SMTP_SECURITY", default="starttls").lower()
# Where users reach PeriHub (e.g. https://perihub.example.com); reset links are
# built from this, never from the request's Host header (link poisoning).
public_url = os.getenv("PUBLIC_URL", default="").rstrip("/")
