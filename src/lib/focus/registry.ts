/** Every focus found in this folder, and the selected one. */
import { focusStore } from '$lib/stores/focus-store.svelte';
import { modelStore } from '$lib/stores/model-store.svelte';
import { viewStore } from '$lib/stores/view-store.svelte';
import type { Focus, Level } from './types';

const modules = import.meta.glob<{ default: Focus }>(['./*/index.ts', './ee/*/index.ts'], {
  eager: true
});

export const FOCUSES: readonly Focus[] = Object.values(modules)
  .map((m) => m.default)
  .sort((a, b) => a.order - b.order);

const GENERAL = FOCUSES.find((f) => f.id === 'general')!;

export const availableFocuses = () => FOCUSES.filter((f) => f.available?.() ?? true);

/** The selected focus. General while the saved one isn't available (no licence, guest); the choice stays saved. */
export const currentFocus = (): Focus =>
  availableFocuses().find((f) => f.id === focusStore.id) ?? GENERAL;

export const currentLevel = (): Level =>
  focusStore.levels[currentFocus().id] ?? currentFocus().defaultLevel;

export const modelFits = () => currentFocus().model?.fits(modelStore.modelData) ?? true;

/** Decides sections, parameters and viewer tabs: General until the open model fits the selected focus. */
export const setupFocus = (): Focus => (modelFits() ? currentFocus() : GENERAL);

/** The selected focus's results panel, while the results view shows a result it can handle. */
export const resultsPanel = () => {
  const panel = currentFocus().resultsPanel;
  const fields = viewStore.resultsFields;
  return panel && fields && panel.when(fields) ? panel : null;
};

/** The focus that created the open model, whichever focus is selected now. */
export const owningFocus = () =>
  FOCUSES.find((f) => f.model && f.model.file === modelStore.selectedModel.file);
