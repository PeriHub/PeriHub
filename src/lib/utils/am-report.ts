import type { AmReport } from '$lib/client';

/** Per-layer series for the hot spot chart: flagged share in percent and the worst HDT exceedance. */
export function layerSeries(report: AmReport): {
  layer: number[];
  flaggedPct: number[];
  maxExceedance: number[];
} {
  return {
    layer: report.layers.map((l) => l.layer),
    flaggedPct: report.layers.map((l) => (l.nodes ? (100 * l.flagged) / l.nodes : 0)),
    maxExceedance: report.layers.map((l) => l.max_exceedance)
  };
}

/** One line for the top of the AM panel: "200 nodes · 2 layers · 5.0 % flagged · worst: layers 2, 1".
 *  Worst = the (up to) three layers with the highest flagged share; layers without flagged nodes are left out. */
export function reportSummary(report: AmReport): string {
  const pct = report.total_nodes ? (100 * report.flagged_nodes) / report.total_nodes : 0;
  const worst = report.layers
    .filter((l) => l.flagged > 0)
    .sort((a, b) => b.flagged / b.nodes - a.flagged / a.nodes)
    .slice(0, 3)
    .map((l) => l.layer);
  return [
    `${report.total_nodes} nodes`,
    `${report.layers.length} layers`,
    `${pct.toFixed(1)} % flagged`,
    worst.length ? `worst: layers ${worst.join(', ')}` : ''
  ]
    .filter(Boolean)
    .join(' · ');
}
