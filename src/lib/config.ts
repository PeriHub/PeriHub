/**
 * Central runtime configuration.
 *
 * `config` covers the two things that genuinely have to be decided at
 * build/dev time (are we in `npm run dev`, and what's the API base URL).
 * Everything else that used to be duplicated here as its own VITE_* env
 * var (OAUTH_ENABLED, ...) is now fetched once from the
 * backend's single source of truth (GET /config/public, see
 * backend/app/routers/config.py) via `loadPublicConfig()` - see
 * $lib/auth/oauth.ts's initAuth(), which awaits it before anything else
 * runs. That backend endpoint already reads the same env vars from its
 * own .env, so there's exactly one place to set them now instead of two.
 */

const dev = import.meta.env.DEV;

export const config = {
  dev,
  apiBase: dev ? 'http://localhost:8000' : '/api'
};

export interface GuestLimits {
  max_nodes: number;
  max_output_steps: number;
  max_job_minutes: number;
  max_concurrent_jobs: number;
  retention_days: number;
}

interface PublicConfigResponse {
  deployment_mode: string;
  guest_access: boolean;
  guest_limits: GuestLimits | null;
  signup_open: boolean;
  oauth_enabled: boolean;
  password_reset: boolean;
  job_notifications: boolean;
  external_solver: boolean;
  default_solver: 'local' | 'external';
  cluster_solver: boolean;
  cluster_hosts: string[];
  am_enabled: boolean;
}

/**
 * Populated by loadPublicConfig(). Starts with safe empty defaults so
 * nothing throws if a component reads it before that fetch resolves or if
 * the fetch fails - guest access/OAuth just come up "off" rather than the
 * app crashing.
 */
export const publicConfig = {
  // The desktop app: one local account, so nothing about accounts, teams or sharing is shown.
  desktop: false,
  guestAccess: false,
  guestLimits: null as GuestLimits | null,
  // Default true: if the config can't be loaded, offer signup and let the backend answer.
  signupOpen: true,
  oauthEnabled: false,
  passwordReset: false,
  jobNotifications: false,
  externalSolver: false,
  defaultSolver: 'local' as 'local' | 'external',
  // Slurm cluster jobs with the user's own login (enterprise); the hosts an admin allowed.
  clusterSolver: false,
  clusterHosts: [] as string[],
  // The AM page (enterprise, licensed).
  amEnabled: false
};

let loaded = false;

/**
 * Fetches GET /config/public and populates `publicConfig`. Idempotent and
 * safe to call more than once (e.g. once from initAuth() on first load,
 * again from the OAuth callback page) - only the first call actually
 * hits the network.
 */
export async function loadPublicConfig(): Promise<void> {
  if (loaded) return;
  try {
    const response = await fetch(`${config.apiBase}/config/public`);
    if (!response.ok) {
      throw new Error(`GET /config/public -> HTTP ${response.status}`);
    }
    const data = (await response.json()) as PublicConfigResponse;
    publicConfig.desktop = data.deployment_mode === 'desktop';
    publicConfig.guestAccess = data.guest_access ?? false;
    publicConfig.guestLimits = data.guest_limits ?? null;
    publicConfig.signupOpen = data.signup_open ?? true;
    publicConfig.oauthEnabled = data.oauth_enabled ?? false;
    publicConfig.passwordReset = data.password_reset ?? false;
    publicConfig.jobNotifications = data.job_notifications ?? false;
    publicConfig.externalSolver = data.external_solver ?? false;
    publicConfig.defaultSolver = data.default_solver ?? 'local';
    publicConfig.clusterSolver = data.cluster_solver ?? false;
    publicConfig.amEnabled = data.am_enabled ?? false;
    publicConfig.clusterHosts = data.cluster_hosts ?? [];
    loaded = true;
  } catch (error) {
    // Deliberately non-fatal: the app still boots with everything "off"
    // (no guest access, no OAuth) rather than a blank screen if the
    // backend is briefly unreachable at load time. Not marking `loaded`
    // here so a later call (e.g. from the OAuth callback page) gets a
    // chance to retry instead of being stuck with empty defaults forever.
    console.error('Failed to load public config from backend, using defaults:', error);
  }
}
