import type { ModelData, Valves, ListPerihubModelsResponse } from '$lib/client';
import { $Valves as ValvesSchema } from '$lib/client';
import defaultModel from '../../../backend/app/assets/default_model.json';
import { isCurrentShape } from '$lib/utils/model-shape';
import { notify } from '$lib/utils/notify';

function browser() {
  return typeof window !== 'undefined';
}

// Opened on a first visit. The logo is an additive model, which PeriLab only runs with a license.
const START_MODEL = { title: 'Dogbone', file: 'Dogbone' };
const LICENSED_START_MODEL = { title: 'PeriHub Logo', file: 'PeriHubLogo' };

class ModelStore {
  modelData = $state<ModelData>(structuredClone(defaultModel) as ModelData);
  availableModels = $state<ListPerihubModelsResponse>([]);
  // @ts-expect-error the generated schema's `example` is typed loosely
  modelParams = $state<Valves>({ ...ValvesSchema.example });
  selectedModel = $state<{ title: string; file: string }>({ ...START_MODEL });
  // Which model's config/valves are currently loaded into modelData /
  // modelParams (null until a real fetch happens - the schema `example`
  // defaults above never set these). Compared against selectedModel.file
  // by utils/modelSync.ts to tell a genuinely stale/mismatched cache apart
  // from one that's already correct for the selected model, so a page
  // reload can auto-refresh only when it actually needs to, without
  // clobbering in-progress edits on every load.
  modelDataFile = $state<string | null>(null);
  modelParamsFile = $state<string | null>(null);
  // modelData (as JSON) as it was last loaded from the defaults or the backend: still equal = nothing to lose when
  // replacing it. Not saved, so after a reload an unchanged model counts as edited.
  pristine = JSON.stringify(defaultModel);

  // Load the saved values; anything not saved falls back to the defaults.
  initialiseStore() {
    if (!browser()) return;

    this.modelData = structuredClone(defaultModel) as ModelData;
    const modelData = localStorage.getItem('modelData');
    if (modelData) {
      const parsed = JSON.parse(modelData);
      // Pre-`params` configs (no compatibility): start from the default instead of a half-broken form.
      if (isCurrentShape(parsed)) {
        this.modelData = parsed;
      } else {
        notify.negative('Saved in an older PeriHub format – not supported anymore');
      }
    }
    const selectedModel = localStorage.getItem('selectedModel');
    this.selectedModel = selectedModel
      ? structuredClone(JSON.parse(selectedModel))
      : { ...START_MODEL };
    const modelParams = localStorage.getItem('modelParams');
    this.modelParams = modelParams
      ? structuredClone(JSON.parse(modelParams))
      : { ...ValvesSchema.example };
    this.modelDataFile = localStorage.getItem('modelDataFile');
    this.modelParamsFile = localStorage.getItem('modelParamsFile');
  }

  /** With the additive license, a first visit (no model loaded yet) starts with the logo. */
  useLicensedStart() {
    if (!this.modelDataFile && this.selectedModel.file === START_MODEL.file) {
      this.selectedModel = { ...LICENSED_START_MODEL };
    }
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
      localStorage.setItem('modelData', JSON.stringify(modelStore.modelData));
    });
    $effect(() => {
      localStorage.setItem('modelParams', JSON.stringify(modelStore.modelParams));
    });
    $effect(() => {
      localStorage.setItem('selectedModel', JSON.stringify(modelStore.selectedModel));
    });
    $effect(() => {
      if (modelStore.modelDataFile) {
        localStorage.setItem('modelDataFile', modelStore.modelDataFile);
      }
    });
    $effect(() => {
      if (modelStore.modelParamsFile) {
        localStorage.setItem('modelParamsFile', modelStore.modelParamsFile);
      }
    });
  });
}
