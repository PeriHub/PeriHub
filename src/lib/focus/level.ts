/** What the Basic level hides. Pure, so it can be tested without components. */
import type { SectionKey } from '$lib/components/panel-groups';
import type { SectionStatus } from '$lib/utils/schemaValidation';
import { isSet } from '$lib/perilab/schema';
import type { Focus, Level } from './types';

/** Svelte context key: `() => readonly string[] | null` - the focus's basicParams, or null to show every parameter.
 *  Only the workspace sets it, so SchemaParams elsewhere (Materials page) shows everything. */
export const BASIC_PARAMS = 'basicParams';

/** Anything the model uses, or that is incomplete, stays visible: Basic must not hide what ends up in the deck. */
export function sectionVisible(
  focus: Pick<Focus, 'basicSections' | 'coveredSections'>,
  level: Level,
  key: SectionKey,
  status: SectionStatus
): boolean {
  if (level === 'expert') return true;
  if (focus.coveredSections?.includes(key)) return false;
  return focus.basicSections.includes(key) || status !== 'unused';
}

/** The optional keys Basic puts behind "Show N more". */
export function hiddenParams(
  optional: readonly string[],
  values: Record<string, unknown>,
  basicParams: readonly string[]
): string[] {
  return optional.filter((key) => !isSet(values[key]) && !basicParams.includes(key));
}
