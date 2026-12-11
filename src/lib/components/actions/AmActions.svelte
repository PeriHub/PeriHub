<!-- Left-column header of /am: drop a G-code / KUKA program, get recommended mesh settings,
     pick the process and a material preset. Generate mesh (ModelActions) and Run (ViewActions)
     are the same components /perihub uses. -->
<script lang="ts">
  import { onMount } from 'svelte';
  import { storageKey } from '$lib/utils/storage-key';
  import { goto } from '$app/navigation';
  import { ExternalLink, FileUp } from 'lucide-svelte';
  import { api } from '$lib/api/client';
  import { inspectToolpath, listLibraryItems } from '$lib/client';
  import type { Discretization, LibraryItemOut, Recommendation } from '$lib/client';
  import { modelStore } from '$lib/stores/model-store.svelte';
  import { viewStore } from '$lib/stores/view-store.svelte';
  import { bus } from '$lib/utils/bus';
  import { notify } from '$lib/utils/notify';
  import {
    amModelData,
    applyPreset,
    applyRecommendation,
    changeProcess,
    goldakDefaults
  } from '$lib/utils/am-deck';
  import { meshTypeFromFilename } from '$lib/utils/mesh-file';
  import defaultModel from '../../../../backend/app/assets/default_model.json';
  import ModelActions from '$lib/components/actions/ModelActions.svelte';
  import Select from '$lib/components/ui/Select.svelte';
  import Label from '$lib/components/ui/Label.svelte';
  import Button from '$lib/components/ui/Button.svelte';

  const AM_MODEL = { title: 'AM print', file: 'AmPrint' };
  type Process = 'Simple' | 'Goldak';

  // The workspace itself is switched by routes/am/+page.svelte: this component is mounted once per layout
  // branch in WorkspaceShell, so a viewport resize across the breakpoint destroys one instance after creating the next.
  if (!modelStore.modelData.additive?.length) {
    modelStore.selectedModel = { ...AM_MODEL };
    modelStore.modelData = amModelData($state.snapshot(modelStore.modelData), 'Simple');
  }

  const model = $derived(modelStore.modelData.model);
  const process = $derived(
    (modelStore.modelData.additive?.[0]?.params?.['Additive Model'] as Process) ?? 'Simple'
  );

  let dragOver = $state(false);
  let busy = $state(false);
  let fileInput = $state<HTMLInputElement>();
  let recommendation = $state<Recommendation | null>(null);
  let presets = $state<LibraryItemOut[]>([]);
  let presetId = $state('');

  // Kept across reloads (like the deck itself): without them a process change after a reload loses Horizon etc.
  const REC_KEY = storageKey('am', 'recommendation');
  const PRESET_KEY = storageKey('am', 'presetId');
  function remember() {
    if (recommendation) localStorage.setItem(REC_KEY, JSON.stringify(recommendation));
    else localStorage.removeItem(REC_KEY);
    if (presetId) localStorage.setItem(PRESET_KEY, presetId);
    else localStorage.removeItem(PRESET_KEY);
  }
  function forget() {
    recommendation = null;
    presetId = '';
    remember();
  }
  onMount(() => {
    try {
      recommendation = JSON.parse(localStorage.getItem(REC_KEY) ?? 'null');
    } catch {
      recommendation = null;
    }
    presetId = localStorage.getItem(PRESET_KEY) ?? '';
    // "Reset to model defaults" rebuilds the deck without them.
    bus.on('resetData', forget);
    return () => bus.off('resetData', forget);
  });

  listLibraryItems({ kind: 'material' })
    .then((items) => (presets = items.filter((i) => i.tags?.includes('am'))))
    .catch((error) => notify.apiError(error));

  const hint = $derived(
    recommendation
      ? [
          `Recommended: sampling ${Number(recommendation.sampling.toPrecision(4))}, ${recommendation.expected_nodes} nodes`,
          recommendation.width_guessed ? 'strand width guessed from the layer height' : '',
          recommendation.capped ? `sampling raised to stay within the node limit` : ''
        ]
          .filter(Boolean)
          .join(' · ')
      : ''
  );

  async function uploadAndInspect(file: File | undefined) {
    if (!file) return;
    const type = meshTypeFromFilename(file.name);
    if (type !== 'gcode' && type !== 'kuka') {
      notify.negative(`${file.name} is not a G-code (.gcode) or KUKA (.src) program`);
      return;
    }
    busy = true;
    try {
      const { file: name } = modelStore.selectedModel;
      const folder = model.modelFolderName;
      const form = new FormData();
      form.append('files', file);
      await api.post(
        `/workspaces/${encodeURIComponent(name)}/${encodeURIComponent(folder)}/files`,
        form
      );
      model.meshSource = 'upload';
      model.meshFile = file.name;
      const data = modelStore.modelData;
      if (!data.discretization) data.discretization = { params: {} } as Discretization;
      data.discretization.discType = type;
      data.discretization.gcode ??= { params: {} };
      viewStore.toolpath = null;
      forget();
      viewStore.viewId = 'model';

      const result = await inspectToolpath({
        requestBody: { model_name: name, model_folder_name: folder, file_name: file.name }
      });
      recommendation = result.recommendation;
      remember();
      applyRecommendation(modelStore.modelData, recommendation, currentPreset());
      viewStore.toolpath = (result.info.paths as typeof viewStore.toolpath) ?? null;
      bus.emit('getStatus' as never);
    } catch (error) {
      notify.apiError(error);
    }
    busy = false;
  }

  function selectPreset(id: string) {
    presetId = id;
    remember();
    const item = currentPreset();
    if (!item) return;
    applyPreset(modelStore.modelData, item);
    // The Goldak laser power depends on the preset's print temperature.
    if (recommendation) goldakDefaults(modelStore.modelData, $state.snapshot(recommendation), item);
  }

  function currentPreset() {
    return $state.snapshot(presets.find((p) => p.id === presetId));
  }

  // The process changes the additive entry; rebuild the deck, then re-apply what came from outside it.
  function selectProcess(next: Process) {
    modelStore.modelData = changeProcess(
      $state.snapshot(modelStore.modelData),
      next,
      recommendation ? $state.snapshot(recommendation) : null,
      currentPreset()
    );
  }

  function openInFullEditor() {
    const stored = localStorage.getItem('modelData');
    if (
      stored &&
      stored !== JSON.stringify(defaultModel) &&
      !confirm('This replaces the model in the PeriHub editor. Continue?')
    ) {
      return;
    }
    modelStore.copyTo('');
    goto('/perihub');
  }
</script>

<div class="border-border space-y-3 border-b p-3">
  <button
    type="button"
    disabled={busy}
    onclick={() => fileInput?.click()}
    ondragover={(e) => {
      e.preventDefault();
      dragOver = true;
    }}
    ondragleave={() => (dragOver = false)}
    ondrop={(e) => {
      e.preventDefault();
      dragOver = false;
      uploadAndInspect(e.dataTransfer?.files[0]);
    }}
    class="flex w-full flex-col items-center gap-1 rounded-md border-2 border-dashed px-3 py-4 text-center text-sm transition-colors {dragOver
      ? 'border-primary bg-primary/5'
      : 'border-input hover:bg-muted/50'}"
  >
    <FileUp class="text-muted-foreground h-5 w-5" />
    <span>
      {busy
        ? 'Reading program…'
        : (model.meshFile ?? 'Drop a G-code / KUKA program or click to choose')}
    </span>
    <span class="text-muted-foreground text-xs">.gcode, .src</span>
  </button>
  <input
    bind:this={fileInput}
    type="file"
    class="hidden"
    accept=".gcode,.src"
    onchange={(e) => {
      const input = e.target as HTMLInputElement;
      uploadAndInspect(input.files?.[0]);
      input.value = '';
    }}
  />
  {#if hint}
    <p class="text-muted-foreground text-xs" role="status">{hint}</p>
  {/if}

  <div class="flex flex-wrap gap-3">
    <div class="min-w-32 flex-1 space-y-1">
      <Label for="am-process">Process</Label>
      <Select
        id="am-process"
        value={process}
        onchange={(e) => selectProcess((e.currentTarget as HTMLSelectElement).value as Process)}
      >
        <option value="Simple">Simple</option>
        <option value="Goldak">Goldak</option>
      </Select>
    </div>
    <div class="min-w-32 flex-1 space-y-1">
      <Label for="am-preset">Material preset</Label>
      <Select
        id="am-preset"
        value={presetId}
        onchange={(e) => selectPreset((e.currentTarget as HTMLSelectElement).value)}
      >
        <option value="">None</option>
        {#each presets as preset (preset.id)}
          <option value={preset.id}>{preset.name}</option>
        {/each}
      </Select>
    </div>
  </div>

  <Button variant="ghost" size="sm" onclick={openInFullEditor}>
    <ExternalLink class="h-4 w-4" />
    Open in full editor
  </Button>
</div>

<ModelActions />
