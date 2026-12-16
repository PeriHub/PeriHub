<script lang="ts">
  import { onMount } from 'svelte';
  import WorkspaceShell from '$lib/components/layout/WorkspaceShell.svelte';
  import type { ModelData } from '$lib/client';
  import { bus } from '$lib/utils/bus';
  import { afterNavigate, goto } from '$app/navigation';
  import { page } from '$app/state';
  import { modelStore } from '$lib/stores/model-store.svelte';
  import { focusStore } from '$lib/stores/focus-store.svelte';
  import { FOCUSES, owningFocus } from '$lib/focus/registry';
  import { isPredefined, refreshModelFromBackend } from '$lib/utils/modelSync';

  // /perihub?focus=<id> selects a focus. Dropped from the URL, or a reload would undo a later choice.
  afterNavigate(() => {
    const id = page.url.searchParams.get('focus');
    if (!id) return;
    if (FOCUSES.some((f) => f.id === id)) focusStore.select(id);
    goto('/perihub', { replaceState: true });
  });

  async function resetData() {
    const { file } = modelStore.selectedModel;
    const owner = owningFocus();
    if (owner?.model) {
      modelStore.modelData = owner.model.create($state.snapshot(modelStore.modelData) as ModelData);
    } else if (await isPredefined(file)) {
      refreshModelFromBackend(file);
    }
  }

  onMount(() => {
    bus.on('resetData', resetData);
    return () => bus.off('resetData', resetData);
  });
</script>

<svelte:head>
  <title>PeriHub — Model Builder</title>
</svelte:head>

<WorkspaceShell />
