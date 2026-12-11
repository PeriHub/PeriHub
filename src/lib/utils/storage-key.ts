/** localStorage key for a modelStore value; the default workspace ('' = /perihub) keeps the bare key. */
export function storageKey(workspace: '' | 'am', key: string): string {
  return workspace ? `${workspace}:${key}` : key;
}
