import type { LibraryItemOut, ModelData, Recommendation } from '$lib/client';

/** HDT result fields. Mirrors `HDT_FIELDS` in backend/app/ee/am.py; confirmed with PeriLab nightly d7798444f. */
export const HDT_FIELDS = ['HDT Exceedance', 'HDT Critical', 'HDT Duration'] as const;

type Am = { block?: object; thermal?: object; additive?: object };

/** A print-simulation deck from `base` (a plain object - pass `$state.snapshot(...)`): one uploaded-mesh block,
 *  one thermal and one additive entry, the additive + thermal solver, and an Exodus output with the AM fields.
 *  Everything that referenced the old blocks (boundary conditions, computes, damages, bond filters) is dropped. */
export function amModelData(base: ModelData, process: 'Simple' | 'Goldak'): ModelData {
  const d = structuredClone(base);
  const thermal = {
    name: 'Thermal',
    thermalModelsId: 1,
    params: { 'Thermal Model': 'Thermal Flow+Heat Transfer', Type: 'Bond based' }
  };
  const additive = { name: 'Additive', additiveModelId: 1, params: { 'Additive Model': process } };
  d.model.meshSource = 'upload';
  d.thermal = [thermal];
  d.additive = [additive];
  d.blocks = [
    {
      blocksId: 1,
      name: 'block_1',
      show: true,
      params: { 'Thermal Model': thermal.name, 'Additive Model': additive.name }
    }
  ] as ModelData['blocks'];
  d.materials = []; // thermal-only: density / heat capacity are block params
  d.damages = [];
  d.bondFilters = [];
  d.computes = [];
  d.boundaryConditions = { conditions: [] };
  // Damage / stress / strain keys would need models this deck no longer has.
  /* eslint-disable @typescript-eslint/no-unused-vars */
  const {
    'Damage Models': _dm,
    'Calculate von Mises stress': _vm,
    'Calculate Strain': _cs,
    ...solverParams
  } = (d.solvers[0]?.params ?? {}) as Record<string, unknown>;
  /* eslint-enable @typescript-eslint/no-unused-vars */
  d.solvers = [
    {
      ...d.solvers[0],
      params: {
        ...solverParams,
        'Additive Models': true,
        'Thermal Models': true,
        'Material Models': false
      }
    }
  ] as ModelData['solvers'];
  d.outputs = [
    {
      outputsId: 1,
      name: 'Output1',
      selectedOutputs: [
        'Temperature',
        'Active',
        'Layer',
        'Source_Line',
        'Activation_Time',
        ...HDT_FIELDS
      ],
      params: { 'Output File Type': 'Exodus', 'Number of Output Steps': 100 }
    }
  ];
  return d;
}

/** Write the recommended mesh and run settings (from `/am/inspect`) into the deck; `preset` sizes the Goldak power. */
export function applyRecommendation(
  modelData: ModelData,
  r: Recommendation,
  preset?: LibraryItemOut
): void {
  const disc = (modelData.discretization ??= { params: {} } as NonNullable<
    ModelData['discretization']
  >);
  const gcode = (disc.gcode ??= { params: {} } as NonNullable<typeof disc.gcode>);
  gcode.params = { ...gcode.params, Sampling: r.sampling, Width: r.width, Height: r.height };
  for (const block of modelData.blocks) block.params = { ...block.params, Horizon: r.horizon };
  for (const solver of modelData.solvers) {
    solver.params = { ...solver.params, 'Final Time': r.final_time };
    solver.solverOptions = { ...solver.solverOptions, 'Fixed dt': r.fixed_dt };
  }
  for (const output of modelData.outputs ?? []) {
    output.params = { ...output.params, 'Number of Output Steps': r.output_steps };
  }
  goldakDefaults(modelData, r, preset);
}

/** PeriLab warns when the Goldak source moves more than 0.25 Front Length (= Source Half Width) per step. 0.2 leaves
 *  room for moves faster than the program's average speed. */
const GOLDAK_STEP = 0.2;

/** Goldak keys the program already determines: source half width / depth from the strand, activation temperature
 *  from the environment, a time step short enough for the moving source, and - with a preset - the laser power that
 *  heats the extruded strand from activation to print temperature: P = rho cp w h v (T_print - T_act) / eta.
 *  Does nothing for other processes. */
export function goldakDefaults(
  modelData: ModelData,
  r: Recommendation,
  preset?: LibraryItemOut
): void {
  const add = modelData.additive?.[0];
  if (add?.params?.['Additive Model'] !== 'Goldak') return;
  const env = (modelData.thermal?.[0]?.params as Record<string, unknown> | undefined)?.[
    'Environmental Temperature'
  ];
  const activation = Number(add.params['Activation Temperature'] ?? env ?? 298.15);
  const efficiency = Number(add.params['Absorption Efficiency'] ?? 0.5);
  const halfWidth = r.width / 2;
  const speed = r.sampling / r.fixed_dt; // average print speed: fixed_dt prints one node of `sampling`
  add.params = {
    ...add.params,
    'Source Half Width': halfWidth,
    'Source Depth': r.height,
    'Activation Temperature': activation,
    'Absorption Efficiency': efficiency
  };
  const presetAdditive = ((preset?.properties ?? {}) as { am?: Am }).am?.additive as
    Record<string, number> | undefined;
  const printTemp = presetAdditive?.['Print Temperature'];
  const block = modelData.blocks[0]?.params as Record<string, unknown> | undefined;
  if (printTemp !== undefined && block?.Density && block['Specific Heat Capacity']) {
    add.params['Laser Power'] =
      (Number(block.Density) *
        Number(block['Specific Heat Capacity']) *
        r.width *
        r.height *
        speed *
        (printTemp - activation)) /
      efficiency;
  }
  const dt = Math.min(r.fixed_dt, (GOLDAK_STEP * halfWidth) / speed);
  for (const solver of modelData.solvers) {
    solver.solverOptions = { ...solver.solverOptions, 'Fixed dt': dt };
  }
}

/** Rebuild the deck for another process and re-apply the preset and recommendation that came from outside it. */
export function changeProcess(
  base: ModelData,
  process: 'Simple' | 'Goldak',
  rec: Recommendation | null,
  preset: LibraryItemOut | undefined
): ModelData {
  const d = amModelData(base, process);
  if (preset) applyPreset(d, preset);
  if (rec) applyRecommendation(d, rec, preset);
  return d;
}

/** Apply an AM material preset: its block/thermal/additive keys merged into the deck (no material model - AM decks
 *  are thermal-only). Existing keys (e.g. the user's `Additive Model`) not named by the preset are kept. */
export function applyPreset(modelData: ModelData, item: LibraryItemOut): void {
  const am = ((item.properties ?? {}) as { am?: Am }).am ?? {};
  for (const block of modelData.blocks) block.params = { ...block.params, ...am.block };
  const merge = (list: { params?: Record<string, unknown> }[] | undefined, extra?: object) => {
    if (list?.[0]) list[0].params = { ...list[0].params, ...extra };
  };
  merge(modelData.thermal, am.thermal);
  // Print Temperature and the HDT band belong to Simple only (Goldak has no such keys).
  const goldak = Object.fromEntries(
    Object.entries(am.additive ?? {}).filter(
      ([k]) => k !== 'Print Temperature' && !k.startsWith('HDT ')
    )
  );
  const isGoldak = modelData.additive?.[0]?.params?.['Additive Model'] === 'Goldak';
  merge(modelData.additive, isGoldak ? goldak : am.additive);
}
