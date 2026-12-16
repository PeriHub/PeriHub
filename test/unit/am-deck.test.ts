import { describe, expect, it } from 'vitest';
import type { LibraryItemOut, ModelData, Recommendation } from '../../src/lib/client';
import {
  amModelData,
  applyPreset,
  applyRecommendation,
  changeProcess,
  HDT_FIELDS
} from '../../src/lib/focus/ee/am/am-deck';
import defaultModel from '../../backend/app/assets/default_model.json';

const preset: LibraryItemOut = {
  id: 'p1',
  owner_id: 'sys',
  org_id: null,
  team_id: null,
  name: 'PLA',
  visibility: 'public',
  tags: ['am'],
  properties: {
    name: 'PLA',
    params: {},
    am: {
      block: { Density: 1.31e-9, 'Specific Heat Capacity': 1800.0e6 },
      thermal: { 'Thermal Conductivity': 0.12 },
      additive: { 'Print Temperature': 653.15 }
    }
  }
};

function deck(): ModelData {
  return {
    blocks: [
      { name: 'block_1', params: { Material: 'x' } },
      { name: 'block_2', params: {} }
    ],
    materials: [],
    thermal: [{ name: 'T', params: { Type: 'keep' } }],
    additive: [{ name: 'A', params: { 'Additive Model': 'Simple' } }]
  } as unknown as ModelData;
}

describe('applyPreset', () => {
  it('fills block, thermal and additive params and adds no material', () => {
    const d = deck();
    applyPreset(d, preset);
    expect(d.materials).toEqual([]);
    for (const b of d.blocks) expect(b.params).toMatchObject({ Density: 1.31e-9 });
    expect(d.blocks[0].params).toMatchObject({ Material: 'x' });
    expect(d.thermal![0].params).toEqual({ Type: 'keep', 'Thermal Conductivity': 0.12 });
    expect(d.additive![0].params).toEqual({
      'Additive Model': 'Simple',
      'Print Temperature': 653.15
    });
  });

  it('exports the HDT result field names', () => {
    expect(HDT_FIELDS).toEqual(['HDT Exceedance', 'HDT Critical', 'HDT Duration']);
  });
});

describe('amModelData', () => {
  const base = () => structuredClone(defaultModel) as unknown as ModelData;

  it('builds an uploaded-mesh additive deck for the process', () => {
    const d = amModelData(base(), 'Goldak');
    expect(d.model.meshSource).toBe('upload');
    expect(d.additive).toHaveLength(1);
    expect(d.additive![0].params).toEqual({ 'Additive Model': 'Goldak' });
    expect(d.thermal).toHaveLength(1);
    expect(d.thermal![0].params).toMatchObject({
      'Thermal Model': 'Thermal Flow+Heat Transfer',
      Type: 'Bond based'
    });
    expect(d.blocks).toHaveLength(1);
    expect(d.blocks[0].params).toMatchObject({
      'Thermal Model': d.thermal![0].name,
      'Additive Model': d.additive![0].name
    });
  });

  it('switches the solver to additive + thermal and outputs the AM fields', () => {
    const d = amModelData(base(), 'Simple');
    expect(d.solvers).toHaveLength(1);
    expect(d.solvers[0].params).toMatchObject({
      'Additive Models': true,
      'Thermal Models': true,
      'Material Models': false
    });
    expect(d.outputs).toHaveLength(1);
    expect(d.outputs![0].params).toMatchObject({ 'Output File Type': 'Exodus' });
    expect(d.outputs![0].selectedOutputs).toEqual([
      'Temperature',
      'Active',
      'Layer',
      'Source_Line',
      'Activation_Time',
      ...HDT_FIELDS
    ]);
  });

  it('carries no material models (thermal-only deck)', () => {
    expect(amModelData(base(), 'Simple').materials).toEqual([]);
  });

  it('drops what referenced the removed blocks and keeps the mesh', () => {
    const b = base();
    b.model.meshFile = 'part.gcode';
    const d = amModelData(b, 'Simple');
    expect(d.model.meshFile).toBe('part.gcode');
    expect(d.boundaryConditions?.conditions ?? []).toEqual([]);
    expect(d.computes ?? []).toEqual([]);
    expect(d.damages ?? []).toEqual([]);
  });

  it('does not touch its input', () => {
    const b = base();
    amModelData(b, 'Goldak');
    expect(b.blocks.length).toBe(5);
  });
});

describe('Goldak and process change', () => {
  const rec: Recommendation = {
    sampling: 0.8,
    width: 1.6,
    height: 0.8,
    horizon: 2.4,
    final_time: 55,
    output_steps: 100,
    width_guessed: false,
    capped: false,
    expected_nodes: 1000,
    fixed_dt: 0.55
  };
  const base = () => structuredClone(defaultModel) as unknown as ModelData;

  it('prefills source size, activation temperature and efficiency; no power without a preset', () => {
    const d = amModelData(base(), 'Goldak');
    applyRecommendation(d, rec);
    expect(d.additive![0].params).toEqual({
      'Additive Model': 'Goldak',
      'Source Half Width': 0.8,
      'Source Depth': 0.8,
      'Activation Temperature': 298.15,
      'Absorption Efficiency': 0.5
    });
  });

  it('sizes the laser power from the preset and shortens the step for the moving source', () => {
    const d = amModelData(base(), 'Goldak');
    applyPreset(d, preset);
    applyRecommendation(d, rec, preset);
    // v = 0.8 / 0.55; P = rho cp w h v (653.15 - 298.15) / 0.5
    const power = (1.31e-9 * 1800e6 * 1.6 * 0.8 * (0.8 / 0.55) * 355) / 0.5;
    expect(d.additive![0].params!['Laser Power']).toBeCloseTo(power, 6);
    // 0.2 * half width / v: the source moves 0.2 Source Half Width per step
    expect(d.solvers[0].solverOptions!['Fixed dt']).toBeCloseTo(0.11, 9);
  });

  it('uses the thermal Environmental Temperature for activation', () => {
    const d = amModelData(base(), 'Goldak');
    d.thermal![0].params = { ...d.thermal![0].params, 'Environmental Temperature': 310 };
    applyRecommendation(d, rec);
    expect(d.additive![0].params).toMatchObject({ 'Activation Temperature': 310 });
  });

  it('does not prefill for Simple and keeps Print Temperature out of Goldak', () => {
    const s = amModelData(base(), 'Simple');
    applyRecommendation(s, rec);
    expect(s.additive![0].params).toEqual({ 'Additive Model': 'Simple' });
    const g = amModelData(base(), 'Goldak');
    applyPreset(g, preset);
    expect(g.additive![0].params).not.toHaveProperty('Print Temperature');
  });

  it('writes the HDT band for Simple only', () => {
    const p = {
      ...preset,
      properties: {
        am: {
          additive: {
            'Print Temperature': 1,
            'HDT Overprints': 2,
            'HDT Band Lower': 20,
            'HDT Band Upper': 10
          }
        }
      }
    } as LibraryItemOut;
    const s = amModelData(base(), 'Simple');
    applyPreset(s, p);
    expect(s.additive![0].params).toMatchObject({
      'HDT Overprints': 2,
      'HDT Band Lower': 20,
      'HDT Band Upper': 10
    });
    const g = amModelData(base(), 'Goldak');
    applyPreset(g, p);
    expect(g.additive![0].params).toEqual({ 'Additive Model': 'Goldak' });
  });

  it('keeps recommendation, preset and mesh across a process change', () => {
    const b = base();
    b.model.meshFile = 'part.gcode';
    const simple = amModelData(b, 'Simple');
    applyPreset(simple, preset);
    applyRecommendation(simple, rec);
    const d = changeProcess(simple, 'Goldak', rec, preset);
    expect(d.model.meshFile).toBe('part.gcode');
    expect(d.blocks[0].params).toMatchObject({ Horizon: 2.4, Density: 1.31e-9 });
    expect(d.discretization!.gcode!.params).toMatchObject({ Sampling: 0.8, Width: 1.6 });
    expect(d.solvers[0].params).toMatchObject({ 'Final Time': 55 });
    expect(d.solvers[0].solverOptions!['Fixed dt']).toBeCloseTo(0.11, 9); // Goldak step
    expect(d.outputs![0].params).toMatchObject({ 'Number of Output Steps': 100 });
    expect(d.additive![0].params).toMatchObject({ 'Source Depth': 0.8 });
    expect(d.additive![0].params).toHaveProperty('Laser Power');
  });
});

describe('applyRecommendation', () => {
  const rec: Recommendation = {
    sampling: 0.8,
    width: 1.6,
    height: 0.8,
    horizon: 2.4,
    final_time: 55,
    output_steps: 100,
    width_guessed: false,
    capped: false,
    expected_nodes: 1000,
    fixed_dt: 0.55
  };

  it('writes sampling/width/height, horizon, final time and output steps', () => {
    const d = amModelData(structuredClone(defaultModel) as unknown as ModelData, 'Simple');
    d.blocks.push({ name: 'block_2', params: {} } as ModelData['blocks'][number]);
    applyRecommendation(d, rec);
    expect(d.discretization!.gcode!.params).toMatchObject({
      Sampling: 0.8,
      Width: 1.6,
      Height: 0.8
    });
    for (const b of d.blocks) expect(b.params).toMatchObject({ Horizon: 2.4 });
    expect(d.solvers[0].params).toMatchObject({ 'Final Time': 55 });
    expect(d.outputs![0].params).toMatchObject({ 'Number of Output Steps': 100 });
    expect(d.solvers[0].solverOptions).toMatchObject({ 'Fixed dt': 0.55 });
  });
});
