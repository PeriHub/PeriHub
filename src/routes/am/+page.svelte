<script lang="ts">
  import { onDestroy } from 'svelte';
  import { goto } from '$app/navigation';
  import { modelStore } from '$lib/stores/model-store.svelte';
  import WorkspaceShell from '$lib/components/layout/WorkspaceShell.svelte';
  import AmActions from '$lib/components/actions/AmActions.svelte';
  import { AM_PANEL_GROUPS } from '$lib/components/panel-groups';
  import { authStore } from '$lib/stores/auth-store.svelte';
  import { publicConfig } from '$lib/config';

  // Own saved state, separate from /perihub (see modelStore.workspace). Done in the script, before the shell's
  // panels read the store; the page exists once per visit, unlike AmActions (once per layout branch).
  modelStore.useWorkspace('am');
  onDestroy(() => modelStore.useWorkspace(''));

  // The licence flag and the role arrive asynchronously (root layout), so decide only once auth is ready.
  // UX only - the /am endpoints enforce licence, login and non-guest.
  // `ready` is also what makes the (non-reactive) publicConfig read below re-run.
  const allowed = $derived(authStore.ready && publicConfig.amEnabled && !authStore.isGuest);

  $effect(() => {
    if (authStore.ready && !allowed) goto('/perihub', { replaceState: true });
  });
</script>

<svelte:head>
  <title>PeriHub — AM</title>
</svelte:head>

{#snippet amActions()}
  <AmActions />
{/snippet}

{#if allowed}
  <WorkspaceShell setupActions={amActions} groups={AM_PANEL_GROUPS} />
{/if}
