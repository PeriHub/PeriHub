import type { ModelData } from '$lib/client';
import { publicConfig } from '$lib/config';
import { authStore } from '$lib/stores/auth-store.svelte';
import defaultModel from '../../../../../backend/app/assets/default_model.json';
import type { Focus } from '../../types';
import AmActions from './AmActions.svelte';
import AmResultsPanel from './AmResultsPanel.svelte';
import { amModelData } from './am-deck';

export default {
  id: 'am',
  label: 'Additive manufacturing',
  order: 10,
  // UX only - the /am endpoints enforce licence, login and non-guest.
  // `ready` is set once publicConfig (not reactive) has loaded.
  available: () => authStore.ready && publicConfig.amEnabled && !authStore.isGuest,
  defaultLevel: 'basic',
  setup: AmActions,
  basicSections: ['discretization', 'blocks', 'thermal', 'additive', 'output', 'solver'],
  coveredSections: ['model'],
  basicParams: [
    'Heat Deflection Temperature',
    'HDT Overprints',
    'HDT Band Lower',
    'HDT Band Upper',
    'Maximum Print Speed',
    'Laser Power'
  ],
  // The mesh always comes from an uploaded program, which the preview can't draw.
  hiddenViews: ['image'],
  resultsPanel: {
    label: 'Hot spots',
    component: AmResultsPanel,
    when: (fields) => fields.includes('Layer')
  },
  model: {
    title: 'AM print',
    file: 'AmPrint',
    needs: 'additive setup',
    fits: (data) => !!data.additive?.length,
    create: (data) =>
      amModelData(
        structuredClone(defaultModel) as ModelData,
        data.additive?.[0]?.params?.['Additive Model'] === 'Goldak' ? 'Goldak' : 'Simple'
      )
  }
} satisfies Focus;
