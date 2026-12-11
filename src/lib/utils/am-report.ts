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

export type LayerMeasure = 'flagged' | 'exceedance';

/** The `n` flagged layers worst by `measure` (flagged share in percent, or max. exceedance), worst first; the other
 *  measure breaks ties - with every layer at 100 % flagged, exceedance decides. */
export function worstLayers(
  report: AmReport,
  measure: LayerMeasure,
  n = 10
): { layer: number; value: number }[] {
  const pct = (l: AmReport['layers'][number]) => (l.nodes ? (100 * l.flagged) / l.nodes : 0);
  const [main, tie] =
    measure === 'flagged'
      ? [pct, (l: AmReport['layers'][number]) => l.max_exceedance]
      : [(l: AmReport['layers'][number]) => l.max_exceedance, pct];
  return report.layers
    .filter((l) => l.flagged > 0)
    .sort((a, b) => main(b) - main(a) || tie(b) - tie(a))
    .slice(0, n)
    .map((l) => ({ layer: l.layer, value: main(l) }));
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

/** Program lines `first`..`last` (1-based) with `context` lines around them, clamped to the file.
 *  `start` is the 1-based number of the first returned line. */
export function sourceWindow(
  lines: string[],
  first: number,
  last: number,
  context = 5
): { start: number; text: string } {
  const start = Math.max(1, first - context);
  const end = Math.min(lines.length, last + context);
  return { start, text: lines.slice(start - 1, end).join('\n') };
}
