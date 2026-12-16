<!-- Top of the setup panel: which use case (focus) and how much detail (level). Neither changes the open model. -->
<script lang="ts">
  import Select from '$lib/components/ui/Select.svelte';
  import Label from '$lib/components/ui/Label.svelte';
  import { availableFocuses, currentFocus, currentLevel } from '$lib/focus/registry';
  import { focusStore } from '$lib/stores/focus-store.svelte';

  const focuses = $derived(availableFocuses());
  const focus = $derived(currentFocus());
  const level = $derived(currentLevel());

  const LEVELS = [
    { value: 'basic', label: 'Basic', title: 'Main sections; required and used parameters' },
    { value: 'expert', label: 'Expert', title: 'Every section and parameter' }
  ] as const;
</script>

<div
  id="FocusBar"
  class="border-border flex flex-wrap items-center justify-between gap-x-4 gap-y-2 border-b px-3 py-2"
>
  {#if focuses.length > 1}
    <div class="flex min-w-0 items-center gap-2">
      <Label for="focus-select">Focus</Label>
      <Select
        id="focus-select"
        value={focus.id}
        onchange={(e: Event) => focusStore.select((e.currentTarget as HTMLSelectElement).value)}
      >
        {#each focuses as f (f.id)}
          <option value={f.id}>{f.label}</option>
        {/each}
      </Select>
    </div>
  {/if}
  <div
    role="group"
    aria-label="Level of detail"
    class="border-input bg-muted/40 inline-flex rounded-md border p-0.5"
  >
    {#each LEVELS as option (option.value)}
      <button
        type="button"
        aria-pressed={level === option.value}
        title={option.title}
        onclick={() => focusStore.setLevel(focus.id, option.value)}
        class="focus-visible:ring-ring h-7 rounded px-3 text-xs transition-colors focus-visible:ring-2 focus-visible:outline-none {level ===
        option.value
          ? 'bg-background shadow-sm'
          : 'text-muted-foreground hover:text-foreground'}"
      >
        {option.label}
      </button>
    {/each}
  </div>
</div>
