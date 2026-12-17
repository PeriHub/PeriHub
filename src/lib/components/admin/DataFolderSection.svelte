<script lang="ts">
  import Button from '$lib/components/ui/Button.svelte';
  import { desktopBridge } from '$lib/desktop';

  const desktop = desktopBridge();
</script>

{#if desktop}
  <div class="grid max-w-lg gap-1.5">
    <h3 class="text-base font-semibold">Data folder</h3>
    {#await desktop.dataFolder() then folder}
      <p class="text-sm break-all">{folder}</p>
    {/await}
    <p class="text-muted-foreground text-xs">
      Your models and results. After a change PeriHub restarts; existing files stay where they are.
    </p>
    <div>
      <Button type="button" variant="outline" onclick={() => desktop.changeDataFolder()}>
        Change…
      </Button>
    </div>
  </div>
{/if}
