/**
 * The chosen focus and level, remembered in the browser. Only ids: what a focus means is in $lib/focus, which imports
 * components - importing it from here would be a cycle. Read them through $lib/focus/registry.
 */
import type { Level } from '$lib/focus/types';

const KEY = 'focus';

function load(): { id: string; levels: Record<string, Level> } {
  try {
    const saved = JSON.parse(localStorage.getItem(KEY) ?? 'null');
    if (typeof saved?.id === 'string') return { id: saved.id, levels: saved.levels ?? {} };
  } catch {
    // No storage (SSR, private mode) or not JSON - use the default.
  }
  return { id: 'general', levels: {} };
}

class FocusStore {
  #state = $state(load());

  get id() {
    return this.#state.id;
  }
  get levels(): Readonly<Record<string, Level>> {
    return this.#state.levels;
  }

  select(id: string) {
    this.#state.id = id;
    this.#save();
  }
  setLevel(id: string, level: Level) {
    this.#state.levels[id] = level;
    this.#save();
  }

  #save() {
    try {
      localStorage.setItem(KEY, JSON.stringify(this.#state));
    } catch {
      // Not persisted - still applies for this session.
    }
  }
}

export const focusStore = new FocusStore();
