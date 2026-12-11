<script lang="ts" module>
  // Fixed order, checked for colour-blind separation and contrast on the light and dark surfaces
  // (dataviz validate_palette.js). Keep in sync with backend/app/support/model/perihub.mplstyle.
  export const PALETTE = ['#0a6e9e', '#c08a12', '#7a5bb0', '#4f8a2e', '#c2417f', '#6b6f12'];

  // LayerChart's own default styling leans on @layerstack/tailwind's design tokens (surface-*, color-primary as a
  // bare HSL triplet), which this app's OKLCH-based theme doesn't define, so axis/grid/tooltip would otherwise render
  // with no visible color at all. Overriding with this app's own tokens throughout instead.
  // "Quiet grid" style, shared by every chart in the app: no axis lines or ticks, only the grid both ways.
  export const axisClasses = {
    rule: 'hidden',
    tick: 'hidden',
    tickLabel: 'fill-muted-foreground font-mono text-[10px]',
    label: 'fill-muted-foreground text-xs'
  };
  export const gridClasses = { line: 'stroke-border/60' };
  export const tooltipRootClass =
    'rounded-md border border-border bg-popover text-popover-foreground shadow-md px-2 py-1.5 text-xs';
</script>

<script lang="ts">
  import { Area, Circle, LineChart, Text } from 'layerchart';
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

  // Plain numbers where they read well, scientific where output spans orders of magnitude (see formatNumber).
  const tickFormat = (value: unknown) => formatNumber(value, 4);
  // The tooltip is for reading values - layerchart's default rounds small ones to 0.0.
  const tooltipFormat = (value: unknown) => formatNumber(value, 5);

  // The leading visible series is filled down to 0 and its largest |y| marked: the value people look for (peak
  // force, max). "Visible" so both follow the legend toggles.
  type Point = { x: number; y: number };
  const peakOf = (data: Point[]) =>
    data.reduce<Point | undefined>(
      (best, p) => (Number.isFinite(p.y) && (!best || Math.abs(p.y) > Math.abs(best.y)) ? p : best),
      undefined
    );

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
    rule={false}
    yPadding={[0, 24]}
    xPadding={[0, 6]}
    grid={{ x: true, y: true }}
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
      grid: { classes: gridClasses },
      spline: { strokeWidth: 2 },
      legend: {
        placement: 'top',
        classes: { root: 'text-xs shrink-0', label: 'text-muted-foreground text-xs' }
      },
      tooltip: {
        header: { format: tooltipFormat },
        item: { format: tooltipFormat },
        root: {
          class: tooltipRootClass
        }
      }
    }}
  >
    <svelte:fragment slot="belowMarks" let:visibleSeries>
      {@const lead = visibleSeries[0] as (typeof lcSeries)[number] | undefined}
      {#if lead}
        <Area data={lead.data} y0={() => 0} y1="y" fill={lead.color} fillOpacity={0.12} />
      {/if}
    </svelte:fragment>
    <svelte:fragment slot="aboveMarks" let:xScale let:yScale let:width let:visibleSeries>
      {@const lead = visibleSeries[0] as (typeof lcSeries)[number] | undefined}
      {@const peak = lead && peakOf(lead.data)}
      {#if peak}
        {@const nearRight = xScale(peak.x) > width - 80}
        <Circle
          cx={xScale(peak.x)}
          cy={yScale(peak.y)}
          r={4.5}
          class="fill-background stroke-2"
          stroke={lead?.color}
        />
        <Text
          x={xScale(peak.x) + (nearRight ? -8 : 8)}
          y={yScale(peak.y) - 8}
          textAnchor={nearRight ? 'end' : 'start'}
          value="max {tickFormat(peak.y)}"
          class="fill-foreground font-mono text-[11px]"
        />
      {/if}
    </svelte:fragment>
  </LineChart>
</div>
