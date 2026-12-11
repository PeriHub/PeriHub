import { describe, expect, it } from 'vitest';
import { storageKey } from '../../src/lib/utils/storage-key';

describe('storageKey', () => {
  it('keeps the /perihub keys unchanged', () => {
    for (const k of [
      'modelData',
      'modelParams',
      'selectedModel',
      'modelDataFile',
      'modelParamsFile'
    ]) {
      expect(storageKey('', k)).toBe(k);
    }
  });

  it('prefixes the am workspace', () => {
    expect(storageKey('am', 'modelData')).toBe('am:modelData');
  });
});
