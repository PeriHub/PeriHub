<!-- Guided tour of the editor: dims the page, cuts out one area at a time and explains it in a card next to it
     (docked to the bottom on narrow screens). -->
<script lang="ts">
  import { onMount, tick } from 'svelte';
  import { Dialog } from 'bits-ui';
  import Button, { buttonVariants } from '$lib/components/ui/Button.svelte';
  import { availableFocuses } from '$lib/focus/registry';
  import { bus } from '$lib/utils/bus';

  type Area = 'setup' | 'results' | 'input';
  interface Props {
    /** Makes an area of the workspace visible: opens its tab or expands its panel. */
    reveal: (area: Area) => void;
    /** Narrow layout: the areas fill the width, so the card has no room beside them. */
    docked: boolean;
  }
  let { reveal, docked }: Props = $props();

  // In the order of a first simulation. `target` is the id of the area to show.
  const steps = $derived<{ target: string; area: Area; title: string; text: string }[]>([
    {
      target: 'FocusBar',
      area: 'setup',
      title: 'Choose how much you see',
      text:
        'Basic shows the main settings, Expert shows all of them. Switching never changes your model.' +
        (availableFocuses().length > 1 ? ' Focus adapts the workspace to your use case.' : '')
    },
    {
      target: 'ExpansionComp',
      area: 'setup',
      title: 'Set up the model',
      text: 'Pick a model in the first section, then go through the others. A green dot means the required fields are filled in; otherwise you see how many are missing.'
    },
    {
      target: 'ModelActions',
      area: 'setup',
      title: 'Generate mesh and input deck',
      text: 'This turns your settings into the files PeriLab needs. You can also load a model from a file or save yours here.'
    },
    {
      target: 'ViewActions',
      area: 'results',
      title: 'Run the simulation',
      text: 'Available once the mesh exists. The steps show how far you are, and you can download the results here afterwards.'
    },
    {
      target: 'ViewComp',
      area: 'results',
      title: 'Look at the results',
      text: 'The preview follows your settings. Tabs for the mesh, results and plots appear when there is something to show. Click a run under Jobs to open it again.'
    },
    {
      target: 'TextComp',
      area: 'input',
      title: 'Check the input deck and log',
      text: 'Input shows the file PeriLab gets, and you can edit it by hand. Log follows the solver while a simulation runs.'
    }
  ]);

  const GAP = 12;
  const CARD_WIDTH = 336;

  let open = $state(false);
  let index = $state(0);
  let rect = $state<DOMRect>();
  let cardHeight = $state(0);
  let nextButton = $state<HTMLButtonElement>();
  let innerWidth = $state(0);
  let innerHeight = $state(0);

  const step = $derived(steps[index]!);
  const last = $derived(index === steps.length - 1);

  // Beside the area: right of the setup panel, left of the output panels. Never off screen.
  const cardStyle = $derived.by(() => {
    if (docked || !rect) return `left:${GAP}px;right:${GAP}px;bottom:${GAP}px`;
    const left = step.area === 'setup' ? rect.right + GAP : rect.left - GAP - CARD_WIDTH;
    const clamp = (value: number, max: number) => Math.max(GAP, Math.min(value, max - GAP));
    return `width:${CARD_WIDTH}px;left:${clamp(left, innerWidth - CARD_WIDTH)}px;top:${clamp(rect.top, innerHeight - cardHeight)}px`;
  });

  function start() {
    index = 0;
    open = true;
  }

  // Also on resize: it can swap the layout, and with it the elements.
  $effect(() => {
    void [innerWidth, innerHeight, docked];
    if (!open) return;
    const { area, target } = step;
    reveal(area);
    tick().then(() => (rect = document.getElementById(target)?.getBoundingClientRect()));
  });

  onMount(() => {
    bus.on('showTutorial', start);
    // Once for first-time visitors, after the editor has settled.
    let timer: ReturnType<typeof setTimeout> | undefined;
    if (!localStorage.getItem('periHubTourSeen')) {
      localStorage.setItem('periHubTourSeen', 'true');
      timer = setTimeout(start, 600);
    }
    return () => {
      bus.off('showTutorial', start);
      clearTimeout(timer);
    };
  });
</script>

<svelte:window bind:innerWidth bind:innerHeight />

<Dialog.Root bind:open>
  <Dialog.Portal>
    <!-- Only blocks clicks; the dimming is the shadow around the cut-out. -->
    <Dialog.Overlay class="fixed inset-0 z-50" />
    {#if open && rect}
      <div
        data-testid="tour-spotlight"
        aria-hidden="true"
        class="pointer-events-none fixed z-50 rounded-lg transition-all duration-200 motion-reduce:transition-none"
        style="left:{rect.left}px;top:{rect.top}px;width:{rect.width}px;height:{rect.height}px;box-shadow:0 0 0 2px var(--primary),0 0 0 200vmax rgb(0 0 0 / 0.5)"
      ></div>
    {/if}
    <Dialog.Content
      interactOutsideBehavior="ignore"
      onOpenAutoFocus={(e) => {
        e.preventDefault();
        nextButton?.focus();
      }}
      class="border-border bg-card fixed z-50 rounded-xl border shadow-lg focus:outline-none"
      style={cardStyle}
    >
      <div class="p-5" bind:clientHeight={cardHeight}>
        <div aria-live="polite">
          <p class="text-muted-foreground text-xs tabular-nums">
            Step {index + 1} of {steps.length}
          </p>
          <Dialog.Title class="mt-1 text-lg font-semibold">{step.title}</Dialog.Title>
          <Dialog.Description class="text-muted-foreground mt-2 text-sm">
            {step.text}
          </Dialog.Description>
        </div>
        <div class="mt-4 flex items-center gap-2">
          {#if !last}
            <Button variant="ghost" size="sm" onclick={() => (open = false)}>Skip tour</Button>
          {/if}
          <div class="flex-1"></div>
          {#if index > 0}
            <Button variant="outline" size="sm" onclick={() => (index -= 1)}>Back</Button>
          {/if}
          <button
            type="button"
            bind:this={nextButton}
            class={buttonVariants({ size: 'sm' })}
            onclick={() => (last ? (open = false) : (index += 1))}
          >
            {last ? 'Done' : 'Next'}
          </button>
        </div>
      </div>
    </Dialog.Content>
  </Dialog.Portal>
</Dialog.Root>
