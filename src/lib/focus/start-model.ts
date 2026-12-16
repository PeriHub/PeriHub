import { modelStore } from '$lib/stores/model-store.svelte';
import type { FocusModel } from './types';

/** Replace the open model with a fresh one for a focus. Asks first unless the open one is an unchanged predefined
 *  model; returns false if the user declined. */
export function startModel(model: FocusModel): boolean {
  const plain = JSON.stringify(modelStore.modelData);
  if (
    plain !== modelStore.pristine &&
    !confirm(
      'This replaces the open model. Save it as JSON first if you want to keep it. Continue?'
    )
  ) {
    return false;
  }
  modelStore.selectedModel = { title: model.title, file: model.file };
  modelStore.modelData = model.create(JSON.parse(plain));
  // The backend has no config or valves for it: mark both as loaded.
  modelStore.modelDataFile = model.file;
  modelStore.modelParamsFile = model.file;
  return true;
}
