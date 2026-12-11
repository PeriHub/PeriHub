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
  import { bus } from '$lib/utils/bus';
  import { initAuth } from '$lib/auth/oauth';
  import { authStore } from '$lib/stores/auth-store.svelte';
  import { loadPublicConfig } from '$lib/config';
  import { refreshModelFromBackend, modelNeedsRefresh } from '$lib/utils/modelSync';
  import { isPublicPath } from '$lib/utils/public-routes';
  import { amModelData } from '$lib/utils/am-deck';
  import type { ModelData } from '$lib/client';
  import defaultModel from '../../backend/app/assets/default_model.json';

  let { children } = $props();

  // The /perihub tool page is a dense, single-screen working area - it
  // manages its own fixed-height layout and doesn't want the footer eating
  // into that budget or the page becoming scrollable as a whole. Every
  // other route keeps the normal document flow with the footer.
  const isFullScreenTool = $derived(['/perihub', '/am'].includes($page.url.pathname));

  function resetData() {
    // /am has no backend config to reload: rebuild its deck from the defaults, keeping the process.
    if (modelStore.workspace === 'am') {
      const process = modelStore.modelData.additive?.[0]?.params?.['Additive Model'];
      modelStore.modelData = amModelData(
        structuredClone(defaultModel) as ModelData,
        process === 'Goldak' ? 'Goldak' : 'Simple'
      );
      return;
    }
    refreshModelFromBackend(modelStore.selectedModel.file);
  }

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
    (async () => {
      // Populate publicConfig (guest access/oauth flags) before anything
      // that reads it - initAuth() below decides its whole flow from
      // publicConfig.guestAccess and publicConfig.oauthEnabled.
      await loadPublicConfig();

      defaultStore.initialiseStore();
      modelStore.initialiseStore();
      document.documentElement.classList.toggle('dark', defaultStore.darkMode);

      if (!skipsOwnInitAuth) {
        await initAuth();
      }

      // Load the selected model's config/valves automatically instead of
      // requiring a manual "Reset Data" click - but only when there's
      // nothing usable cached yet (first visit, or localStorage's
      // selectedModel and modelData/modelParams belong to different models
      // after drifting apart between sessions). If they already match, the
      // cache is left alone so in-progress edits survive a reload.
      // /am has no backend config (its deck is built by amModelData), so a reload keeps what is saved.
      if (modelStore.workspace !== 'am' && modelNeedsRefresh(modelStore.selectedModel.file)) {
        resetData();
      }

      authChecked = true;
      authStore.ready = true;
      guard(window.location.pathname);
    })();

    bus.on('resetData', resetData);
    return () => bus.off('resetData', resetData);
  });
</script>

<div class="flex flex-col {isFullScreenTool ? 'h-screen overflow-hidden' : 'min-h-screen'}">
  <Header />
  <main class="flex-1 {isFullScreenTool ? 'min-h-0 overflow-hidden' : ''}">
    {@render children?.()}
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
