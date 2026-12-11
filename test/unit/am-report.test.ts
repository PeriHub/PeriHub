import { describe, expect, it } from 'vitest';
import type { AmReport } from '../../src/lib/client';
import {
  layerSeries,
  reportSummary,
  sourceWindow,
  worstLayers
} from '../../src/lib/utils/am-report';

const report = (layers: AmReport['layers']): AmReport => ({
  layers,
  ranges: [],
  total_nodes: 0,
  flagged_nodes: 0,
  files: []
});

describe('layerSeries', () => {
  it('turns flagged / nodes into percent', () => {
    const s = layerSeries(
      report([
        { layer: 1, nodes: 200, flagged: 50, max_exceedance: 3 },
        { layer: 2, nodes: 100, flagged: 0, max_exceedance: 0 }
      ])
    );
    expect(s).toEqual({ layer: [1, 2], flaggedPct: [25, 0], maxExceedance: [3, 0] });
  });

  it('is empty for an empty report and survives a layer without nodes', () => {
    expect(layerSeries(report([]))).toEqual({ layer: [], flaggedPct: [], maxExceedance: [] });
    expect(
      layerSeries(report([{ layer: 1, nodes: 0, flagged: 0, max_exceedance: 0 }])).flaggedPct
    ).toEqual([0]);
  });
});

describe('reportSummary', () => {
  const layers = [
    { layer: 1, nodes: 100, flagged: 0, max_exceedance: 0 },
    { layer: 2, nodes: 100, flagged: 10, max_exceedance: 5 },
    { layer: 3, nodes: 50, flagged: 25, max_exceedance: 2 },
    { layer: 4, nodes: 100, flagged: 1, max_exceedance: 1 },
    { layer: 5, nodes: 100, flagged: 5, max_exceedance: 1 }
  ];

  it('lists counts, flagged share and the three worst layers by share', () => {
    const r = { ...report(layers), total_nodes: 450, flagged_nodes: 41 };
    expect(reportSummary(r)).toBe('450 nodes · 5 layers · 9.1 % flagged · worst: layers 3, 2, 5');
  });

  it('leaves the worst part out when nothing is flagged or the report is empty', () => {
    expect(reportSummary({ ...report([layers[0]!]), total_nodes: 100 })).toBe(
      '100 nodes · 1 layers · 0.0 % flagged'
    );
    expect(reportSummary(report([]))).toBe('0 nodes · 0 layers · 0.0 % flagged');
  });
});

describe('worstLayers', () => {
  const r = report([
    { layer: 1, nodes: 100, flagged: 100, max_exceedance: 5 },
    { layer: 2, nodes: 100, flagged: 100, max_exceedance: 9 },
    { layer: 3, nodes: 100, flagged: 50, max_exceedance: 20 },
    { layer: 4, nodes: 100, flagged: 0, max_exceedance: 0 }
  ]);

  it('ranks by flagged share, exceedance breaking ties, and leaves out unflagged layers', () => {
    expect(worstLayers(r, 'flagged')).toEqual([
      { layer: 2, value: 100 },
      { layer: 1, value: 100 },
      { layer: 3, value: 50 }
    ]);
  });

  it('ranks by exceedance and keeps only the first n', () => {
    expect(worstLayers(r, 'exceedance', 2)).toEqual([
      { layer: 3, value: 20 },
      { layer: 2, value: 9 }
    ]);
  });
});

describe('sourceWindow', () => {
  const lines = Array.from({ length: 20 }, (_, i) => `L${i + 1}`);

  it('adds context and numbers from 1', () => {
    const w = sourceWindow(lines, 10, 11, 2);
    expect(w.start).toBe(8);
    expect(w.text.split('\n')).toEqual(['L8', 'L9', 'L10', 'L11', 'L12', 'L13']);
  });

  it('clamps at the file start and end', () => {
    expect(sourceWindow(lines, 1, 2, 5).start).toBe(1);
    expect(sourceWindow(lines, 19, 20, 5).text.split('\n').at(-1)).toBe('L20');
  });
});
