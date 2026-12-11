<!-- AM additions below the results view: hot spots per layer, the program lines behind them (with the source
     around the clicked range), a node probe and the downloadable hot spot report files. Only rendered by
     ResultsView for licensed deployments and results with a Layer field. -->
<script lang="ts">
  import { getNodeHistory, getPerihubResultFile } from '$lib/client';
  import type { AmReport, LineRange, NodeHistory } from '$lib/client';
  import { api } from '$lib/api/client';
  import { modelStore } from '$lib/stores/model-store.svelte';
  import { layerSeries, reportSummary, sourceWindow, worstLayers } from '$lib/utils/am-report';
  import type { LayerMeasure } from '$lib/utils/am-report';
  import { formatNumber } from '$lib/utils/number-format';
  import { downloadFile } from '$lib/utils/download';
  import { notify } from '$lib/utils/notify';
  import SeriesLineChart from '$lib/components/views/SeriesLineChart.svelte';
  import CodeBlock from '$lib/components/views/CodeBlock.svelte';

  interface Props {
    report: AmReport | null;
    runId?: string | null;
    probe: [number, number, number] | null;
    onlayer: (layer: number) => void;
    onrange: (range: LineRange) => void;
  }

  let { report, runId, probe, onlayer, onrange }: Props = $props();

  const modelData = $derived(modelStore.modelData);
  const series = $derived(report ? layerSeries(report) : null);
  // One measure at a time: percent and temperature difference don't share an axis.
  let measure = $state<LayerMeasure>('flagged');
  const MEASURES: { value: LayerMeasure; label: string }[] = [
    { value: 'flagged', label: 'Flagged nodes (%)' },
    { value: 'exceedance', label: 'Max. HDT exceedance' }
  ];
  const measureLabel = $derived(MEASURES.find((m) => m.value === measure)!.label);
  const worst = $derived(report ? worstLayers(report, measure) : []);

  let selected = $state<LineRange | null>(null);
  let program: string[] | undefined;
  let source = $state<{ start: number; text: string } | null>(null);

  async function showSource(range: LineRange) {
    onrange(range);
    selected = range;
    const file = modelData.model.meshFile;
    if (!file) return (source = null);
    try {
      program ??= (
        await api.get<string>(
          `/workspaces/${encodeURIComponent(modelStore.selectedModel.file)}/${encodeURIComponent(modelData.model.modelFolderName)}/files/${encodeURIComponent(file)}`,
          { responseType: 'text' }
        )
      ).data.split('\n');
      source = sourceWindow(program, range.first_line, range.last_line);
    } catch {
      source = null;
    }
  }

  let history = $state<NodeHistory | null>(null);
  $effect(() => {
    const [x, y, z] = probe ?? [];
    if (x === undefined) return;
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

<div data-testid="am-results-panel" class="border-border flex flex-col gap-3 border-t p-2 text-sm">
  {#if report}
    <p data-testid="am-summary" class="text-muted-foreground text-xs">{reportSummary(report)}</p>
  {/if}
  {#if series && series.layer.length}
    <div class="grid gap-3 md:grid-cols-2">
      <div>
        <div class="flex items-center justify-between gap-2">
          <span class="font-medium">Per layer</span>
          <div
            class="border-border flex rounded border text-xs"
            role="group"
            aria-label="Layer measure"
          >
            {#each MEASURES as m (m.value)}
              <button
                type="button"
                aria-pressed={measure === m.value}
                class="px-2 py-0.5 {measure === m.value ? 'bg-muted font-medium' : ''}"
                onclick={() => (measure = m.value)}>{m.label}</button
              >
            {/each}
          </div>
        </div>
        <SeriesLineChart
          class="h-56!"
          xLabel="Layer (click to show)"
          yLabel={measureLabel}
          series={[
            {
              name: measureLabel,
              x: series.layer,
              y: measure === 'flagged' ? series.flaggedPct : series.maxExceedance
            }
          ]}
          onxclick={(layer) => Number.isFinite(layer) && onlayer(Math.round(layer))}
        />
        {#if worst.length}
          <div class="flex flex-wrap items-center gap-1">
            <span class="text-muted-foreground text-xs">Worst:</span>
            {#each worst as l (l.layer)}
              <button
                type="button"
                class="border-border hover:bg-muted rounded border px-2 py-0.5 text-xs"
                onclick={() => onlayer(l.layer)}
              >
                Layer {l.layer}: {formatNumber(l.value, 3)}{measure === 'flagged' ? ' %' : ''}
              </button>
            {/each}
          </div>
        {/if}
      </div>
      <div>
        <div class="font-medium">Node probe</div>
        {#if history}
          <SeriesLineChart class="h-56!" xLabel="Time" yLabel="Temperature" series={probeSeries} />
        {:else}
          <p class="text-muted-foreground text-xs">Click a node in the 3D view.</p>
        {/if}
      </div>
    </div>
  {/if}

  {#if report?.ranges.length}
    <div>
      <div class="font-medium">Program lines behind flagged nodes</div>
      <div class="flex flex-wrap gap-1">
        {#each report.ranges as r (`${r.layer}-${r.first_line}`)}
          <button
            type="button"
            class="border-border hover:bg-muted rounded border px-2 py-0.5 text-xs {selected === r
              ? 'bg-muted'
              : ''}"
            onclick={() => showSource(r)}
          >
            Lines {r.first_line}-{r.last_line} (layer {r.layer}, {r.nodes} nodes, max {+r.max_exceedance.toPrecision(
              3
            )})
          </button>
        {/each}
      </div>
      {#if source}
        <div class="text-muted-foreground mt-1 text-xs">Program from line {source.start}</div>
        <CodeBlock value={source.text} editable={false} class="max-h-48" />
      {/if}
    </div>
  {/if}

  {#if report?.files.length && runId}
    <div class="flex flex-wrap items-center gap-2">
      <span class="font-medium">Reports</span>
      {#each report.files as file (file)}
        <button type="button" class="text-primary underline" onclick={() => download(file)}
          >{file}</button
        >
      {/each}
    </div>
  {/if}
</div>
