<script lang="ts" module>
  /** What the desktop app hands to this page (PeriHub/desktop, src/preload.js). */
  interface DesktopBridge {
    dataFolder(): Promise<string>;
    /** Asks for a folder, then restarts the app with it. */
    changeDataFolder(): Promise<void>;
  }
  const bridge = () => (window as { periHubDesktop?: DesktopBridge }).periHubDesktop;
</script>

<script lang="ts">
  import Button from '$lib/components/ui/Button.svelte';

  const desktop = bridge();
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
