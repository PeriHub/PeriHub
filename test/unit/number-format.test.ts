import { describe, expect, it } from 'vitest';
import { formatNumber } from '../../src/lib/utils/number-format';

describe('formatNumber', () => {
  it('writes ordinary values plainly', () => {
    expect(formatNumber(106, 4)).toBe('106');
    expect(formatNumber(653.17, 4)).toBe('653.2');
    expect(formatNumber(0.015, 4)).toBe('0.015');
    expect(formatNumber(0, 4)).toBe('0');
    expect(formatNumber(-20, 4)).toBe('-20');
    expect(formatNumber(12345, 3)).toBe('12300');
  });

  it('switches to scientific for very small and very large values', () => {
    expect(formatNumber(1.234e-7, 4)).toBe('1.234e-7');
    expect(formatNumber(345678, 2)).toBe('3.5e+5');
  });

  it('passes non-numbers through', () => {
    expect(formatNumber('abc', 4)).toBe('abc');
    expect(formatNumber(undefined, 4)).toBe('');
    expect(formatNumber('7', 4)).toBe('7');
  });
});
