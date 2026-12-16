<script lang="ts">
  import { Tabs } from 'bits-ui';
  import { viewStore } from '$lib/stores/view-store.svelte';
  import TextActions from '$lib/components/actions/TextActions.svelte';
  import TextView from '$lib/components/views/TextView.svelte';
  import LogView from '$lib/components/views/LogView.svelte';
  import { defaultStore } from '$lib/stores/default-store.svelte';
  import { bus } from '$lib/utils/bus';
  import { resultsPanel } from '$lib/focus/registry';

  const panel = $derived(resultsPanel());
  // Its tab goes away with the results view or the focus.
  $effect(() => {
    if (!panel && viewStore.textId === 'results') viewStore.textId = 'input';
  });

  const tabClass =
    'px-3 py-2 text-sm font-medium text-muted-foreground data-[state=active]:border-b-2 data-[state=active]:border-primary data-[state=active]:text-foreground';
</script>

<div class="flex h-full flex-col overflow-hidden">
  <Tabs.Root bind:value={viewStore.textId} class="flex h-full flex-col">
    <div class="border-border bg-muted/40 flex shrink-0 items-center justify-between border-b">
      <Tabs.List class="flex">
        <Tabs.Trigger value="input" class={tabClass}>Input</Tabs.Trigger>
        <Tabs.Trigger value="log" class={tabClass}>Log</Tabs.Trigger>
        {#if panel}
          <Tabs.Trigger value="results" class={tabClass}>{panel.label}</Tabs.Trigger>
        {/if}
      </Tabs.List>
      <div id="TextActions"><TextActions /></div>
    </div>

    <div class="flex-1 overflow-auto">
      <Tabs.Content value="input" class="h-full"><TextView /></Tabs.Content>
      <Tabs.Content value="log" class="h-full"><LogView /></Tabs.Content>
      {#if panel}
        <Tabs.Content value="results" class="h-full">
          <panel.component
            runId={defaultStore.status.run_id}
            probe={viewStore.resultsProbe}
            onlayer={(layer) => bus.emit('showLayer', layer)}
            onlayermax={(max) => (viewStore.resultsLayerMax = max)}
          />
        </Tabs.Content>
      {/if}
    </div>
  </Tabs.Root>
</div>
