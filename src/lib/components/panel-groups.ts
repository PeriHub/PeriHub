import type { Component } from 'svelte';
import {
  Box,
  Grid3x3,
  Wrench,
  Flame,
  Layers,
  Scissors,
  Grid2x2,
  Boxes,
  Waypoints,
  Filter,
  LogOut,
  Calculator,
  BarChart3
} from 'lucide-svelte';
import type { BoundaryConditions, Contact, Deviations, Model, ModelData } from '$lib/client';

import ModelSettings from '$lib/components/expansions/Model.svelte';
import DiscretizationSettings from '$lib/components/expansions/Discretization.svelte';
import MaterialSettings from '$lib/components/expansions/Material.svelte';
import ThermalSettings from '$lib/components/expansions/Thermal.svelte';
import AdditiveSettings from '$lib/components/expansions/Additive.svelte';
import DamageSettings from '$lib/components/expansions/Damage.svelte';
import BlocksSettings from '$lib/components/expansions/Blocks.svelte';
import ContactSettings from '$lib/components/expansions/Contact.svelte';
import BoundaryConditionsSettings from '$lib/components/expansions/BoundaryConditions.svelte';
import BondFilterSettings from '$lib/components/expansions/BondFilters.svelte';
import OutputSettings from '$lib/components/expansions/Output.svelte';
import SolverSettings from '$lib/components/expansions/Solver.svelte';
import DeviationsSettings from '$lib/components/expansions/Deviations.svelte';

// Data-driven panel config instead of 14 hand-copied AccordionItems with a
// matching hand-counted key list. Adding, removing, or reordering a
// section is now a one-line change here instead of needing to keep the
// markup, the initial open/closed state, and openHidePanels() all in sync.
//
// `schema`/`schemaKind` say how to check "is this section's required data
// filled in", read straight from the backend's OpenAPI schema (see
// $lib/utils/schemaValidation.ts) rather than a second hand-maintained
// list of required fields that could drift from support/base_models.py.
export interface PanelSection {
  key: string;
  label: string;
  icon: Component;
  component: Component;
  schema: string;
  schemaKind: 'object' | 'array';
  field: keyof ModelData;
  /** "In use" test for optional object sections that are always present (see sectionStatus). */
  isUsed?: (data: never) => boolean;
  /** Extra completeness check beyond the schema's required fields (see sectionStatus). */
  isReady?: (data: never) => boolean;
  visible?: () => boolean;
}

export interface PanelGroup {
  key: string;
  label: string;
  sections: PanelSection[];
}

// Grouped instead of one flat 14-item list: related settings are easier
// to scan for and find when they're under a heading, and it cuts down how
// much a user has to scroll past to reach e.g. "Solver".
export const PANEL_GROUPS: PanelGroup[] = [
  {
    key: 'geometry',
    label: 'Geometry',
    sections: [
      {
        key: 'model',
        label: 'Model',
        icon: Box as unknown as Component,
        component: ModelSettings,
        schema: 'Model',
        schemaKind: 'object',
        field: 'model',
        // An uploaded-mesh model is only complete once the mesh is there.
        isReady: (m: Model) => m.meshSource !== 'upload' || !!m.meshFile
      },
      {
        key: 'discretization',
        label: 'Discretization',
        icon: Grid3x3 as unknown as Component,
        component: DiscretizationSettings,
        schema: 'Discretization',
        schemaKind: 'object',
        field: 'discretization'
      },
      {
        key: 'blocks',
        label: 'Blocks',
        icon: Grid2x2 as unknown as Component,
        component: BlocksSettings,
        schema: 'Block',
        schemaKind: 'array',
        field: 'blocks'
      }
    ]
  },
  {
    key: 'physics',
    label: 'Physics',
    sections: [
      {
        key: 'material',
        label: 'Material',
        icon: Wrench as unknown as Component,
        component: MaterialSettings,
        schema: 'Material',
        schemaKind: 'array',
        field: 'materials'
      },
      {
        key: 'thermal',
        label: 'Thermal',
        icon: Flame as unknown as Component,
        component: ThermalSettings,
        schema: 'ThermalModel',
        schemaKind: 'array',
        field: 'thermal'
      },
      {
        key: 'additive',
        label: 'Additive',
        icon: Layers as unknown as Component,
        component: AdditiveSettings,
        schema: 'AdditiveModel',
        schemaKind: 'array',
        field: 'additive'
      },
      {
        key: 'damage',
        label: 'Damage Models',
        icon: Scissors as unknown as Component,
        component: DamageSettings,
        schema: 'Damage',
        schemaKind: 'array',
        field: 'damages'
      },
      {
        key: 'contact',
        label: 'Contact',
        icon: Boxes as unknown as Component,
        component: ContactSettings,
        schema: 'Contact',
        schemaKind: 'object',
        field: 'contact',
        isUsed: (contact: Contact) => !!contact.contactModels?.length
      }
    ]
  },
  {
    key: 'simulation',
    label: 'Simulation',
    sections: [
      {
        key: 'boundaryConditions',
        label: 'Boundary Conditions',
        icon: Waypoints as unknown as Component,
        component: BoundaryConditionsSettings,
        schema: 'BoundaryConditions',
        schemaKind: 'object',
        field: 'boundaryConditions',
        isUsed: (bc: BoundaryConditions) => !!bc.conditions?.length
      },
      {
        key: 'bondFilters',
        label: 'Bond Filters',
        icon: Filter as unknown as Component,
        component: BondFilterSettings,
        schema: 'BondFilters',
        schemaKind: 'array',
        field: 'bondFilters'
      },
      {
        key: 'output',
        label: 'Output',
        icon: LogOut as unknown as Component,
        component: OutputSettings,
        schema: 'Output',
        schemaKind: 'array',
        field: 'outputs'
      },
      {
        key: 'solver',
        label: 'Solver',
        icon: Calculator as unknown as Component,
        component: SolverSettings,
        schema: 'Solver',
        schemaKind: 'array',
        field: 'solvers'
      },
      {
        key: 'deviations',
        label: 'Deviations',
        icon: BarChart3 as unknown as Component,
        component: DeviationsSettings,
        schema: 'Deviations',
        schemaKind: 'object',
        field: 'deviations',
        isUsed: (deviations: Deviations) => deviations.enabled
      }
    ]
  }
];

const section = (key: string): PanelSection => {
  const found = PANEL_GROUPS.flatMap((g) => g.sections).find((s) => s.key === key);
  if (!found) throw new Error(`unknown panel section: ${key}`);
  return found;
};

// The /am page: the AM-relevant sections only, reusing the objects above.
export const AM_PANEL_GROUPS: PanelGroup[] = [
  {
    key: 'am',
    label: 'AM',
    sections: ['discretization', 'blocks', 'thermal', 'additive'].map(section)
  },
  { key: 'simulation', label: 'Simulation', sections: ['output', 'solver'].map(section) }
];
