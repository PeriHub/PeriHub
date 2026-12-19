<script lang="ts">
  import '../app.css';
  import { onMount } from 'svelte';
  import { page } from '$app/stores';
  import { afterNavigate, goto } from '$app/navigation';
  import { Toaster } from 'svelte-sonner';
  import Header from '$lib/components/layout/Header.svelte';
  import Footer from '$lib/components/layout/Footer.svelte';
  import { defaultStore } from '$lib/stores/default-store.svelte';
  import { modelStore } from '$lib/stores/model-store.svelte';
  import { initAuth } from '$lib/auth/oauth';
  import { authStore } from '$lib/stores/auth-store.svelte';
  import { loadPublicConfig, publicConfig } from '$lib/config';
  import { refreshModelFromBackend, modelNeedsRefresh } from '$lib/utils/modelSync';
  import { isPublicPath } from '$lib/utils/public-routes';

  let { children } = $props();

  // The /perihub tool page is a dense, single-screen working area - it
  // manages its own fixed-height layout and doesn't want the footer eating
  // into that budget or the page becoming scrollable as a whole. Every
  // other route keeps the normal document flow with the footer.
  const isFullScreenTool = $derived($page.url.pathname === '/perihub');

  // Both auth-flow pages drive their own login (exchange -> token ->
  // initAuth()) before navigating away - the OAuth callback page
  // (routes/auth/callback) and the local email/password page
  // (routes/auth/login). If this layout's onMount also called initAuth()
  // on either route, it would kick off a second, redundant login
  // redirect/fetch and race the page's own handling. So skip it on both
  // and let each page drive auth setup for its one render.
  const skipsOwnInitAuth = ['/auth/callback', '/auth/login', '/auth/reset'].includes(
    $page.url.pathname
  );

  // initAuth() only runs once, so client-side navigation (header tabs) has to be re-checked here.
  let authChecked = false;
  function guard(path: string) {
    if (authChecked && !authStore.authenticated && !isPublicPath(path)) goto('/auth/login');
  }
  afterNavigate(({ to }) => guard(to?.url.pathname ?? ''));

  onMount(() => {
    // Not waiting for the backend: the theme must not change once it answers.
    defaultStore.initialiseStore();
    document.documentElement.classList.toggle('dark', defaultStore.darkMode);

    (async () => {
      // Populate publicConfig (guest access/oauth flags) before anything
      // that reads it - initAuth() below decides its whole flow from
      // publicConfig.guestAccess and publicConfig.oauthEnabled.
      await loadPublicConfig();

      modelStore.initialiseStore();
      if (publicConfig.amEnabled) modelStore.useLicensedStart();

      if (!skipsOwnInitAuth) {
        await initAuth();
      }

      // Load the selected model's config/valves automatically instead of
      // requiring a manual "Reset Data" click - but only when there's
      // nothing usable cached yet (first visit, or localStorage's
      // selectedModel and modelData/modelParams belong to different models
      // after drifting apart between sessions). If they already match, the
      // cache is left alone so in-progress edits survive a reload.
      // An uploaded mesh (e.g. an AM print) has no backend config, so a reload keeps what is saved.
      const { file } = modelStore.selectedModel;
      if (modelStore.modelData.model?.meshSource !== 'upload' && modelNeedsRefresh(file)) {
        refreshModelFromBackend(file);
      }

      authChecked = true;
      authStore.ready = true;
      guard(window.location.pathname);
    })();
  });
</script>

<div class="flex flex-col {isFullScreenTool ? 'h-screen overflow-hidden' : 'min-h-screen'}">
  <Header />
  <main class="flex-1 {isFullScreenTool ? 'min-h-0 overflow-hidden' : ''}">
    <!-- The guard redirects only after a navigation: a page that needs the missing login isn't shown until then. -->
    {#if authStore.authenticated || !authStore.ready || isPublicPath($page.url.pathname)}
      {@render children?.()}
    {/if}
  </main>
  {#if !isFullScreenTool}
    <Footer />
  {/if}
</div>

<!-- Compact on phones: sonner stretches toasts edge to edge below 600px. -->
<Toaster
  richColors
  theme={defaultStore.darkMode ? 'dark' : 'light'}
  position="bottom-right"
  duration={2500}
  toastOptions={{ class: 'max-sm:gap-1.5! max-sm:px-3! max-sm:py-2! max-sm:text-xs!' }}
/>
