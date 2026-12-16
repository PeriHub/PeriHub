import type { Component } from 'svelte';
import type { ModelData } from '$lib/client';
import type { SectionKey } from '$lib/components/panel-groups';

export type Level = 'basic' | 'expert';

/** Props the workspace passes to a focus's input types. */
export interface SetupProps {
  /** Replace the open model with a fresh one for this focus; false if the user declined. */
  startModel: () => boolean;
}

/** Props the lower viewer (TextComp) passes to a focus's results panel. */
export interface ResultsPanelProps {
  runId?: string | null;
  /** Node last clicked in the 3D view. */
  probe: [number, number, number] | null;
  /** Show only this layer. */
  onlayer: (layer: number) => void;
  /** The panel knows how many layers the result has. */
  onlayermax: (max: number) => void;
}

/** The kind of model a focus needs; it can create one when the open model doesn't fit. */
export interface FocusModel {
  title: string;
  /** Workspace name of the models it creates. */
  file: string;
  /** What is missing when the open model doesn't fit, e.g. "additive setup". */
  needs: string;
  fits: (data: ModelData) => boolean;
  /** A fresh deck; `data` is the open model (a plain object), for settings worth keeping. */
  create: (data: ModelData) => ModelData;
}

/**
 * A use case of the PeriHub workspace (like an Abaqus suite): its input types, what Basic shows of the input deck,
 * and its results view. Add one as `src/lib/focus/<id>/index.ts` (licensed: `src/lib/focus/ee/<id>/index.ts`) with a
 * default export; registry.ts finds it.
 */
export interface Focus {
  id: string;
  label: string;
  /** Position in the selector; General (0) is first. */
  order: number;
  /** Licence / role check; missing = always available. */
  available?: () => boolean;
  defaultLevel: Level;
  /** Input types, shown above the model toolbar. */
  setup?: Component<SetupProps>;
  /** Section keys (panel-groups.ts) Basic always shows; other sections appear once the model uses them. */
  basicSections: readonly SectionKey[];
  /** Sections `setup` takes care of: hidden in Basic. */
  coveredSections?: readonly SectionKey[];
  /** Optional PeriLab keys Basic shows although they aren't set. */
  basicParams?: readonly string[];
  /** Viewer tabs (ViewComp) that make no sense here. */
  hiddenViews?: readonly string[];
  /** An extra tab next to Input / Log while the results view is open. */
  resultsPanel?: {
    label: string;
    component: Component<ResultsPanelProps>;
    /** `fields`: the result variables of the open output. */
    when: (fields: readonly string[]) => boolean;
  };
  model?: FocusModel;
}
