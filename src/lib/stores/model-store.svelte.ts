import type { ModelData, Valves, ListPerihubModelsResponse } from '$lib/client';
import { $Valves as ValvesSchema } from '$lib/client';
import defaultModel from '../../../backend/app/assets/default_model.json';
import { isCurrentShape } from '$lib/utils/model-shape';
import { notify } from '$lib/utils/notify';
import { storageKey } from '$lib/utils/storage-key';

function browser() {
  return typeof window !== 'undefined';
}

class ModelStore {
  modelData = $state<ModelData>(structuredClone(defaultModel) as ModelData);
  availableModels = $state<ListPerihubModelsResponse>([]);
  // @ts-expect-error the generated schema's `example` is typed loosely
  modelParams = $state<Valves>({ ...ValvesSchema.example });
  selectedModel = $state<{ title: string; file: string }>({
    title: 'PeriHub Logo',
    file: 'PeriHubLogo'
  });
  // Which model's config/valves are currently loaded into modelData /
  // modelParams (null until a real fetch happens - the schema `example`
  // defaults above never set these). Compared against selectedModel.file
  // by utils/modelSync.ts to tell a genuinely stale/mismatched cache apart
  // from one that's already correct for the selected model, so a page
  // reload can auto-refresh only when it actually needs to, without
  // clobbering in-progress edits on every load.
  modelDataFile = $state<string | null>(null);
  modelParamsFile = $state<string | null>(null);

  // Separate saved state per page: '' = /perihub, 'am' = /am (see utils/storage-key.ts).
  // Deliberately not $state: during a page navigation the new page and the old page's teardown both call
  // useWorkspace(), and a $state write is not yet visible to the other one (it would switch back and load the
  // wrong state). Switching always replaces modelData, which is what re-runs the persistence effects.
  workspace: '' | 'am' = '';

  // Load the current workspace's saved values; anything not saved falls back to the defaults.
  initialiseStore() {
    if (!browser()) return;
    const get = (key: string) => localStorage.getItem(storageKey(this.workspace, key));

    this.modelData = structuredClone(defaultModel) as ModelData;
    const modelData = get('modelData');
    if (modelData) {
      const parsed = JSON.parse(modelData);
      // Pre-`params` configs (no compatibility): start from the default instead of a half-broken form.
      if (isCurrentShape(parsed)) {
        this.modelData = parsed;
      } else {
        notify.negative('Saved in an older PeriHub format – not supported anymore');
      }
    }
    const selectedModel = get('selectedModel');
    this.selectedModel = selectedModel
      ? structuredClone(JSON.parse(selectedModel))
      : { title: 'PeriHub Logo', file: 'PeriHubLogo' };
    const modelParams = get('modelParams');
    this.modelParams = modelParams
      ? structuredClone(JSON.parse(modelParams))
      : { ...ValvesSchema.example };
    this.modelDataFile = get('modelDataFile');
    this.modelParamsFile = get('modelParamsFile');
  }

  // Switch workspace. Load synchronously right after setting it: the persistence effects only
  // run afterwards, so they see the new workspace together with its own state.
  useWorkspace(name: '' | 'am') {
    if (name === this.workspace) return;
    this.workspace = name;
    this.initialiseStore();
  }

  // Write the current state under another workspace's keys (does not switch).
  copyTo(name: '' | 'am') {
    if (!browser()) return;
    const set = (key: string, value: string | null) => {
      if (value !== null) localStorage.setItem(storageKey(name, key), value);
      else localStorage.removeItem(storageKey(name, key));
    };
    set('modelData', JSON.stringify(this.modelData));
    set('modelParams', JSON.stringify(this.modelParams));
    set('selectedModel', JSON.stringify(this.selectedModel));
    // Mark as already loaded for the selected model: the target must keep this deck, not refetch the
    // (for 'AmPrint' non-existent) backend config over it (see modelNeedsRefresh).
    set('modelDataFile', this.selectedModel.file);
    set('modelParamsFile', this.selectedModel.file);
  }
}

export const modelStore = new ModelStore();

// Restore any cached values BEFORE the persistence effects below are set up.
// Those effects run once immediately on creation (with modelData/modelParams
// still at their default $state values), so without this, that first run
// would overwrite the just-cached localStorage entries with the defaults
// before initialiseStore() (called later, from +layout.svelte's onMount)
// ever gets a chance to read them back.
modelStore.initialiseStore();

// Persist to localStorage whenever modelData/modelParams change, mirroring
// the deep watchers in the old MainLayout.vue.
if (browser()) {
  $effect.root(() => {
    $effect(() => {
      localStorage.setItem(
        storageKey(modelStore.workspace, 'modelData'),
        JSON.stringify(modelStore.modelData)
      );
    });
    $effect(() => {
      localStorage.setItem(
        storageKey(modelStore.workspace, 'modelParams'),
        JSON.stringify(modelStore.modelParams)
      );
    });
    $effect(() => {
      localStorage.setItem(
        storageKey(modelStore.workspace, 'selectedModel'),
        JSON.stringify(modelStore.selectedModel)
      );
    });
    $effect(() => {
      if (modelStore.modelDataFile) {
        localStorage.setItem(
          storageKey(modelStore.workspace, 'modelDataFile'),
          modelStore.modelDataFile
        );
      }
    });
    $effect(() => {
      if (modelStore.modelParamsFile) {
        localStorage.setItem(
          storageKey(modelStore.workspace, 'modelParamsFile'),
          modelStore.modelParamsFile
        );
      }
    });
  });
}
