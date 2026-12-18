<!-- Input types of the AM focus, above the model toolbar: drop a G-code / KUKA program, get recommended mesh
     settings, pick the process and a material preset. Only shown while the open model has an additive setup. -->
<script lang="ts">
  import { onMount } from 'svelte';
  import { FileUp, LoaderCircle } from 'lucide-svelte';
  import { toast } from 'svelte-sonner';
  import { api } from '$lib/api/client';
  import { inspectToolpath, listLibraryItems } from '$lib/client';
  import type { Discretization, LibraryItemOut, Recommendation } from '$lib/client';
  import { modelStore } from '$lib/stores/model-store.svelte';
  import { viewStore } from '$lib/stores/view-store.svelte';
  import { bus } from '$lib/utils/bus';
  import { notify } from '$lib/utils/notify';
  import { isPredefined } from '$lib/utils/modelSync';
  import { applyPreset, applyRecommendation, changeProcess, goldakDefaults } from './am-deck';
  import { meshTypeFromFilename } from '$lib/utils/mesh-file';
  import Select from '$lib/components/ui/Select.svelte';
  import Label from '$lib/components/ui/Label.svelte';
  import type { SetupProps } from '../../types';

  type Process = 'Simple' | 'Goldak';

  let { startModel }: SetupProps = $props();

  const model = $derived(modelStore.modelData.model);
  const process = $derived(
    (modelStore.modelData.additive?.[0]?.params?.['Additive Model'] as Process) ?? 'Simple'
  );

  /** The program and the process change rebuild the deck, which would wreck a predefined example (e.g. the PeriHub
   *  logo) and write into its folder: start an own model first. False if the user declined. */
  async function ensureOwnModel(): Promise<boolean> {
    return !(await isPredefined(modelStore.selectedModel.file)) || startModel();
  }

  let dragOver = $state(false);
  let busy = $state(false);
  let fileInput = $state<HTMLInputElement>();
  let presets = $state<LibraryItemOut[]>([]);

  // What came from outside the deck, kept across reloads: a process change rebuilds the deck and re-applies it.
  // Only valid for the model and program it was made for - the open model may change without this component.
  interface Applied {
    for: string;
    recommendation: Recommendation | null;
    presetId: string;
  }
  const APPLIED_KEY = 'am:applied';
  const appliedFor = () => `${modelStore.selectedModel.file}/${model.meshFile ?? ''}`;
  function loadApplied(): Applied | null {
    try {
      return JSON.parse(localStorage.getItem(APPLIED_KEY) ?? 'null');
    } catch {
      return null;
    }
  }
  let applied = $state.raw(loadApplied());
  const current = $derived(applied?.for === appliedFor() ? applied : null);
  const recommendation = $derived(current?.recommendation ?? null);
  const presetId = $derived(current?.presetId ?? '');
  function remember(change: Partial<Omit<Applied, 'for'>>) {
    applied = { recommendation, presetId, ...change, for: appliedFor() };
    localStorage.setItem(APPLIED_KEY, JSON.stringify(applied));
  }
  function forget() {
    applied = null;
    localStorage.removeItem(APPLIED_KEY);
  }
  onMount(() => {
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
    if (!(await ensureOwnModel())) {
      busy = false;
      return;
    }
    // In the corner until it is done: the G-code preview shows up long before PeriLab has read the program.
    const progress = toast.loading(`Uploading ${file.name}…`);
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

      toast.loading('Reading the program: mesh and time step…', { id: progress });
      const result = await inspectToolpath({
        requestBody: { model_name: name, model_folder_name: folder, file_name: file.name }
      });
      remember({ recommendation: result.recommendation });
      applyRecommendation(modelStore.modelData, result.recommendation, currentPreset());
      viewStore.toolpath = (result.info.paths as typeof viewStore.toolpath) ?? null;
      bus.emit('getStatus' as never);
      toast.success(`${file.name} is read`, { id: progress, description: hint });
    } catch (error) {
      toast.dismiss(progress);
      notify.apiError(error);
    }
    busy = false;
  }

  function selectPreset(id: string) {
    remember({ presetId: id });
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
  async function selectProcess(select: HTMLSelectElement) {
    const next = select.value as Process;
    if (!(await ensureOwnModel())) {
      select.value = process;
      return;
    }
    modelStore.modelData = changeProcess(
      $state.snapshot(modelStore.modelData),
      next,
      recommendation ? $state.snapshot(recommendation) : null,
      currentPreset()
    );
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
    class="flex w-full flex-col items-center gap-1 rounded-md border-2 border-dashed px-3 py-4 text-center text-sm transition-colors {dragOver ||
    busy
      ? 'border-primary bg-primary/5'
      : 'border-input hover:bg-muted/50'}"
  >
    {#if busy}
      <LoaderCircle class="text-primary h-5 w-5 animate-spin" />
    {:else}
      <FileUp class="text-muted-foreground h-5 w-5" />
    {/if}
    <span class={busy ? 'font-medium' : ''}>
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
        onchange={(e) => selectProcess(e.currentTarget as HTMLSelectElement)}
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
</div>
