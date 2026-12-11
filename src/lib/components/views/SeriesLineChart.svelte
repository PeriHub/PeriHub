<script lang="ts" module>
  // Same brand palette already used for the old Plotly series colours.
  export const PALETTE = [
    '#00658b',
    '#d2ae3d',
    '#82a043',
    '#666666',
    '#3b98cb',
    '#f2cd51',
    '#a6bf51',
    '#858585'
  ];
</script>

<script lang="ts">
  import { LineChart } from 'layerchart';
  import { formatNumber } from '$lib/utils/number-format';

  interface Series {
    name: string;
    x: number[];
    y: number[];
    color?: string;
  }

  interface Props {
    series: Series[];
    xLabel?: string;
    yLabel?: string;
    /** Off when the caller already names the series (e.g. ChartView's colored column toggles). */
    legend?: boolean;
    /** Click in the plot: the x value of the nearest point. */
    onxclick?: (x: number) => void;
    class?: string;
  }

  let {
    series,
    xLabel = '',
    yLabel = '',
    legend = true,
    onxclick,
    class: className = ''
  }: Props = $props();

  // Bound to LineChart's xDomain: undefined means "full extent". Set by
  // dragging a selection (brush), cleared by the reset button below.
  let xDomain = $state<[number, number] | undefined>(undefined);

  // LayerChart's LineChart takes each series as its own {key, data, value}
  // entry rather than Plotly's flat {data, layout} shape, so each series
  // carries its own {x, y} points and an explicit `value: 'y'` accessor
  // (without it, a series that supplies its own `data` gets no y accessor
  // at all and silently fails to render).
  const lcSeries = $derived(
    series.map((s, i) => ({
      key: s.name,
      label: s.name,
      value: 'y' as const,
      color: s.color ?? PALETTE[i % PALETTE.length],
      data: s.x.map((xVal, idx) => ({ x: xVal, y: s.y[idx] }))
    }))
  );

  // LayerChart's own default styling leans on @layerstack/tailwind's design
  // tokens (surface-*, color-primary as a bare HSL triplet), which this
  // app's OKLCH-based theme doesn't define, so axis/grid/tooltip would
  // otherwise render with no visible color at all. Overriding with this
  // app's own tokens throughout instead.
  const axisClasses = {
    rule: 'stroke-border',
    tick: 'stroke-border',
    tickLabel: 'fill-muted-foreground text-[10px]',
    label: 'fill-muted-foreground text-xs'
  };

  // Plain numbers where they read well, scientific where output spans orders of magnitude (see formatNumber).
  const tickFormat = (value: unknown) => formatNumber(value, 4);
  // The tooltip is for reading values - layerchart's default rounds small ones to 0.0.
  const tooltipFormat = (value: unknown) => formatNumber(value, 5);

  const showLegend = $derived(legend && series.length > 1);
  // Wide left side for scientific ticks ("1.2e+5"); the bottom fits ticks plus the x-axis title. The legend sits
  // above the plot (at the bottom it covered the x-axis title), so reserve a row for it there.
  const chartPadding = $derived({ top: showLegend ? 28 : 8, right: 16, bottom: 40, left: 64 });
</script>

<div class="relative flex h-[28rem] w-full flex-col {className}">
  {#if xDomain}
    <button
      type="button"
      onclick={() => (xDomain = undefined)}
      class="border-border bg-background/90 text-muted-foreground hover:text-foreground absolute top-2 right-2 z-10 rounded border px-2 py-1 text-xs"
    >
      Reset zoom
    </button>
  {/if}
  <LineChart
    data={[]}
    x="x"
    y="y"
    series={lcSeries}
    legend={showLegend}
    points={false}
    ontooltipclick={(_e, { data }) => onxclick?.(Number(data?.x))}
    bind:xDomain
    padding={chartPadding}
    brush={{
      // Default brush styling relies on @layerstack/tailwind tokens this
      // app's OKLCH theme doesn't define (same issue worked around for
      // axis/grid/tooltip above), so the drag-selection rectangle rendered
      // with no visible fill/stroke at all. Use this app's own tokens.
      classes: {
        range: 'fill-primary/15 stroke-primary',
        handle: 'bg-primary'
      }
    }}
    props={{
      xAxis: { label: xLabel, classes: axisClasses, format: tickFormat, tickOcclusion: true },
      yAxis: { label: yLabel, classes: axisClasses, format: tickFormat, tickOcclusion: true },
      grid: { class: 'stroke-border/40' },
      rule: { class: 'stroke-border' },
      legend: {
        placement: 'top',
        classes: { root: 'text-xs shrink-0', label: 'text-muted-foreground text-xs' }
      },
      tooltip: {
        header: { format: tooltipFormat },
        item: { format: tooltipFormat },
        root: {
          class:
            'rounded-md border border-border bg-popover text-popover-foreground shadow-md px-2 py-1.5 text-xs'
        }
      }
    }}
  />
</div>
