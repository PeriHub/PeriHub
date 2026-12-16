import { describe, expect, it } from 'vitest';
import type { AmReport } from '../../src/lib/client';
import { layerSeries, reportSummary } from '../../src/lib/focus/ee/am/am-report';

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
