<script lang="ts">
  import { onMount } from 'svelte';
  import { Area, Circle, LineChart, Rule, Text } from 'layerchart';
  import { getPrognosisEnergy } from '$lib/client';
  import { notify } from '$lib/utils/notify';
  import {
    axisClasses,
    gridClasses,
    PALETTE,
    tooltipRootClass
  } from '$lib/components/views/SeriesLineChart.svelte';

  let data = $state<{ date: Date; share: number }[]>([]);
  const now = new Date();
  const color = PALETTE[3]!; // the palette's green
  const time = (d: Date | number) =>
    new Date(d).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  // The greenest time still ahead to run a job: what people look for here.
  const peak = $derived(
    data.reduce<(typeof data)[number] | undefined>(
      (b, d) => (d.date >= now && (!b || d.share > b.share) ? d : b),
      undefined
    )
  );

  onMount(async () => {
    try {
      // response is { "<UTC ISO time>": percent renewable share }
      const response = (await getPrognosisEnergy()) as Record<string, number>;
      data = Object.entries(response).map(([time, share]) => ({
        date: new Date(time),
        share
      }));
    } catch (error) {
      notify.apiError(error);
    }
  });
</script>

<div class="h-full min-h-64 w-full p-2">
  <LineChart
    {data}
    x="date"
    y="share"
    yDomain={[0, null]}
    yPadding={[0, 24]}
    series={[{ key: 'share', label: 'Renewable share (%)', color }]}
    points={false}
    rule={false}
    grid={{ x: true, y: true }}
    props={{
      xAxis: { format: time, classes: axisClasses },
      yAxis: { classes: axisClasses },
      grid: { classes: gridClasses },
      spline: { strokeWidth: 2 },
      tooltip: { header: { format: time }, root: { class: tooltipRootClass } }
    }}
  >
    <svelte:fragment slot="belowMarks">
      <Area y0={() => 0} y1="share" fill={color} fillOpacity={0.12} />
    </svelte:fragment>
    <svelte:fragment slot="aboveMarks" let:xScale let:yScale let:width>
      <Rule x={now} class="stroke-foreground/60 [stroke-dasharray:4_3]" />
      {#if peak}
        {@const nearRight = xScale(peak.date) > width - 120}
        <Circle
          cx={xScale(peak.date)}
          cy={yScale(peak.share)}
          r={4.5}
          class="fill-background stroke-2"
          stroke={color}
        />
        <Text
          x={xScale(peak.date) + (nearRight ? -8 : 8)}
          y={yScale(peak.share) - 8}
          textAnchor={nearRight ? 'end' : 'start'}
          value="greenest ahead {Math.round(peak.share)} % at {time(peak.date)}"
          class="fill-foreground font-mono text-[11px]"
        />
      {/if}
    </svelte:fragment>
  </LineChart>
</div>
