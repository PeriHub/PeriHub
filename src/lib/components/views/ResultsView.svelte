<script lang="ts">
  import { onMount, onDestroy, tick } from 'svelte';
  import { Dialog, Popover } from 'bits-ui';
  import {
    RotateCw,
    Maximize,
    ImageDown,
    SkipBack,
    Rewind,
    Pause,
    Play,
    FastForward,
    SkipForward,
    Settings,
    LoaderCircle
  } from 'lucide-svelte';
  import { modelStore } from '$lib/stores/model-store.svelte';
  import { defaultStore } from '$lib/stores/default-store.svelte';
  import { viewStore } from '$lib/stores/view-store.svelte';
  import { notify } from '$lib/utils/notify';
  import { bus } from '$lib/utils/bus';
  import { nodeSpacing } from '$lib/utils/node-spacing';
  import axios from 'axios';
  import { api } from '$lib/api/client';
  import { parseResultsFrame, type ResultsFrame } from '$lib/utils/results-frame';
  import Button, { buttonVariants } from '$lib/components/ui/Button.svelte';
  import Select from '$lib/components/ui/Select.svelte';
  import Input from '$lib/components/ui/Input.svelte';
  import Label from '$lib/components/ui/Label.svelte';
  import VerticalColoredLegend from '$lib/components/views/VerticalColoredLegend.svelte';
  import ResultsScene from '$lib/components/views/ResultsScene.svelte';
  import CameraViewMenu from '$lib/components/three/CameraViewMenu.svelte';
  import Toggle from '$lib/components/ui/Toggle.svelte';
  import { drawColorBar } from '$lib/components/three/colorTransfer';
  import { downloadFile } from '$lib/utils/download';
  import { resultsPanel } from '$lib/focus/registry';

  const modelData = $derived(modelStore.modelData);

  const AXIS_OPTIONS = ['X', 'Y', 'Z', 'Magnitude'];
  const FILTER_OPTIONS = ['Active', 'Temperature', 'Displacements', 'Damage'];

  const modelParams = $state({
    variable: 'Displacements',
    axis: 'Magnitude',
    displFactor: 1,
    step: 1,
    numberOfSteps: 100,
    // Additive (G-code) models keep every node of the final part in the mesh; unprinted ones stay at 0 K, so
    // filtering by Temperature shows the part as printed so far.
    filter: modelStore.modelData.additive?.length ? 'Temperature' : '',
    colorBarMin: null as number | null,
    colorBarMax: null as number | null
  });
  let variableOptions = $state<string[]>(['Displacements', 'Damage', 'Forces', 'Temperature']);

  // Only these have an axis to choose.
  let vectors = $state<string[]>([]);

  // Printed parts (a Layer field): show the layers up to / only the chosen one, and optionally only the
  // HDT-critical nodes.
  const CRITICAL = 'HDT Critical';
  let layerMode = $state<'off' | 'upTo' | 'only'>('off');
  let layer = $state(1);
  let criticalOnly = $state(false);
  const hasLayer = $derived(variableOptions.includes('Layer'));
  const hasCritical = $derived(variableOptions.includes(CRITICAL));
  // Known once the results panel has read it; until then the layer is typed instead of picked on a slider.
  const layerMax = $derived(viewStore.resultsLayerMax);

  function rangeParams() {
    if (!hasLayer) return {};
    if (layerMode === 'off') return {};
    return {
      range_variable: 'Layer',
      range_min: layerMode === 'only' ? layer : undefined,
      range_max: layer
    };
  }

  let resolution = $state(8);
  let radius = $state(0.2);
  let dxValue = $state(0.2);
  let multiplier = $state(100);
  // Dark legend labels on light backgrounds (Rec. 709 luma of the hex).
  const legendLabelColor = $derived.by(() => {
    const [r, g, b] = [1, 3, 5].map((i) => parseInt(viewStore.sceneBackground.slice(i, i + 2), 16));
    return 0.2126 * r! + 0.7152 * g! + 0.0722 * b! > 140 ? '#1f2328' : 'white';
  });
  // Raw, not deep $state: a proxy per element would make every read in the render loop slow.
  let pointString = $state.raw<ArrayLike<number>>(new Float32Array([1, 0, 0]));
  let blockIdString = $state.raw<ArrayLike<number>>(new Float32Array([0]));
  let modelLoading = $state(false);
  let stepLoading = $state(false);
  let maxValue = $state(100);
  let minValue = $state(0);
  let time = $state(0);
  let playing = $state(false);
  const selectClass = 'h-8 w-auto max-w-44 py-0 text-xs';
  const popoverClass =
    'border-border bg-popover text-popover-foreground z-50 rounded-md border p-3 shadow-md';

  let debounceTimer: ReturnType<typeof setTimeout> | undefined;

  let dialogScreenshot = $state(false);
  let screenshotColorBar = $state(true);
  let screenshotTransparent = $state(false);

  function saveScreenshot() {
    dialogScreenshot = false;
    const image = scene?.snapshot(screenshotTransparent);
    if (!image) return;
    if (screenshotColorBar) {
      const scale = image.width / (viewport?.clientWidth || image.width);
      drawColorBar(image, minValue, maxValue, legendLabelColor, scale);
    }
    const name = `${modelStore.selectedModel.file}_${modelData.model.modelFolderName}_${modelParams.variable}_step${modelParams.step}.png`;
    image.toBlob((blob) => blob && downloadFile(name, blob));
  }

  let scene: ResultsScene | undefined = $state();
  let viewport: HTMLDivElement | undefined = $state();

  const sphereRadius = $derived((radius * multiplier) / 100);

  // Frames of the current variable/axis/filter/... by step, so stepping back or replaying needs no request.
  // ponytail: LRU by Map insertion order, ~1 MB per frame at the 50k node cap.
  const CACHE_SIZE = 30;
  // Minimum time per frame while playing.
  const FRAME_MS = 200;
  const cache = new Map<number, Promise<ResultsFrame>>();
  let controller = new AbortController();
  // The step the view should end up on; responses for other steps are dropped.
  let wantedStep = 0;
  let spacingKnown = false;

  function loadFrame(step: number): Promise<ResultsFrame> {
    let frame = cache.get(step);
    if (frame) cache.delete(step);
    else
      frame = api
        .get<ArrayBuffer>('/results/points', {
          params: {
            model_name: modelStore.selectedModel.file,
            model_folder_name: modelData.model.modelFolderName,
            output: modelData.outputs[0]!.name,
            axis: modelParams.axis,
            step,
            displ_factor: modelParams.displFactor,
            variable: modelParams.variable,
            // At step 1 (time 0) nothing is printed yet - the filter would hide every node.
            filter:
              criticalOnly && hasCritical
                ? CRITICAL
                : modelData.additive?.length && step === 1
                  ? ''
                  : modelParams.filter,
            ...rangeParams(),
            color_bar_min: modelParams.colorBarMin ?? undefined,
            color_bar_max: modelParams.colorBarMax ?? undefined,
            run_id: defaultStore.status.run_id
          },
          responseType: 'arraybuffer',
          signal: controller.signal
        })
        .then((response) => parseResultsFrame(response.data));
    const pending = frame;
    // Failed loads are retried on the next visit.
    pending.catch(() => cache.get(step) === pending && cache.delete(step));
    cache.set(step, pending);
    if (cache.size > CACHE_SIZE) cache.delete(cache.keys().next().value!);
    return pending;
  }

  function applyFrame(frame: ResultsFrame) {
    pointString = frame.points;
    blockIdString = frame.values;
    // Spacing barely moves between steps but costs O(100 n), so only after a reload.
    if (!spacingKnown) {
      dxValue = nodeSpacing(frame.points);
      radius = parseFloat(dxValue.toFixed(3));
      spacingKnown = true;
    }
    maxValue = frame.maxValue;
    minValue = frame.minValue;
    variableOptions = frame.variables;
    vectors = frame.vectors;
    viewStore.resultsFields = frame.variables;
    // The backend falls back to the first variable when the requested one is missing - mirror that here.
    if (!variableOptions.includes(modelParams.variable))
      modelParams.variable = variableOptions[0] ?? modelParams.variable;
    // While a run is going the file grows: a cached frame's count is older than a fresh one's. reload() resets it.
    modelParams.numberOfSteps = Math.max(modelParams.numberOfSteps, frame.numberOfSteps);
    time = frame.time;
  }

  // Nothing loads a frame at the last step, so while the run is going ask for the current one again now and then
  // (the backend re-syncs an external run at most every 30 s) - its count lets the slider move on.
  const GROWING_MS = 15000;
  $effect(() => {
    if (!defaultStore.status.submitted) return;
    const timer = setInterval(() => {
      if (playing || stepLoading || modelParams.step < modelParams.numberOfSteps) return;
      cache.delete(modelParams.step);
      void showStep();
    }, GROWING_MS);
    return () => clearInterval(timer);
  });

  async function notifyError(error: unknown) {
    // With responseType arraybuffer, the JSON error body arrives as an ArrayBuffer too.
    const body = (error as { response?: { data?: unknown } }).response?.data;
    let detail = '';
    if (body instanceof ArrayBuffer) {
      try {
        detail = JSON.parse(new TextDecoder().decode(body)).detail ?? '';
      } catch {
        /* not JSON */
      }
    }
    notify.negative(detail || 'Loading results failed');
  }

  // Shows modelParams.step; the previous frame stays visible until the new one is there.
  async function showStep(loading = false) {
    const step = modelParams.step;
    wantedStep = step;
    modelLoading = loading;
    stepLoading = true;
    try {
      const frame = await loadFrame(step);
      if (step !== wantedStep) return;
      applyFrame(frame);
      if (step < modelParams.numberOfSteps) loadFrame(step + 1);
    } catch (error) {
      if (!axios.isCancel(error) && step === wantedStep) await notifyError(error);
    } finally {
      if (step === wantedStep) modelLoading = stepLoading = false;
    }
  }

  // Variable, axis, filter, ... changed: every cached or in-flight frame is stale.
  async function reload() {
    controller.abort();
    controller = new AbortController();
    cache.clear();
    spacingKnown = false;
    modelParams.numberOfSteps = 0; // a new run or variable may have fewer steps
    await showStep(true);
  }

  function debouncedReload() {
    clearTimeout(debounceTimer);
    debounceTimer = setTimeout(reload, 500);
  }

  // Waits for each frame, so a slow connection slows playback down instead of piling up requests.
  async function play() {
    playing = true;
    while (playing && modelParams.step < modelParams.numberOfSteps) {
      modelParams.step += 1;
      await Promise.all([showStep(), new Promise((resolve) => setTimeout(resolve, FRAME_MS))]);
    }
    playing = false;
  }

  function pause() {
    playing = false;
  }

  async function backward() {
    if (modelParams.step > 1) {
      modelParams.step -= 1;
      await showStep();
    }
  }

  async function fastBackward() {
    modelParams.step = 1;
    await showStep();
  }

  async function forward() {
    if (modelParams.step < modelParams.numberOfSteps) {
      modelParams.step += 1;
      await showStep();
    }
  }

  async function fastForward() {
    modelParams.step = modelParams.numberOfSteps;
    await showStep();
  }

  // Run finished: reload first (number_of_steps grew while it ran, cached frames may be stale), then jump to the
  // final step.
  async function refreshResults() {
    await reload();
    await fastForward();
  }

  function showLayer(n: number) {
    layerMode = 'only';
    layer = n;
    void reload();
  }

  // The focus's results panel (lower viewer) shows the node; WorkspaceShell expands the pane if it is collapsed.
  function pickNode(node: [number, number, number]) {
    viewStore.resultsProbe = node;
    viewStore.textId = 'results';
  }

  onMount(async () => {
    bus.on('refreshResults' as never, refreshResults);
    bus.on('showLayer', showLayer);
    // Just the data load - ResultsScene/Canvas handles its own sizing
    // (including the tab-mounted-but-hidden case), so no ResizeObserver
    // bookkeeping is needed here any more.
    await reload();
    // After data + tick, the scene ref and Three.js camera/controls are
    // ready — reset the camera so each tab visit starts at a clean framing
    // rather than restoring the user's last view.
    await tick();
    scene?.resetCamera();
  });

  onDestroy(() => {
    bus.off('refreshResults' as never, refreshResults);
    bus.off('showLayer', showLayer);
    viewStore.resultsFields = viewStore.resultsProbe = viewStore.resultsLayerMax = null;
    playing = false;
    controller.abort();
    clearTimeout(debounceTimer);
  });
</script>

<div class="relative flex h-full flex-col overflow-hidden">
  <div class="relative min-h-0 flex-1" bind:this={viewport}>
    <ResultsScene
      bind:this={scene}
      points={pointString}
      values={blockIdString}
      radius={sphereRadius}
      {resolution}
      {minValue}
      {maxValue}
      onpick={resultsPanel() ? pickNode : undefined}
    />

    <!-- What is shown, in one row over the 3D view; everything rarely changed is behind the gear. The row itself
         lets clicks through to the view. -->
    <div
      class="pointer-events-none absolute inset-x-2 top-2 flex items-start justify-between gap-2"
    >
      <div
        class="border-border bg-background/90 pointer-events-auto flex min-w-0 flex-wrap items-center gap-1 rounded-md border p-0.5 shadow-sm backdrop-blur-sm"
      >
        <Select
          id="results-variable"
          class={selectClass}
          aria-label="Variable"
          title="Variable"
          bind:value={modelParams.variable}
          onchange={reload}
        >
          {#each variableOptions as option (option)}
            <option value={option}>{option}</option>
          {/each}
        </Select>
        {#if vectors.includes(modelParams.variable)}
          <Select
            id="results-axis"
            class={selectClass}
            aria-label="Axis"
            title="Component of the vector"
            bind:value={modelParams.axis}
            onchange={reload}
          >
            {#each AXIS_OPTIONS as option (option)}
              <option value={option}>{option}</option>
            {/each}
          </Select>
        {/if}
        {#if hasLayer}
          <Select
            id="results-layer-mode"
            class={selectClass}
            aria-label="Layers"
            title="Layers"
            bind:value={layerMode}
            onchange={reload}
          >
            <option value="off">All layers</option>
            <option value="upTo">Up to layer</option>
            <option value="only">Only layer</option>
          </Select>
          {#if layerMode !== 'off'}
            {#if layerMax}
              <input
                id="results-layer"
                type="range"
                min="1"
                max={layerMax}
                step="1"
                aria-label="Layer number"
                bind:value={layer}
                oninput={debouncedReload}
                class="accent-primary w-28"
              />
              <span class="pr-1 text-xs tabular-nums">{layer}</span>
            {:else}
              <Input
                id="results-layer"
                class="h-8 w-16 text-xs"
                type="number"
                min="1"
                step="1"
                aria-label="Layer number"
                bind:value={layer}
                oninput={debouncedReload}
              />
            {/if}
          {/if}
        {/if}
        {#if hasCritical}
          <Button
            variant={criticalOnly ? 'default' : 'ghost'}
            size="sm"
            title="Critical nodes only"
            aria-label="Critical nodes only"
            aria-pressed={criticalOnly}
            onclick={() => {
              criticalOnly = !criticalOnly;
              reload();
            }}
          >
            Critical
          </Button>
        {/if}
        <Popover.Root>
          <Popover.Trigger
            class="{buttonVariants({ variant: 'ghost', size: 'icon' })} relative size-8"
            title="View options"
            aria-label={modelParams.filter
              ? `View options, filtered by ${modelParams.filter}`
              : 'View options'}
          >
            <Settings class="h-4 w-4" />
            {#if modelParams.filter}
              <span
                class="bg-primary absolute top-1 right-1 h-2 w-2 rounded-full"
                title="Filtered by {modelParams.filter}"
              ></span>
            {/if}
          </Popover.Trigger>
          <Popover.Portal>
            <Popover.Content
              align="start"
              sideOffset={6}
              class="{popoverClass} flex max-h-[var(--bits-popover-content-available-height)] w-56 flex-col gap-2 overflow-y-auto"
            >
              <div>
                <Label for="results-filter">Filter</Label>
                <Select id="results-filter" bind:value={modelParams.filter} onchange={reload}>
                  <option value="">-</option>
                  {#each FILTER_OPTIONS as option (option)}
                    <option value={option}>{option}</option>
                  {/each}
                </Select>
              </div>
              <div>
                <Label for="results-displ-factor">Displacement factor</Label>
                <Input
                  id="results-displ-factor"
                  type="number"
                  bind:value={modelParams.displFactor}
                  oninput={debouncedReload}
                />
              </div>
              <div>
                <Label for="results-node-size">Node size: {multiplier}%</Label>
                <input
                  id="results-node-size"
                  type="range"
                  min="1"
                  max="200"
                  step="1"
                  bind:value={multiplier}
                  class="accent-primary w-full"
                />
              </div>
              <div>
                <Label for="results-resolution">Resolution: {resolution}</Label>
                <input
                  id="results-resolution"
                  type="range"
                  min="3"
                  max="20"
                  step="1"
                  bind:value={resolution}
                  class="accent-primary w-full"
                />
              </div>
              <div class="flex items-center justify-between gap-2">
                <Label for="results-background">Background</Label>
                <input
                  id="results-background"
                  type="color"
                  bind:value={viewStore.sceneBackground}
                  class="border-border h-7 w-12 cursor-pointer rounded border bg-transparent"
                />
              </div>
            </Popover.Content>
          </Popover.Portal>
        </Popover.Root>
      </div>
      <div
        class="border-border bg-background/90 pointer-events-auto flex shrink-0 rounded-md border p-0.5 shadow-sm backdrop-blur-sm [&_button]:size-8"
      >
        <Button variant="ghost" size="icon" onclick={reload} title="Reload Model">
          <RotateCw class="h-4 w-4" />
        </Button>
        <Button
          variant="ghost"
          size="icon"
          onclick={() => scene?.resetCamera()}
          title="Reset Camera"
        >
          <Maximize class="h-4 w-4" />
        </Button>
        <CameraViewMenu onSelect={(direction) => scene?.fitToPoints(direction)} />
        <Button
          variant="ghost"
          size="icon"
          onclick={() => (dialogScreenshot = true)}
          title="Save screenshot"
        >
          <ImageDown class="h-4 w-4" />
        </Button>
      </div>
    </div>

    <div
      class="border-border bg-background/90 absolute inset-x-2 bottom-2 flex items-center rounded-md border p-0.5 shadow-sm backdrop-blur-sm [&_button]:size-8"
    >
      <Button
        variant="ghost"
        size="icon"
        disabled={modelParams.step === 1}
        onclick={fastBackward}
        title="Fast Backward"
      >
        <SkipBack class="h-4 w-4" />
      </Button>
      <Button variant="ghost" size="icon" onclick={backward} title="Backward">
        <Rewind class="h-4 w-4" />
      </Button>
      {#if playing}
        <Button variant="ghost" size="icon" onclick={pause} title="Pause">
          <Pause class="h-4 w-4" />
        </Button>
      {:else}
        <Button variant="ghost" size="icon" onclick={play} title="Play">
          <Play class="h-4 w-4" />
        </Button>
      {/if}
      <Button variant="ghost" size="icon" onclick={forward} title="Forward">
        <FastForward class="h-4 w-4" />
      </Button>
      <Button
        variant="ghost"
        size="icon"
        disabled={modelParams.step === modelParams.numberOfSteps}
        onclick={fastForward}
        title="Fast Forward"
      >
        <SkipForward class="h-4 w-4" />
      </Button>
      <input
        id="results-step"
        type="range"
        min="0"
        max={modelParams.numberOfSteps}
        step="1"
        aria-label="Time step"
        bind:value={modelParams.step}
        oninput={() => cache.has(modelParams.step) && showStep()}
        onchange={() => showStep()}
        class="accent-primary mx-2 min-w-0 flex-1"
      />
      <span
        class="text-muted-foreground flex shrink-0 items-center gap-1 pr-2 text-xs whitespace-nowrap tabular-nums"
        title="Time step and its simulation time"
      >
        {#if stepLoading}<LoaderCircle class="h-3 w-3 animate-spin" />{/if}
        {modelParams.step} / {modelParams.numberOfSteps} · t = {+time.toPrecision(3)}
      </span>
    </div>

    <!-- Between the camera buttons and the playback bar; shrinks with the view. -->
    <div class="absolute right-2 bottom-14 h-56 max-h-[calc(100%-7rem)]">
      <Popover.Root>
        <Popover.Trigger
          class="focus-visible:ring-ring block h-full cursor-pointer rounded-md focus-visible:ring-2 focus-visible:outline-none"
          title="Set the colour range"
          aria-label="Colour range"
        >
          <VerticalColoredLegend min={minValue} max={maxValue} labelColor={legendLabelColor} />
        </Popover.Trigger>
        <Popover.Portal>
          <Popover.Content side="left" sideOffset={56} class="{popoverClass} w-44 space-y-2">
            <div>
              <Label for="results-max">Max.</Label>
              <Input
                id="results-max"
                type="number"
                placeholder="Auto"
                bind:value={modelParams.colorBarMax}
                oninput={debouncedReload}
              />
            </div>
            <div>
              <Label for="results-min">Min.</Label>
              <Input
                id="results-min"
                type="number"
                placeholder="Auto"
                bind:value={modelParams.colorBarMin}
                oninput={debouncedReload}
              />
            </div>
            <Button
              variant="ghost"
              size="sm"
              disabled={modelParams.colorBarMin == null && modelParams.colorBarMax == null}
              onclick={() => {
                modelParams.colorBarMin = modelParams.colorBarMax = null;
                reload();
              }}
            >
              Reset to auto
            </Button>
          </Popover.Content>
        </Popover.Portal>
      </Popover.Root>
    </div>

    {#if modelLoading}
      <div class="bg-background/40 absolute inset-0 flex items-center justify-center">
        <LoaderCircle class="text-primary h-10 w-10 animate-spin" />
      </div>
    {/if}
  </div>
</div>

<Dialog.Root bind:open={dialogScreenshot}>
  <Dialog.Portal>
    <Dialog.Overlay class="fixed inset-0 z-50 bg-black/50" />
    <Dialog.Content
      class="border-border bg-card fixed top-1/2 left-1/2 z-50 w-[min(92vw,22rem)] -translate-x-1/2 -translate-y-1/2 rounded-xl border p-5 shadow-lg"
    >
      <Dialog.Title class="mb-3 text-lg font-semibold">Save screenshot</Dialog.Title>
      <div class="space-y-3">
        <Toggle bind:checked={screenshotColorBar} label="Color bar" />
        <Toggle bind:checked={screenshotTransparent} label="Transparent background" />
      </div>
      <div class="mt-4 flex justify-end gap-2">
        <Button variant="ghost" onclick={() => (dialogScreenshot = false)}>Cancel</Button>
        <Button onclick={saveScreenshot}>Save PNG</Button>
      </div>
    </Dialog.Content>
  </Dialog.Portal>
</Dialog.Root>
