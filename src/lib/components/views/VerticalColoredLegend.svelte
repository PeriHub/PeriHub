<script lang="ts">
  interface Props {
    min: number;
    max: number;
    numValues?: number;
    // Label colour, to stay readable on the chosen scene background.
    labelColor?: string;
  }

  let { min, max, numValues = 11, labelColor = 'white' }: Props = $props();

  // Evenly spaced tick values from min to max, low to high - matches the
  // old Vue component's default of 11 labeled steps instead of just
  // min/mid/max.
  // Fewer labels when the bar is short (a resized view), so they never overlap: ~20 px per label.
  let height = $state(224);
  const count = $derived(Math.max(2, Math.min(numValues, Math.floor(height / 20) + 1)));
  const values = $derived.by(() => {
    const interval = (max - min) / (count - 1);
    return Array.from({ length: count }, (_, i) => min + i * interval);
  });

  // Exact colours from the old Vue component's gradient, top (max, red) to
  // bottom (min, blue) - a rainbow sweep, not vtk.js's own red-to-blue
  // default direction.
  const GRADIENT =
    'linear-gradient(to bottom, #ec3c3f, #fb8620, #f3b500, #ded302, #bae216, #7fe345, #41da8a, #14c6c7, #21a1e7, #3f72f0, #5125ee)';
</script>

<div class="flex h-full items-stretch gap-2 rounded-md p-1 pl-2 text-sm shadow-sm backdrop-blur-sm">
  <div
    class="border-border relative w-6 rounded-sm border"
    style:background={GRADIENT}
    bind:clientHeight={height}
  >
    {#each values as value, index (index)}
      <span
        class="absolute right-full mr-1 translate-y-1/2 text-xs whitespace-nowrap"
        style:color={labelColor}
        style:bottom={`${(index / (count - 1)) * 100}%`}
      >
        {value.toExponential(2)} &#8213;
      </span>
    {/each}
  </div>
</div>
