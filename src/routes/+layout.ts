// Client-only, like the built SPA shell (adapter-static fallback): the saved model, focus, open sections and theme live
// in localStorage, so a page rendered by the dev/preview server never matches and fails to hydrate.
export const ssr = false;
