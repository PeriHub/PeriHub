import { getPerihubModelConfig, getPerihubModelParams, listPerihubModels } from '$lib/client';
import type { ModelData } from '$lib/client';
import { modelStore } from '$lib/stores/model-store.svelte';
import { notify } from './notify';

/**
 * Fetches `modelFile`'s config and valves from the backend and applies them
 * to modelStore, tagging modelDataFile/modelParamsFile so modelNeedsRefresh()
 * can tell them apart from a stale cache or one left over from a different
 * model. Used both for the explicit "Reset Data" action and for switching
 * the selected model, so both paths end up with the same, actually-correct
 * state instead of switching models only refreshing valves and silently
 * leaving the previous model's config in place until a manual reset.
 * Only for predefined/own models: the backend has no config for an uploaded mesh's workspace (see isPredefined).
 */
export function refreshModelFromBackend(modelFile: string) {
  // A response arriving after another model was selected or started belongs to the old one.
  const stale = () => modelStore.selectedModel.file !== modelFile;
  getPerihubModelConfig({ modelName: modelFile })
    .then((response) => {
      if (stale()) return;
      const data = JSON.parse(JSON.stringify(response));
      modelStore.modelData = { ...modelStore.modelData, ...data } as ModelData;
      modelStore.pristine = JSON.stringify(modelStore.modelData);
      modelStore.modelDataFile = modelFile;
    })
    .catch((error) => notify.apiError(error));

  getPerihubModelParams({ modelName: modelFile })
    .then((response) => {
      if (stale()) return;
      modelStore.modelParams = structuredClone(response);
      modelStore.modelParamsFile = modelFile;
    })
    .catch((error) => notify.apiError(error));
}

/** Whether the backend has a model of this name, as opposed to the workspace of an uploaded mesh. The mesh source
 *  can't tell: G-code examples such as the default PeriHubLogo are predefined models with an uploaded mesh. */
export async function isPredefined(modelFile: string): Promise<boolean> {
  try {
    return (await listPerihubModels()).some((m) => m.file === modelFile);
  } catch {
    return false;
  }
}

/**
 * True when modelData/modelParams weren't fetched for `modelFile` yet - i.e.
 * this is the first visit ever (nothing cached), or localStorage's
 * selectedModel and modelData/modelParams have drifted apart between
 * sessions. False once they already match, so a page reload won't discard
 * in-progress edits by refetching on every mount.
 */
export function modelNeedsRefresh(modelFile: string) {
  return modelStore.modelDataFile !== modelFile || modelStore.modelParamsFile !== modelFile;
}
