/** Chart numbers: plain between 0.01 and 100000 (layer 106, 653.2 K), scientific outside it, where simulation output
 *  spans many orders of magnitude (1.2e-7 forces next to 3.4e+5 stresses). `digits` significant digits. Never throws:
 *  an error while formatting one tick takes the whole axis down. */
export function formatNumber(value: unknown, digits: number): string {
  const num = typeof value === 'number' ? value : Number(value);
  if (!Number.isFinite(num)) return String(value ?? '');
  const abs = Math.abs(num);
  if (num === 0 || (abs >= 0.01 && abs < 1e5)) return String(Number(num.toPrecision(digits)));
  return num.toExponential(digits - 1);
}
