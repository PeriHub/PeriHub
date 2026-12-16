<!-- AM results in the lower viewer: one plot at a time (hot spots per layer, or a node's temperature) and
     the downloadable hot spot report files. The AM focus's results panel, for results with a Layer field. -->
<script lang="ts">
  import { onMount, untrack } from 'svelte';
  import { getAmReport, getNodeHistory, getPerihubResultFile } from '$lib/client';
  import type { AmReport, NodeHistory } from '$lib/client';
  import { modelStore } from '$lib/stores/model-store.svelte';
  import { layerSeries, reportSummary } from './am-report';
  import { downloadFile } from '$lib/utils/download';
  import { notify } from '$lib/utils/notify';
  import { bus } from '$lib/utils/bus';
  import type { ResultsPanelProps } from '../../types';
  import SeriesLineChart from '$lib/components/views/SeriesLineChart.svelte';

  let { runId, probe, onlayer, onlayermax }: ResultsPanelProps = $props();

  const modelData = $derived(modelStore.modelData);

  let report = $state<AmReport | null>(null);
  let latest = 0;
  async function loadReport() {
    const request = ++latest;
    report = null;
    const loaded = await getAmReport({
      modelName: modelStore.selectedModel.file,
      modelFolderName: modelData.model.modelFolderName,
      output: modelData.outputs[0]!.name,
      runId
    }).catch(() => null);
    if (request !== latest) return;
    report = loaded;
    const max = loaded?.layers.at(-1)?.layer;
    if (max) onlayermax(max);
  }
  $effect(() => {
    void runId; // another run has another report
    untrack(loadReport);
  });
  onMount(() => {
    // The run finished: the report is only complete now.
    bus.on('refreshResults' as never, loadReport);
    return () => bus.off('refreshResults' as never, loadReport);
  });

  const series = $derived(report ? layerSeries(report) : null);
  const PLOTS = [
    { value: 'flagged', label: 'Flagged nodes (%)' },
    { value: 'exceedance', label: 'Max. HDT exceedance' },
    { value: 'probe', label: 'Node temperature' }
  ] as const;
  let plot = $state<(typeof PLOTS)[number]['value']>('flagged');
  const plotLabel = $derived(PLOTS.find((p) => p.value === plot)!.label);

  let history = $state<NodeHistory | null>(null);
  $effect(() => {
    const [x, y, z] = probe ?? [];
    if (x === undefined) return;
    plot = 'probe'; // a clicked node is what the person wants to see now
    let current = true;
    getNodeHistory({
      modelName: modelStore.selectedModel.file,
      modelFolderName: modelData.model.modelFolderName,
      output: modelData.outputs[0]!.name,
      variable: 'Temperature',
      x,
      y: y!,
      z: z!,
      runId
    })
      .then((h) => current && (history = h))
      .catch(() => current && notify.negative('Could not read the node history'));
    return () => (current = false);
  });

  const hdt = $derived(
    Number(
      (modelData.additive?.[0]?.params as Record<string, unknown> | undefined)?.[
        'Heat Deflection Temperature'
      ]
    )
  );
  const probeSeries = $derived.by(() => {
    if (!history) return [];
    const t = history.times;
    const out = [{ name: 'Temperature', x: t, y: history.values }];
    if (Number.isFinite(hdt) && t.length)
      out.push({ name: 'HDT', x: [t[0]!, t.at(-1)!], y: [hdt, hdt] });
    return out;
  });

  async function download(filename: string) {
    try {
      downloadFile(
        filename,
        (await getPerihubResultFile({ runId: runId!, filename })) as string | Blob
      );
    } catch {
      notify.negative('Could not download ' + filename);
    }
  }
</script>

<div data-testid="am-results-panel" class="flex h-full min-h-64 flex-col gap-2 p-2 text-sm">
  <div class="flex flex-wrap items-center justify-between gap-2">
    {#if report}
      <p data-testid="am-summary" class="text-muted-foreground text-xs">{reportSummary(report)}</p>
    {/if}
    <div class="border-border flex rounded border text-xs" role="group" aria-label="Plot">
      {#each PLOTS as p (p.value)}
        <button
          type="button"
          aria-pressed={plot === p.value}
          class="px-2 py-0.5 {plot === p.value ? 'bg-muted font-medium' : ''}"
          onclick={() => (plot = p.value)}>{p.label}</button
        >
      {/each}
    </div>
  </div>

  {#if plot === 'probe'}
    {#if history}
      <SeriesLineChart
        class="h-auto! min-h-0 flex-1"
        xLabel="Time"
        yLabel="Temperature"
        series={probeSeries}
      />
    {:else}
      <p class="text-muted-foreground flex-1 text-xs">Click a node in the 3D view.</p>
    {/if}
  {:else if series?.layer.length}
    <SeriesLineChart
      class="h-auto! min-h-0 flex-1"
      xLabel="Layer (click to show)"
      yLabel={plotLabel}
      series={[
        {
          name: plotLabel,
          x: series.layer,
          y: plot === 'flagged' ? series.flaggedPct : series.maxExceedance
        }
      ]}
      onxclick={(layer) => Number.isFinite(layer) && onlayer(Math.round(layer))}
    />
  {/if}

  {#if report?.files.length && runId}
    <div class="flex flex-wrap items-center gap-2 text-xs">
      <span class="text-muted-foreground">Reports</span>
      {#each report.files as file (file)}
        <button type="button" class="text-primary underline" onclick={() => download(file)}
          >{file}</button
        >
      {/each}
    </div>
  {/if}
</div>
