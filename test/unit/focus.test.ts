import { beforeEach, describe, expect, it, vi } from 'vitest';
import { publicConfig } from '../../src/lib/config';
import { hiddenParams, sectionVisible } from '../../src/lib/focus/level';
import {
  availableFocuses,
  currentFocus,
  currentLevel,
  FOCUSES,
  setupFocus
} from '../../src/lib/focus/registry';
import schema from '../../src/lib/perilab/schema.json';
import { authStore } from '../../src/lib/stores/auth-store.svelte';
import { focusStore } from '../../src/lib/stores/focus-store.svelte';
import { modelStore } from '../../src/lib/stores/model-store.svelte';

// Component libraries don't compile under vitest; only the focus definitions matter here.
vi.mock('svelte-sonner', () => ({ toast: {} }));
vi.mock('../../src/lib/focus/ee/am/AmActions.svelte', () => ({ default: {} }));
vi.mock('../../src/lib/focus/ee/am/AmResultsPanel.svelte', () => ({ default: {} }));

describe('registry', () => {
  it('has unique ids, General first', () => {
    const ids = FOCUSES.map((f) => f.id);
    expect(new Set(ids).size).toBe(ids.length);
    expect(ids[0]).toBe('general');
    expect(ids).toContain('am');
  });

  it('names only existing PeriLab keys', () => {
    const text = JSON.stringify(schema);
    for (const f of FOCUSES) {
      for (const key of f.basicParams ?? []) expect(text.includes(`"${key}":`), key).toBe(true);
    }
  });
});

describe('selected focus', () => {
  beforeEach(() => {
    authStore.ready = true;
    publicConfig.amEnabled = true;
    focusStore.select('am');
  });

  it('falls back to General without the licence, keeping the choice', () => {
    expect(currentFocus().id).toBe('am');
    publicConfig.amEnabled = false;
    expect(availableFocuses().map((f) => f.id)).toEqual(['general']);
    expect(currentFocus().id).toBe('general');
    expect(focusStore.id).toBe('am');
  });

  it('remembers the level per focus', () => {
    expect(currentLevel()).toBe('basic');
    focusStore.setLevel('am', 'expert');
    expect(currentLevel()).toBe('expert');
    focusStore.select('general');
    expect(currentLevel()).toBe('expert');
    focusStore.setLevel('general', 'basic');
    focusStore.select('am');
    expect(currentLevel()).toBe('expert');
  });

  it('shows the General setup until the open model fits; a created one does', () => {
    modelStore.modelData.additive = [];
    expect(setupFocus().id).toBe('general');
    modelStore.modelData = currentFocus().model!.create(
      JSON.parse(JSON.stringify(modelStore.modelData))
    );
    expect(setupFocus().id).toBe('am');
  });
});

describe('Basic level', () => {
  const focus = { basicSections: ['solver'], coveredSections: ['model'] } as const;

  it('keeps listed, used and incomplete sections', () => {
    expect(sectionVisible(focus, 'basic', 'solver', 'unused')).toBe(true);
    expect(sectionVisible(focus, 'basic', 'contact', 'unused')).toBe(false);
    expect(sectionVisible(focus, 'basic', 'contact', 'complete')).toBe(true);
    expect(sectionVisible(focus, 'basic', 'contact', 'incomplete')).toBe(true);
    expect(sectionVisible(focus, 'basic', 'model', 'incomplete')).toBe(false);
    expect(sectionVisible(focus, 'expert', 'model', 'unused')).toBe(true);
  });

  it('hides only unset parameters the focus does not name', () => {
    expect(hiddenParams(['a', 'b', 'c', 'd'], { a: 0, b: false, c: '' }, ['d'])).toEqual(['c']);
  });
});
