import type { Focus } from '../types';

export default {
  id: 'general',
  label: 'General',
  order: 0,
  defaultLevel: 'expert',
  basicSections: [
    'model',
    'discretization',
    'blocks',
    'material',
    'damage',
    'boundaryConditions',
    'output',
    'solver'
  ]
} satisfies Focus;
